"""Real PostgreSQL-16-only Stage 12 replay and event immutability gate.

Must run only against a confirmed disposable test service. No real payments.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from modules.payment.daraja_status_sandbox import SandboxStatusRequestPending
from modules.payment.status_quarantine import register_ack, record_untrusted_callback
from scripts.stage11_migration_check import upgrade_chain, assert_schema_contract


@pytest.mark.skipif(not os.getenv('WATERBILL_TEST_DATABASE_URL'),
                    reason='requires disposable PostgreSQL 16 CI service')
def test_real_postgres_serializes_duplicate_callbacks_and_protects_immutable_events():
    from scripts.postgres_test_safety import require_disposable_postgres
    dsn=require_disposable_postgres(os.environ['WATERBILL_TEST_DATABASE_URL'])
    admin=create_engine(dsn)
    schema='waterbill_s12_'+uuid4().hex[:14]
    with admin.connect() as conn:
        version=int(conn.execute(text('SHOW server_version_num')).scalar_one())
        assert 160000<=version<170000
        assert conn.execute(text('SELECT current_database()')).scalar_one()=='waterbill_test'
    try:
        with admin.begin() as conn:conn.execute(text('CREATE SCHEMA '+schema))
        db=create_engine(dsn,pool_pre_ping=True,connect_args={'options':'-csearch_path='+schema})
        try:
            with db.begin() as conn:
                assert upgrade_chain(conn)[-1]=='a12f0b6c9e21'
                assert assert_schema_contract(conn)
            now=datetime.now(timezone.utc)
            pending=SandboxStatusRequestPending(
                receipt='NEF61H8J60', shortcode='600782',
                originator_conversation_id='s12-postgres-origin-123',
                conversation_id='s12-postgres-conversation-123')
            register_ack(db,pending,now=now)
            notice=json.dumps({'Result':{
                'OriginatorConversationID':pending.originator_conversation_id,
                'ConversationID':pending.conversation_id,
                'TransactionID':pending.receipt,'ResultCode':0}}).encode()
            def worker(_):
                return record_untrusted_callback(db,notice,kind='result',now=now)
            with ThreadPoolExecutor(max_workers=2) as workers:
                outcomes=list(workers.map(worker,range(2)))
            assert sorted(x.duplicate for x in outcomes)==[False,True]
            assert all(not x.financial_posting_permitted for x in outcomes)
            with db.connect() as conn:
                assert conn.execute(text('SELECT COUNT(*) FROM daraja_status_events')).scalar_one()==1
                assert conn.execute(text('SELECT COUNT(*) FROM payments')).scalar_one()==0
            for sql in ("UPDATE daraja_status_events SET trust_level='untrusted'",
                        'DELETE FROM daraja_status_events'):
                with db.begin() as conn:
                    with pytest.raises(DBAPIError):
                        with conn.begin_nested(): conn.exec_driver_sql(sql)
            with db.connect() as conn:
                assert conn.execute(text('SELECT trust_level FROM daraja_status_events')).scalar_one()=='untrusted'
        finally:
            db.dispose()
    finally:
        with admin.begin() as conn:conn.execute(text('DROP SCHEMA IF EXISTS '+schema+' CASCADE'))
        admin.dispose()
