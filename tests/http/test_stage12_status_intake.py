"""Real Flask mini-app routing; CI-only until Flask installed locally.

The incoming HMAC is from the merchant-controlled ingress proxy, NOT a
Safaricom-signed payment receipt; recorded callbacks are never credited.
"""
from datetime import datetime, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType, SimpleNamespace
import sys

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, event, text

flask = pytest.importorskip('flask')

from modules.payment.daraja_status_sandbox import SandboxStatusRequestPending
from modules.payment.status_quarantine import register_ack, sign_ingress

ROOT=Path(__file__).resolve().parents[2]
SECRET='IngressOnly-i2tWQbL3pkU3vJYk8xATs9ZsR44MEYQu7N5dfCWl'


@pytest.fixture
def http_client(tmp_path, monkeypatch):
    engine=create_engine('sqlite+pysqlite:///' + str(tmp_path/'stage12_http.sqlite'))
    @event.listens_for(engine,'connect')
    def fk(connection,_):connection.execute('PRAGMA foreign_keys=ON')
    p=ROOT/'migrations/versions/a12f0b6c9e21_quarantined_status_callbacks.py'
    spec=spec_from_file_location('_stage12_http_migration',p)
    mod=module_from_spec(spec);spec.loader.exec_module(mod)
    with engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):mod.upgrade()
    register_ack(engine, SandboxStatusRequestPending(
        receipt='NEF61H8J60',shortcode='600782',
        originator_conversation_id='stage12-http-orig-ABCD',
        conversation_id='stage12-http-conv-ABCD'),
        now=datetime.now(timezone.utc))
    stub=ModuleType('db.create')
    stub.db=SimpleNamespace(engine=engine, session=SimpleNamespace(rollback=lambda:None))
    monkeypatch.setitem(sys.modules,'db.create',stub)
    path=ROOT/'modules/payment/status_ingress_http.py'
    spec=spec_from_file_location('_stage12_http_adapter_test',path)
    http=module_from_spec(spec);spec.loader.exec_module(http)
    app=flask.Flask('stage12_http_test')
    app.config.update(TESTING=True, PROJECT_ENVIRONMENT='staging',
                      STAGE12_DARAJA_STATUS_INTAKE_ENABLED=True,
                      STAGE12_DARAJA_INGRESS_SECRET=SECRET,
                      SECRET_KEY='A'*48, MOBILE_API_TOKEN='B'*48)
    app.register_blueprint(http.stage12_daraja_bp)
    try:
        yield app, app.test_client(), engine
    finally:
        engine.dispose()


def payload():
    return (b'{"Result":{"ConversationID":"stage12-http-conv-ABCD",'
            b'"OriginatorConversationID":"stage12-http-orig-ABCD",'
            b'"TransactionID":"NEF61H8J60","ResultCode":0}}')


def headers(kind='result', body=None):
    body=body or payload()
    t=int(datetime.now(timezone.utc).timestamp())
    return {'Content-Type':'application/json',
            'X-WaterBill-Status-Timestamp':str(t),
            'X-WaterBill-Status-Signature':sign_ingress(
                SECRET,kind=kind,body=body,timestamp=t)}


def send(client, *, body=None, kind='result', **kwargs):
    body=payload() if body is None else body
    return client.post('/internal/staging/daraja/status/'+kind,
                       data=body,headers=headers(kind,body),
                       base_url='https://localhost',**kwargs)


def test_route_accepts_only_signed_untrusted_review_event(http_client):
    app, client, engine=http_client
    response=send(client)
    assert response.status_code==202
    assert response.json=={'accepted_for_review':True,'duplicate':False,
                            'payment_verified':False,'financial_posting_permitted':False}
    repeat=send(client)
    assert repeat.status_code==202 and repeat.json['duplicate'] is True
    with engine.connect() as con:
        assert con.execute(text('SELECT count(*) FROM daraja_status_events')).scalar_one()==1
        assert con.execute(text('SELECT trust_level FROM daraja_status_events')).scalar_one()=='untrusted'


def test_missing_signature_and_tampered_body_rejected(http_client):
    app,client,engine=http_client
    unauth=client.post('/internal/staging/daraja/status/result',
                       base_url='https://localhost',data=payload(),
                       content_type='application/json')
    assert unauth.status_code==403
    forged=client.post('/internal/staging/daraja/status/result',
                       base_url='https://localhost',data=payload()+b' ',
                       headers=headers())
    assert forged.status_code==403
    with engine.connect() as conn:
        assert conn.execute(text('SELECT COUNT(*) FROM daraja_status_events')).scalar_one()==0


def test_plain_http_and_production_are_fail_closed(http_client):
    app,client,engine=http_client
    msg=client.post('/internal/staging/daraja/status/result',base_url='http://localhost',
                    data=payload(),headers=headers())
    assert msg.status_code==403
    app.config['PROJECT_ENVIRONMENT']='production'
    assert send(client).status_code==503
    app.config['PROJECT_ENVIRONMENT']='staging'
    app.config['STAGE12_DARAJA_STATUS_INTAKE_ENABLED']=False
    assert send(client).status_code==503
    with engine.connect() as conn:
        assert conn.execute(text('SELECT COUNT(*) FROM daraja_status_events')).scalar_one()==0


def test_unknown_kind_and_large_payload_are_refused(http_client):
    app,client,engine=http_client
    assert send(client,kind='invalid').status_code==503
    assert send(client,body=payload()+b'x'*20000).status_code==413
    assert client.post('/internal/staging/daraja/status/result?debug=1',
                       data=payload(),headers=headers(),base_url='https://localhost').status_code==413
    with engine.connect() as con:
        assert con.execute(text('SELECT count(*) FROM daraja_status_events')).scalar_one()==0
