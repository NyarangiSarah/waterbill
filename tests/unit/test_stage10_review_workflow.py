"""Actual SQLite migration and durable independent ownership review tests.

Concurrency is separately exercised on isolated PostgreSQL; SQLite has no
row-level SELECT FOR UPDATE semantics and must not be reported as equivalent.
"""
from datetime import datetime, timedelta
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError

from modules.auth.branch_scope import scoped_customer_ids
from modules.auth.scope_review import (
    ReviewDenied, decide_scope, propose_scope, revoke_scope,
    review_integrity_errors, require_reviewer,
)

ROOT = Path(__file__).resolve().parents[2]
AT = datetime(2026, 10, 10, 10, 0, 0)


def revision(filename, name):
    spec = spec_from_file_location(name, ROOT / 'migrations/versions' / filename)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


S9 = revision('b942ae8139c1_reviewed_vending_branch_scopes.py', '_s10_stage9_scope')
S10 = revision('e2c4b861c709_authenticated_scope_review.py', '_s10_review_migration')


@pytest.fixture
def db(tmp_path):
    engine = create_engine('sqlite+pysqlite:///' + str(tmp_path / 'reviews.sqlite'))

    @event.listens_for(engine, 'connect')
    def enforce_fks(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')

    with engine.begin() as c:
        c.exec_driver_sql('CREATE TABLE users (id VARCHAR(60) PRIMARY KEY)')
        c.exec_driver_sql('CREATE TABLE branches (id INTEGER PRIMARY KEY)')
        c.exec_driver_sql('CREATE TABLE vending_points (id VARCHAR(60) PRIMARY KEY)')
        c.exec_driver_sql('CREATE TABLE customers (id VARCHAR(60) PRIMARY KEY, customer_number TEXT, vending_point_id VARCHAR(60))')
        with Operations.context(MigrationContext.configure(c)):
            S9.upgrade()
            S10.upgrade()
        c.execute(text("INSERT INTO users(id) VALUES ('submitter'),('approver'),('third'),('inactive')"))
        c.execute(text('INSERT INTO branches(id) VALUES (11), (22)'))
        c.execute(text("INSERT INTO vending_points(id) VALUES ('vp1'), ('vp2')"))
        c.execute(text("INSERT INTO customers(id,customer_number,vending_point_id) VALUES ('c1','A001','vp1')"))
    yield engine
    engine.dispose()


def actor(who='submitter', **changes):
    flags = dict(admin_page=True, branches_clusters=True, system_privileges=True,
                 all_branches_data=True, update_permissions=True)
    flags.update(changes.pop('flags', {}))
    attrs = dict(id=who, user_verified=True, active_inactive_status=None,
                 has_reset_password=False, permissions=SimpleNamespace(**flags))
    attrs.update(changes)
    return SimpleNamespace(**attrs)


def proposal(c, who='submitter', point='vp1', branch=11, evidence='a' * 64):
    return propose_scope(c, actor=actor(who), vending_point_id=point, branch_id=branch,
                         evidence_sha256=evidence, now=AT)


def stage9_visible(c):
    from sqlalchemy import MetaData, Table
    t = Table('customers', MetaData(), autoload_with=c)
    query = scoped_customer_ids(t, branch_id=11, customer_number='A001',
                                at=AT + timedelta(minutes=1))
    return c.execute(query).scalars().all()


def test_migration_starts_with_no_approvals_and_no_issued_grants(db):
    with db.connect() as c:
        assert c.execute(text('SELECT count(*) FROM scope_review_requests')).scalar_one() == 0
        assert c.execute(text('SELECT count(*) FROM scope_review_events')).scalar_one() == 0
        assert c.execute(text('SELECT count(*) FROM vending_point_branch_scopes')).scalar_one() == 0
        assert c.execute(text('SELECT count(*) FROM staging_read_grant_issues')).scalar_one() == 0
        assert stage9_visible(c) == []
        assert review_integrity_errors(c) == []


def test_two_independent_staff_produce_visible_scope_and_durable_history(db):
    with db.begin() as c:
        code = proposal(c)
        assert stage9_visible(c) == []
        decide_scope(c, actor=actor('approver'), review_id=code, approve=True,
                     now=AT+timedelta(seconds=10))
        assert stage9_visible(c) == ['c1']
        assert c.execute(text('SELECT verified_by FROM vending_point_branch_scopes')).scalar_one() == 'submitter'
        assert c.execute(text('SELECT approved_by FROM vending_point_branch_scopes')).scalar_one() == 'approver'
        assert c.execute(text('SELECT action FROM scope_review_events ORDER BY occurred_at')).scalars().all() == [
            'submitted', 'approved']
        assert review_integrity_errors(c) == []
    with db.connect() as c:
        assert stage9_visible(c) == ['c1']


def test_self_approval_rejected_without_partial_write(db):
    with db.begin() as c:
        code = proposal(c)
    with db.begin() as c:
        with pytest.raises(ReviewDenied):
            decide_scope(c, actor=actor('submitter'), review_id=code, approve=True, now=AT)
    with db.connect() as c:
        assert c.execute(text('SELECT status FROM scope_review_requests')).scalar_one() == 'pending'
        assert c.execute(text('SELECT count(*) FROM vending_point_branch_scopes')).scalar_one() == 0
        assert c.execute(text('SELECT count(*) FROM scope_review_events')).scalar_one() == 1


def test_expired_review_rejected_without_grant(db):
    with db.begin() as c:
        code = proposal(c)
    with db.begin() as c:
        with pytest.raises(ReviewDenied):
            decide_scope(c, actor=actor('approver'), review_id=code, approve=True,
                         now=AT+timedelta(days=8))
    with db.connect() as c:
        assert stage9_visible(c) == []


def test_revocation_blocks_visibility_and_keeps_provenance(db):
    with db.begin() as c:
        code = proposal(c)
        decide_scope(c, actor=actor('approver'), review_id=code, approve=True, now=AT)
    with db.begin() as c:
        revoke_scope(c, actor=actor('third'), review_id=code, now=AT+timedelta(minutes=1))
        assert stage9_visible(c) == []
        assert c.execute(text('SELECT action FROM scope_review_events ORDER BY occurred_at')).scalars().all() == [
            'submitted', 'approved', 'revoked']
        assert review_integrity_errors(c) == []
    with db.begin() as c:
        with pytest.raises(ReviewDenied):
            proposal(c)  # no quiet reassignment after revocation
        with pytest.raises(ReviewDenied):
            revoke_scope(c, actor=actor('third'), review_id=code, now=AT+timedelta(minutes=2))


def test_expired_request_can_still_be_rejected_to_release_pending_lock(db):
    with db.begin() as c:
        code = proposal(c)
    with db.begin() as c:
        decide_scope(c, actor=actor('approver'), review_id=code,
                     approve=False, now=AT + timedelta(days=30))
        assert review_integrity_errors(c) == []
        assert c.execute(text('SELECT status FROM scope_review_requests')).scalar_one() == 'rejected'
    with db.begin() as c:
        # A new, fresh independent review remains possible after rejection.
        replacement = proposal(c, who='third')
        assert replacement != code


def test_rejection_is_terminal_and_audited(db):
    with db.begin() as c:
        code = proposal(c)
        decide_scope(c, actor=actor('approver'), review_id=code, approve=False, now=AT)
        with pytest.raises(ReviewDenied):
            decide_scope(c, actor=actor('third'), review_id=code, approve=True, now=AT)
        assert stage9_visible(c) == []
        assert c.execute(text('SELECT status FROM scope_review_requests')).scalar_one() == 'rejected'
        assert review_integrity_errors(c) == []


def test_only_one_pending_request_per_point_enforced_in_database(db):
    with db.begin() as c:
        proposal(c)
    with pytest.raises(IntegrityError):
        with db.begin() as c:
            proposal(c, who='third', branch=22)
    with db.connect() as c:
        assert c.execute(text('SELECT count(*) FROM scope_review_requests')).scalar_one() == 1
        ix = {i['name']: i for i in inspect(c).get_indexes('scope_review_requests')}
        assert ix['ux_scope_one_pending_per_point']['unique'] == 1


@pytest.mark.parametrize('bad', [None, False, 0, -3, '11', 11.0])
def test_branch_id_must_be_positive_integer(db, bad):
    with db.begin() as c:
        with pytest.raises(ReviewDenied):
            propose_scope(c, actor=actor(), vending_point_id='vp1', branch_id=bad,
                          evidence_sha256='a'*64, now=AT)


@pytest.mark.parametrize('bad', ['', 'A'*64, 'g'*64, 'abc', None, 'a'*65])
def test_hash_evidence_requires_canonical_digest(db, bad):
    with db.begin() as c:
        with pytest.raises(ReviewDenied):
            propose_scope(c, actor=actor(), vending_point_id='vp1', branch_id=11,
                          evidence_sha256=bad, now=AT)


@pytest.mark.parametrize('fault', [
    {'user_verified': False}, {'active_inactive_status': 'blocked'},
    {'has_reset_password': True}, {'permissions': None},
    {'flags': {'admin_page': 1}}, {'flags': {'system_privileges': False}},
    {'flags': {'all_branches_data': False}},
])
def test_inactive_or_inexact_privileges_are_denied(db, fault):
    with db.begin() as c:
        with pytest.raises(ReviewDenied):
            propose_scope(c, actor=actor(**fault), vending_point_id='vp1',
                          branch_id=11, evidence_sha256='a'*64, now=AT)


def test_submitter_without_approval_right_cannot_approve(db):
    with db.begin() as c:
        code = proposal(c)
        with pytest.raises(ReviewDenied):
            decide_scope(c, actor=actor('approver', flags={'update_permissions': False}),
                         review_id=code, approve=True, now=AT)


def test_database_constraints_reject_self_approved_and_forced_decisions(db):
    with db.begin() as c:
        code = proposal(c)
    for query in (
        "UPDATE scope_review_requests SET status='approved' WHERE id=:code",
        "UPDATE scope_review_requests SET status='approved', reviewed_by='submitter', reviewed_at=:at WHERE id=:code",
        "INSERT INTO scope_review_events(id,review_id,action,actor_id,occurred_at) "
        "VALUES ('bad',:code,'forged','submitter',:at)",
    ):
        with pytest.raises(IntegrityError):
            with db.begin() as c:
                c.execute(text(query), {'code':code, 'at': AT})


def test_atomic_rollback_removes_entire_proposal_and_event(db):
    with pytest.raises(RuntimeError):
        with db.begin() as c:
            proposal(c)
            raise RuntimeError('simulate crash before commit')
    with db.connect() as c:
        assert c.execute(text('SELECT count(*) FROM scope_review_requests')).scalar_one() == 0
        assert c.execute(text('SELECT count(*) FROM scope_review_events')).scalar_one() == 0


def test_tampering_missing_audit_is_detected_readonly(db):
    with db.begin() as c:
        code = proposal(c)
        decide_scope(c, actor=actor('approver'), review_id=code, approve=True, now=AT)
    with db.begin() as c:
        c.execute(text('DELETE FROM scope_review_events WHERE action=\'approved\''))
        assert any('missing audit' in msg for msg in review_integrity_errors(c))


def test_cannot_downgrade_populated_business_review(db):
    with db.begin() as c:
        proposal(c)
    with pytest.raises(RuntimeError, match='Cannot discard'):
        with db.begin() as c:
            with Operations.context(MigrationContext.configure(c)):
                S10.downgrade()
    assert 'scope_review_requests' in inspect(db).get_table_names()


def test_empty_history_can_downgrade(db):
    with db.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            S10.downgrade()
    assert 'scope_review_requests' not in inspect(db).get_table_names()
