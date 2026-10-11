"""PostgreSQL-only race test for two reviewers of one pending ownership mapping.

Uses validated disposable loopback PG target and a unique temporary schema.
The test must never run against a shared/production database. Locally it is
SKIPPED unless WATERBILL_TEST_DATABASE_URL is configured safely.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, text

from modules.auth.scope_review import ReviewDenied, decide_scope, propose_scope
from modules.auth.read_grant_issuer import IssuanceDenied, issue_authenticated_read_grant

ROOT = Path(__file__).resolve().parents[2]
KEY = 'Staging10-Postgres-Read-Key-7BxNVMs4rkWB3tY81a8zCynHF9'
NOW = datetime(2026, 10, 10, 10, 0, 0)
STAMP = 1791633600


def revision(filename, alias):
    spec = spec_from_file_location(alias, ROOT / 'migrations/versions' / filename)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def actor(id):
    permissions = SimpleNamespace(admin_page=True, update_permissions=True,
        branches_clusters=True, all_branches_data=True, system_privileges=True,
        accounts_module=True)
    return SimpleNamespace(id=id, auth_epoch=3, user_verified=True,
        active_inactive_status=None, has_reset_password=False, branch_id=11,
        permissions=permissions)


@pytest.mark.skipif(not os.getenv('WATERBILL_TEST_DATABASE_URL'),
                    reason='isolated PostgreSQL 16 CI service required')
def test_postgres_review_and_issuer_concurrent_decisions_use_real_row_locks():
    from scripts.postgres_test_safety import require_disposable_postgres
    url = os.environ['WATERBILL_TEST_DATABASE_URL']
    require_disposable_postgres(url)
    admin = create_engine(url)
    assert admin.dialect.name == 'postgresql'
    schema = 'waterbill_s10_' + uuid4().hex[:14]
    with admin.begin() as c:
        c.execute(text(f'CREATE SCHEMA {schema}'))
    engine = create_engine(url, connect_args={'options': f'-csearch_path={schema}'},
                           pool_size=4, max_overflow=2, pool_timeout=12)
    try:
        with engine.begin() as c:
            c.execute(text('CREATE TABLE users(id VARCHAR(60) PRIMARY KEY)'))
            c.execute(text('CREATE TABLE branches(id INTEGER PRIMARY KEY)'))
            c.execute(text('CREATE TABLE vending_points(id VARCHAR(60) PRIMARY KEY)'))
            with Operations.context(MigrationContext.configure(c)):
                revision('b942ae8139c1_reviewed_vending_branch_scopes.py', '_s9_pg_s10').upgrade()
                revision('e2c4b861c709_authenticated_scope_review.py','_s10_pg_s10').upgrade()
            c.execute(text("INSERT INTO users(id) VALUES ('submitter'),('approver'),('third')"))
            c.execute(text('INSERT INTO branches(id) VALUES (11)'))
            c.execute(text("INSERT INTO vending_points(id) VALUES ('vp1')"))
            review_id = propose_scope(c, actor=actor('submitter'), vending_point_id='vp1',
                                      branch_id=11, evidence_sha256='e'*64, now=NOW)

        def compete_approval(identity):
            try:
                with engine.begin() as c:
                    decide_scope(c, actor=actor(identity), review_id=review_id,
                                 approve=True, now=NOW)
                return 'approved'
            except ReviewDenied:
                return 'denied'

        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(compete_approval, 'approver')
            b = pool.submit(compete_approval, 'third')
            assert sorted([a.result(timeout=20), b.result(timeout=20)]) == ['approved', 'denied']
        with engine.connect() as c:
            assert c.execute(text('SELECT COUNT(*) FROM vending_point_branch_scopes')).scalar_one() == 1
            assert c.execute(text("SELECT COUNT(*) FROM scope_review_events WHERE action='approved'")).scalar_one() == 1
            assert c.execute(text('SELECT COUNT(*) FROM scope_review_requests WHERE status=\'approved\'')).scalar_one() == 1

        # Fill issuance window to 11, then race two operators on SAME DB ID.
        at = actor('approver')
        session = {'operator_login_id':'approver', 'operator_login_at':STAMP-1,
                   'operator_login_epoch':3}
        descriptor = {'endpoint':'mobile_customer_bp.get_customer',
                      'path':'/api/mobile/customers/test', 'query':''}
        with engine.begin() as c:
            c.execute(text("SELECT id FROM users WHERE id='approver' FOR UPDATE"))
            for x in range(11):
                issue_authenticated_read_grant(c, actor=at, session_data=session,
                    signing_key=KEY, request_data=descriptor, now=STAMP)

        def compete_issuance():
            try:
                with engine.begin() as c:
                    c.execute(text("SELECT id FROM users WHERE id='approver' FOR UPDATE"))
                    issue_authenticated_read_grant(c, actor=at, session_data=session,
                        signing_key=KEY, request_data=descriptor, now=STAMP)
                return 'issued'
            except IssuanceDenied:
                return 'rate-limited'

        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(compete_issuance)
            b = pool.submit(compete_issuance)
            assert sorted([a.result(timeout=20), b.result(timeout=20)]) == ['issued','rate-limited']
        with engine.connect() as c:
            assert c.execute(text('SELECT COUNT(*) FROM staging_read_grant_issues')).scalar_one() == 12
    finally:
        engine.dispose()
        with admin.begin() as c:
            c.execute(text(f'DROP SCHEMA IF EXISTS {schema} CASCADE'))
        admin.dispose()
