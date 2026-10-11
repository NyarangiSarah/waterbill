"""PostgreSQL 16 ONLY: migrate the whole historical schema and prove DB guards.

This does not run if the explicitly acknowledged, disposable loopback CI
PostgreSQL service is absent. It never connects to production/customer data.
"""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from scripts.stage11_migration_check import HEAD, assert_schema_contract, upgrade_chain


@pytest.mark.skipif(not os.getenv('WATERBILL_TEST_DATABASE_URL'),
                    reason='Requires disposable PostgreSQL 16 CI service')
def test_complete_postgres_upgrade_and_server_enforced_constraints():
    from scripts.postgres_test_safety import require_disposable_postgres

    dsn = require_disposable_postgres(os.environ['WATERBILL_TEST_DATABASE_URL'])
    administrator = create_engine(dsn, pool_pre_ping=True)
    schema = 'waterbill_stage11_' + uuid4().hex[:16]
    with administrator.connect() as connection:
        server = connection.execute(text('SHOW server_version_num')).scalar_one()
        assert 160000 <= int(server) < 170000, 'Only disposable PostgreSQL 16 is approved'
        assert connection.execute(text('SELECT current_database()')).scalar_one() == 'waterbill_test'
        assert connection.execute(text('SELECT current_user')).scalar_one() == 'waterbill_test'
    try:
        with administrator.begin() as connection:
            connection.execute(text('CREATE SCHEMA ' + schema))
        isolated = create_engine(
            dsn, pool_pre_ping=True,
            connect_args={'options': '-csearch_path=' + schema},
        )
        try:
            with isolated.begin() as connection:
                assert connection.execute(text('SELECT current_schema()')).scalar_one() == schema
                assert upgrade_chain(connection)[-1] == HEAD
                assert assert_schema_contract(connection)
                # PostgreSQL must enforce these rules; a Python-side mock
                # cannot establish that a production schema is safe.
                with pytest.raises(IntegrityError):
                    with connection.begin_nested():
                        connection.execute(text("""INSERT INTO scope_review_events
                            (id,review_id,action,actor_id,occurred_at)
                            VALUES ('e1','unknown','approved','unknown',CURRENT_TIMESTAMP)"""))
                with pytest.raises(IntegrityError):
                    with connection.begin_nested():
                        connection.execute(text("""INSERT INTO staging_operator_proof_uses
                            (fingerprint,operator_id,action)
                            VALUES (:fingerprint,'ops','invalid_action')"""),
                            {'fingerprint': 'a'*64})
                # Enforce uniqueness of a payment provider transaction across
                # status changes, not uniqueness of (transaction, status).
                params = {
                    'payment_date': '2026-10-10 12:00:00',
                    'created_at': '2026-10-10 12:00:00',
                    'updated_at': '2026-10-10 12:00:00',
                }
                # Server-side casts handle PostgreSQL timestamp parameters.
                payment_insert = text("""INSERT INTO payments
                    (id,payment_reference,amount,payment_date,status,mpesa_transaction_id,
                     mpesa_phone_number,paybill_number,allocation_status,created_at,updated_at)
                    VALUES (:id,:reference,10.25,CAST(:payment_date AS timestamp),:status,
                       'PROVIDER-STAGE11','0700000000','4037977','PENDING_MANUAL',
                       CAST(:created_at AS timestamp),CAST(:updated_at AS timestamp))""")
                connection.execute(payment_insert, dict(params, id='p1', reference='ref1', status='PENDING'))
                with pytest.raises(IntegrityError):
                    with connection.begin_nested():
                        connection.execute(payment_insert, dict(
                            params, id='p2', reference='ref2', status='COMPLETED'))
                assert connection.execute(text('SELECT COUNT(*) FROM payments')).scalar_one() == 1
                assert connection.execute(text('SELECT COUNT(*) FROM scope_review_requests')).scalar_one() == 0
        finally:
            isolated.dispose()
    finally:
        with administrator.begin() as connection:
            connection.execute(text('DROP SCHEMA IF EXISTS ' + schema + ' CASCADE'))
        administrator.dispose()
