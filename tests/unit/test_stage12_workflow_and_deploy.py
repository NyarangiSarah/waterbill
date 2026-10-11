"""Stage 12 transport, database persistence, readiness and Flask wiring audits."""
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import ast

import pytest
from sqlalchemy import create_engine, event, text

from modules.payment.daraja_status_sandbox import SandboxStatusConfig, SandboxStatusError
from modules.payment.sandbox_status_workflow import query_status_for_manual_review
from modules.payment.status_quarantine import QuarantineError
from scripts.deploy_preflight import validate_environment, HEAD_REVISION
from scripts.stage11_migration_check import upgrade_chain

NOW = datetime(2026,10,10,12,tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parents[2]
VALID = dict(
    DB_URL='postgresql+psycopg2://audit:hidden@localhost:5432/waterbill_staging',
    SECRET_KEY='A'*48, MOBILE_API_TOKEN='B'*48,
)
PROXY_KEY = 'Status-Staging-3KLm8VsWyt5N9QUYdoR69GHFXpaT3zVuI2R6NVf1'


class Response:
    status_code = 200
    def __init__(self, json):self._json=json
    def json(self):return self._json


class FakeStatusTransport:
    def __init__(self, *, declined=False):
        self.declined=declined
        self.posts=[]
    def get(self, *_a, **_kw):
        return Response({'access_token':'sample-oauth-access-token-12345'})
    def post(self, url, **kwargs):
        self.posts.append((url,kwargs))
        if self.declined:return Response({'ResponseCode':'1'})
        return Response({'ResponseCode':'0', 'OriginatorConversationID':'stage12-orig-abc123',
                         'ConversationID':'stage12-cid-abc123'})


def config():
    return SandboxStatusConfig(
        consumer_key='sandbox-KEY-1234',consumer_secret='sandbox-SECRET-1234',
        initiator='testapiuser',encrypted_security_credential='Q'*128,
        merchant_shortcode='600782',
        result_url='https://staging-waterbill.example.co.ke/status/result',
        timeout_url='https://staging-waterbill.example.co.ke/status/timeout',
    )


@pytest.fixture
def full_engine():
    e=create_engine('sqlite+pysqlite:///:memory:')
    @event.listens_for(e,'connect')
    def fk(con,_): con.execute('PRAGMA foreign_keys=ON')
    with e.begin() as conn: upgrade_chain(conn)
    yield e
    e.dispose()


def test_provider_ack_must_be_persisted_before_manual_reconciliation(full_engine):
    transport=FakeStatusTransport()
    pending=query_status_for_manual_review(config(), receipt='NEF61H8J60',
                                           engine=full_engine, transport=transport, now=NOW)
    assert pending.request_accepted and not pending.payment_verified
    assert not pending.financial_posting_permitted
    assert len(transport.posts)==1
    with full_engine.connect() as conn:
        assert conn.execute(text('SELECT id FROM daraja_status_queries')).scalar_one()==pending.query_id
        assert conn.execute(text('SELECT COUNT(*) FROM payments')).scalar_one()==0
        assert conn.execute(text('SELECT COUNT(*) FROM settlement_entries')).scalar_one()==0


def test_provider_decline_does_not_register_status_ack(full_engine):
    t=FakeStatusTransport(declined=True)
    with pytest.raises(SandboxStatusError):
        query_status_for_manual_review(config(), receipt='NEF61H8J60',
                                       engine=full_engine, transport=t, now=NOW)
    with full_engine.connect() as conn:
        assert conn.execute(text('SELECT COUNT(*) FROM daraja_status_queries')).scalar_one()==0


def test_a_duplicate_provider_ack_cannot_make_two_observations(full_engine):
    t=FakeStatusTransport()
    query_status_for_manual_review(config(), receipt='NEF61H8J60', engine=full_engine,
                                   transport=t, now=NOW)
    with pytest.raises(QuarantineError, match='already registered'):
        query_status_for_manual_review(config(), receipt='NEF61H8J60', engine=full_engine,
                                       transport=t, now=NOW)
    with full_engine.connect() as conn:
        assert conn.execute(text('SELECT COUNT(*) FROM daraja_status_queries')).scalar_one()==1


@pytest.mark.parametrize('enabled,mode,key,should_pass', [
    ('false','staging',None,True),
    ('true','staging',None,False),
    ('true','staging','bad',False),
    ('true','staging',PROXY_KEY,True),
    ('true','production',PROXY_KEY,False),
    ('yes','staging',PROXY_KEY,True),
    ('true','staging','A'*48,False),
])
def test_deploy_preflight_enforces_staging_only_independent_ingress_key(enabled,mode,key,should_pass):
    env={**VALID,'STAGE12_DARAJA_STATUS_INTAKE_ENABLED':enabled}
    if key:env['STAGE12_DARAJA_INGRESS_SECRET']=key
    errors=validate_environment(env,mode)
    expected_error=not should_pass
    if mode=='production':
        assert any('staging-only' in issue for issue in errors)
        # Production is never ready regardless of key.
        return
    assert bool(errors)==expected_error


def test_preflight_missing_new_migration_is_detected(full_engine):
    from scripts.deploy_preflight import audit_connection
    from scripts.stage11_migration_check import assert_schema_contract
    with full_engine.begin() as conn:
        assert assert_schema_contract(conn) is True
        conn.exec_driver_sql('CREATE TABLE alembic_version(version_num VARCHAR(32))')
        conn.execute(text('INSERT INTO alembic_version(version_num) VALUES (:r)'),{'r':HEAD_REVISION})
    with full_engine.connect() as conn:
        assert audit_connection(conn)==[]
    with full_engine.begin() as conn:
        conn.exec_driver_sql('DROP TABLE daraja_status_events') if False else None
        conn.exec_driver_sql("UPDATE alembic_version SET version_num='e2c4b861c709'")
    with full_engine.connect() as conn:
        assert any('Stage 12 Alembic head' in issue for issue in audit_connection(conn))


def test_flask_app_factory_registers_stage12_blueprint_and_gates_by_scheme():
    app=(ROOT/'app.py').read_text()
    file=(ROOT/'modules/payment/status_ingress_http.py').read_text()
    tree=ast.parse(file)
    assert 'from modules.payment.status_ingress_http import stage12_daraja_bp' in app
    assert 'flask_app.register_blueprint(stage12_daraja_bp)' in app
    assert 'request.is_secure' in file
    assert "settings.get('PROJECT_ENVIRONMENT') != 'staging'" in file
    assert "settings.get('STAGE12_DARAJA_STATUS_INTAKE_ENABLED') is not True" in file
    assert 'ingest_signed_callback(' in file
    assert 'record_payment(' not in file and 'PaymentService' not in file
    assert any(isinstance(n,ast.FunctionDef) and n.name=='receive_status' for n in ast.walk(tree))


def test_payment_write_gate_is_unchanged_by_status_quarantine():
    app=(ROOT/'app.py').read_text()
    assert 'mobile_write_block_reason(' in app
    assert 'verify_action_proof(' in app
    assert 'redeem_proof(' in app
    ingress=(ROOT/'modules/payment/status_ingress_http.py').read_text()
    assert 'PaymentService' not in ingress and 'SettlementService' not in ingress
    from modules.payment import status_quarantine
    path=Path(status_quarantine.__file__).read_text()
    assert 'from db.models.payment' not in path
    assert 'UPDATE payments' not in path


def test_readiness_detects_removed_callback_immutability_trigger(full_engine):
    from scripts.deploy_preflight import audit_connection
    with full_engine.begin() as conn:
        conn.exec_driver_sql('CREATE TABLE alembic_version(version_num VARCHAR(32))')
        conn.execute(text('INSERT INTO alembic_version(version_num) VALUES (:rev)'),
                     {'rev':HEAD_REVISION})
    with full_engine.connect() as conn:
        assert audit_connection(conn)==[]
    with full_engine.begin() as conn:
        conn.exec_driver_sql('DROP TRIGGER tr_daraja_events_immutable_delete')
    with full_engine.connect() as conn:
        errors=audit_connection(conn)
        assert any('immutable audit trigger missing' in issue for issue in errors)
