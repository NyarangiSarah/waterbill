"""PostgreSQL-only Stage 7 replay/rate-limit concurrency gate.

GitHub CI must run it on disposable PostgreSQL 16 with a unique schema.
Never point WATERBILL_TEST_DATABASE_URL at production or user data.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
import sqlalchemy as sa
from modules.auth import recovery_core as rc


@pytest.mark.skipif(not os.getenv('WATERBILL_TEST_DATABASE_URL'),
                    reason='isolated PostgreSQL 16 CI service required')
def test_pg_recovery_one_time_token_and_rate_limit_are_cross_worker_atomic():
    from scripts.postgres_test_safety import require_disposable_postgres
    url = require_disposable_postgres(os.environ['WATERBILL_TEST_DATABASE_URL'])
    admin = sa.create_engine(url, pool_pre_ping=True)
    assert admin.dialect.name == 'postgresql'
    schema = 'waterbill_recovery_' + uuid4().hex[:12]
    with admin.begin() as c:
        c.exec_driver_sql(f'CREATE SCHEMA {schema}')
    engine = sa.create_engine(url, connect_args={'options': f'-csearch_path={schema}'},
                              pool_size=6, max_overflow=12, pool_pre_ping=True)
    key = 'postgres-disposable-test-HMAC-independent-secret-00000000'
    try:
        with engine.begin() as c:
            rc.metadata.create_all(bind=c)
            c.exec_driver_sql('CREATE TABLE test_subjects (id VARCHAR(60) PRIMARY KEY, hash VARCHAR(255) NOT NULL)')
            c.exec_driver_sql("INSERT INTO test_subjects(id,hash) VALUES ('alice', 'initial')")
            raw = rc.issue_token(c, secret=key, kind='user', subject_id='alice',
                                 purpose='reset', current_password_hash='initial')

        def attempt_redemption(_):
            try:
                with engine.begin() as c:
                    row = c.execute(sa.text("SELECT hash FROM test_subjects WHERE id='alice' FOR UPDATE")).scalar_one()
                    rc.redeem_token(c, secret=key, raw_token=raw, current_password_hash=row)
                    c.execute(sa.text("UPDATE test_subjects SET hash='rotated' WHERE id='alice'"))
                return True
            except rc.RecoveryRejected:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt_redemption, range(2)))
        assert outcomes.count(True) == 1 and outcomes.count(False) == 1
        with engine.connect() as c:
            assert c.execute(sa.select(sa.func.count()).select_from(rc.tokens).where(
                rc.tokens.c.used_at.is_not(None))).scalar_one() == 1

        def attempt_email(_):
            with engine.begin() as c:
                return rc.permit_recovery_attempt(
                    c, secret=key, email='same@example.org', remote_ip='198.51.100.7')

        with ThreadPoolExecutor(max_workers=8) as pool:
            decisions = list(pool.map(attempt_email, range(12)))
        assert decisions.count(True) == 3 and decisions.count(False) == 9
        with engine.connect() as c:
            key_hash = rc.keyed_digest(key, 'rate-email', 'same@example.org')
            assert c.execute(sa.select(rc.limits.c.hits).where(
                rc.limits.c.bucket_key == key_hash)).scalar_one() == 3
    finally:
        engine.dispose()
        with admin.begin() as c:
            c.exec_driver_sql(f'DROP SCHEMA IF EXISTS {schema} CASCADE')
        admin.dispose()
