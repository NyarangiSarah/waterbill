"""Adversarial Stage 12: no callback can become verified money.

All database tests use throwaway in-memory SQLite and injected fake provider
responses. PostgreSQL-only row locking is checked in a separate CI test.
"""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import hashlib
import json

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError

from modules.payment.daraja_status_sandbox import SandboxStatusRequestPending
from modules.payment.status_quarantine import (
    QuarantineError, MAX_CALLBACK_BYTES, MAX_EVENTS_PER_QUERY,
    register_ack, record_untrusted_callback, sign_ingress,
    verify_ingress, ingest_signed_callback, _parse_callback,
)
from scripts.stage11_migration_check import upgrade_chain

NOW = datetime(2026, 10, 10, 10, 0, tzinfo=timezone.utc)
SECRET = 'Stage12-Gateway-vLeq0V2DIJab9KAENr9Z3NX4Yp51Q0C6L6eF9AtS'


@pytest.fixture
def engine():
    db = create_engine('sqlite+pysqlite:///:memory:')
    @event.listens_for(db, 'connect')
    def keys(c, _):
        c.execute('PRAGMA foreign_keys=ON')
    from pathlib import Path
    from importlib.util import spec_from_file_location, module_from_spec
    file = Path(__file__).resolve().parents[2] / 'migrations/versions/a12f0b6c9e21_quarantined_status_callbacks.py'
    spec = spec_from_file_location('_stage12_isolated_migration', file)
    revision = module_from_spec(spec)
    spec.loader.exec_module(revision)
    with db.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            revision.upgrade()
    yield db
    db.dispose()


def ack(**changes):
    return replace(SandboxStatusRequestPending(
        receipt='NEF61H8J60', shortcode='600782',
        originator_conversation_id='s12-originator-ABC123',
        conversation_id='s12-conversation-ABC123',
    ), **changes)


def callback(*, originator=None, conversation=None, receipt=None, code=0,
             extra=None, raw=False):
    result = dict(
        OriginatorConversationID=originator or ack().originator_conversation_id,
        ConversationID=conversation or ack().conversation_id,
        TransactionID=receipt or ack().receipt,
        ResultCode=code,
    )
    if extra is not None:
        result['ResultParameters'] = {'ResultParameter': extra}
    data = {'Result': result}
    return data if raw else json.dumps(data, separators=(',', ':')).encode('utf-8')


def recorded(engine, kind='result', body=None, now=None):
    return record_untrusted_callback(engine, body or callback(), kind=kind, now=now or NOW)


def counts(engine):
    with engine.connect() as conn:
        return (conn.execute(text('SELECT COUNT(*) FROM daraja_status_queries')).scalar_one(),
                conn.execute(text('SELECT COUNT(*) FROM daraja_status_events')).scalar_one())


def test_register_ack_is_durable_and_untrusted(engine):
    identity = register_ack(engine, ack(), now=NOW)
    assert isinstance(identity, str) and len(identity) == 36
    with engine.connect() as conn:
        row = conn.execute(text('SELECT * FROM daraja_status_queries')).mappings().one()
        assert row['state'] == 'pending'
        assert row['id'] == identity
        assert row['receipt_sha256'] == hashlib.sha256(ack().receipt.encode()).hexdigest()
        assert ack().receipt not in str(row)
        assert row['created_at'] < row['expires_at']
    assert counts(engine) == (1, 0)


@pytest.mark.parametrize('overrides', [
    {'receipt':'bad'}, {'shortcode':'666'}, {'conversation_id':'not valid'},
    {'originator_conversation_id':'!!!'},
    {'payment_verified':True}, {'financial_posting_permitted':True},
    {'request_accepted':False},
])
def test_invalid_ack_never_enters_registry(engine, overrides):
    with pytest.raises(QuarantineError):
        register_ack(engine, ack(**overrides), now=NOW)
    assert counts(engine) == (0, 0)


def test_repeated_provider_ack_never_creates_another_query(engine):
    register_ack(engine, ack(), now=NOW)
    with pytest.raises(QuarantineError, match='already'):
        register_ack(engine, ack(), now=NOW)
    assert counts(engine) == (1, 0)


def test_result_stored_once_even_if_whitespace_changes(engine):
    qid = register_ack(engine, ack(), now=NOW)
    a = recorded(engine)
    b = recorded(engine, body=json.dumps(callback(raw=True), sort_keys=True, indent=2).encode())
    assert a.query_id == b.query_id == qid
    assert a.state == 'result_seen' and a.duplicate is False
    assert b.state == 'result_seen' and b.duplicate is True
    assert not a.payment_verified and not a.financial_posting_permitted
    assert counts(engine) == (1, 1)
    with engine.connect() as conn:
        event = conn.execute(text('SELECT * FROM daraja_status_events')).mappings().one()
        assert event['reported_result_code'] == '0'
        assert event['trust_level'] == 'untrusted'
        assert event['query_id'] == qid
        assert 'Result' not in event and 'TransAmount' not in event


@pytest.mark.parametrize('difference', [
    {'originator':'s12-wrong-orig-234'},
    {'conversation':'s12-other-conversation'},
    {'receipt':'MZA1234567'},
])
def test_forged_or_mismatched_callback_is_not_persisted(engine, difference):
    register_ack(engine, ack(), now=NOW)
    with pytest.raises(QuarantineError):
        recorded(engine, body=callback(**difference))
    assert counts(engine) == (1, 0)


@pytest.mark.parametrize('invalid', [
    b'', b'[]', b'{}', b'null', b'{"Result":{}}',
    b'{"Result":{"OriginatorConversationID":"abc","ResultCode":true}}',
    b'{"Result":{"ResultCode":NaN}}',
    b'{"Result":1}', b'{"Result":', b'\xff\xf0', b'0'*MAX_CALLBACK_BYTES,
    b'{' + b' ' * (MAX_CALLBACK_BYTES + 1) + b'}',
    b'{"Result":{"ConversationID":"hi","ConversationID":"hi"}}',
])
def test_invalid_json_payload_is_rejected_before_database_write(engine, invalid):
    register_ack(engine, ack(), now=NOW)
    with pytest.raises(QuarantineError):
        record_untrusted_callback(engine, invalid, kind='result', now=NOW)
    assert counts(engine) == (1, 0)


@pytest.mark.parametrize('code', [True, False, {}, [], None, 'bad code', 'x'*41, 1.25])
def test_bad_reported_result_codes_cannot_enter_quarantine(engine, code):
    register_ack(engine, ack(), now=NOW)
    with pytest.raises(QuarantineError):
        recorded(engine, body=callback(code=code))
    assert counts(engine) == (1, 0)


def test_late_or_before_issuance_callback_is_rejected(engine):
    register_ack(engine, ack(), now=NOW)
    for moment in [NOW - timedelta(seconds=1), NOW + timedelta(minutes=30, seconds=1)]:
        with pytest.raises(QuarantineError, match='permitted window'):
            recorded(engine, now=moment)
    assert counts(engine) == (1, 0)


def test_result_timeout_conflict_remains_untrusted(engine):
    register_ack(engine, ack(), now=NOW)
    a = recorded(engine)
    b = recorded(engine, kind='timeout')
    assert (a.state, b.state) == ('result_seen','conflicted')
    with engine.connect() as conn:
        assert conn.execute(text('SELECT state FROM daraja_status_queries')).scalar_one() == 'conflicted'
        assert set(conn.execute(text('SELECT trust_level FROM daraja_status_events')).scalars()) == {'untrusted'}
    assert counts(engine) == (1, 2)


def test_conflicting_result_codes_are_retained_for_manual_review(engine):
    register_ack(engine, ack(), now=NOW)
    recorded(engine)
    second = recorded(engine, body=callback(code=5001))
    assert second.state == 'conflicted'
    assert counts(engine) == (1, 2)


def test_different_result_parameter_sets_are_not_independent_settlement_proof(engine):
    register_ack(engine, ack(), now=NOW)
    first = recorded(engine, body=callback(extra=[{'Key':'ReceiptNo','Value':'NEF61H8J60'}]))
    second = recorded(engine, body=callback(extra=[{'Key':'PersonalInfo','Value':'John 0712345678'}]))
    assert first.state == 'result_seen'
    assert second.state == 'conflicted'
    with engine.connect() as conn:
        stored = str(conn.execute(text('SELECT * FROM daraja_status_events')).all())
    assert 'John' not in stored and '0712345678' not in stored
    assert not second.financial_posting_permitted


def test_event_cap_prevents_unlimited_storage_but_allows_idempotent_replay(engine):
    register_ack(engine, ack(), now=NOW)
    for n in range(MAX_EVENTS_PER_QUERY):
        recorded(engine, body=callback(code=100+n))
    assert counts(engine) == (1, MAX_EVENTS_PER_QUERY)
    with pytest.raises(QuarantineError, match='limit'):
        recorded(engine, body=callback(code=200))
    repeat = recorded(engine, body=callback(code=100))
    assert repeat.duplicate
    assert counts(engine) == (1, MAX_EVENTS_PER_QUERY)


def test_downgrade_wont_destroy_reconciliation_audit(engine):
    register_ack(engine, ack(), now=NOW)
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path
    p = Path(__file__).resolve().parents[2] / 'migrations/versions/a12f0b6c9e21_quarantined_status_callbacks.py'
    spec = spec_from_file_location('_stage12_downgrade', p)
    mod = module_from_spec(spec); spec.loader.exec_module(mod)
    with engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            with pytest.raises(RuntimeError, match='Cannot discard'):
                mod.downgrade()
    assert counts(engine) == (1, 0)


def test_database_enforces_fk_trust_digest_and_duplicate_replay(engine):
    register_ack(engine, ack(), now=NOW)
    recorded(engine)
    with engine.connect() as conn:
        exemplar = conn.execute(text('SELECT * FROM daraja_status_events')).mappings().one()
    for mutations in (
        {'id':'no-parent', 'query_id':'bogus'},
        {'id':'trusted','trust_level':'trusted'},
        {'id':'duplicate'},
        {'id':'bad-kind','event_kind':'verified'},
        {'id':'bad-hash','receipt_sha256':'a'},
    ):
        row = dict(exemplar)
        row.update(mutations)
        row['observed_at'] = datetime.fromisoformat(row['observed_at'])
        with engine.begin() as conn:
            from modules.payment.status_quarantine import events
            with pytest.raises(IntegrityError):
                conn.execute(events.insert().values(**row))
    assert counts(engine) == (1, 1)


@pytest.mark.parametrize('tamper', ['kind', 'body', 'timestamp', 'signature', 'secret'])
def test_ingress_hmac_is_bound_to_exact_staging_request(tamper):
    body = callback()
    timestamp = str(int(NOW.timestamp()))
    signature = sign_ingress(SECRET, kind='result', body=body, timestamp=int(timestamp))
    args = dict(secret=SECRET, kind='result', body=body,
                timestamp=timestamp, signature=signature, now=NOW)
    if tamper == 'kind': args['kind'] = 'timeout'
    if tamper == 'body': args['body'] += b' '
    if tamper == 'timestamp': args['timestamp'] = str(int(timestamp) + 1)
    if tamper == 'signature': args['signature'] = 'sha256=' + 'a'*64
    if tamper == 'secret': args['secret'] = SECRET[::-1]
    with pytest.raises(QuarantineError):
        verify_ingress(**args)


@pytest.mark.parametrize('age', [-181, 181, -30000, 30000])
def test_ingress_signed_request_expires(age):
    body = callback()
    ts = int(NOW.timestamp()) + age
    signature = sign_ingress(SECRET, kind='result', body=body, timestamp=ts)
    with pytest.raises(QuarantineError, match='Expired'):
        verify_ingress(SECRET, kind='result', body=body, timestamp=str(ts),
                       signature=signature, now=NOW)


@pytest.mark.parametrize('bad', ['too-short', 'REPLACE_X'+ 'z'*45, 'X'*80, None, '', 'k'*49])
def test_ingress_requires_distinct_high_entropy_secret(bad):
    with pytest.raises(QuarantineError):
        sign_ingress(bad, kind='result', body=callback(), timestamp=int(NOW.timestamp()))


def test_staging_only_intake_does_not_post_payment_even_on_success(engine):
    register_ack(engine, ack(), now=NOW)
    body = callback(code=0)
    ts = str(int(NOW.timestamp()))
    signature = sign_ingress(SECRET, kind='result', body=body, timestamp=int(ts))
    fields = dict(body=body, kind='result', timestamp=ts, signature=signature,
                  secret=SECRET, now=NOW)
    for d,e in [('production',True), ('development',True), ('staging',False)]:
        with pytest.raises(QuarantineError, match='disabled'):
            ingest_signed_callback(engine, **fields, deployment=d, enabled=e)
    assert counts(engine) == (1,0)
    result = ingest_signed_callback(engine, **fields, deployment='staging', enabled=True)
    duplicate = ingest_signed_callback(engine, **fields, deployment='staging', enabled=True)
    assert result.state == 'result_seen' and not result.duplicate
    assert duplicate.duplicate
    assert result.payment_verified is False and result.financial_posting_permitted is False
    assert counts(engine) == (1,1)


def test_valid_signature_cannot_override_secret_separation(engine):
    register_ack(engine, ack(), now=NOW)
    body = callback()
    ts = str(int(NOW.timestamp()))
    proof = sign_ingress(SECRET, kind='result', body=body, timestamp=int(ts))
    with pytest.raises(QuarantineError, match='Independent'):
        ingest_signed_callback(engine, body=body, kind='result', timestamp=ts,
                               signature=proof, secret=SECRET, deployment='staging',
                               enabled=True, now=NOW, other_secrets=(SECRET,))
    assert counts(engine) == (1,0)


def test_complete_upgrade_chain_keeps_payment_ledger_untouched():
    full = create_engine('sqlite+pysqlite:///:memory:')
    @event.listens_for(full,'connect')
    def foreign(c, _):c.execute('PRAGMA foreign_keys=ON')
    try:
        with full.begin() as connection:
            assert len(upgrade_chain(connection)) == 8
            before = connection.execute(text('SELECT COUNT(*) FROM payments')).scalar_one()
        register_ack(full, ack(), now=NOW)
        recorded(full)
        with full.connect() as connection:
            assert connection.execute(text('SELECT COUNT(*) FROM payments')).scalar_one() == before
            assert connection.execute(text('SELECT COUNT(*) FROM settlement_entries')).scalar_one() == 0
    finally:
        full.dispose()


def test_database_immutability_triggers_block_update_and_delete(engine):
    register_ack(engine, ack(), now=NOW)
    recorded(engine)
    with engine.begin() as conn:
        with pytest.raises(Exception, match='immutable'):
            conn.exec_driver_sql("UPDATE daraja_status_events SET trust_level='untrusted'")
    with engine.begin() as conn:
        with pytest.raises(Exception, match='immutable'):
            conn.exec_driver_sql('DELETE FROM daraja_status_events')
    assert counts(engine) == (1,1)


def test_empty_quarantine_can_be_safely_downgraded(engine):
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path
    p = Path(__file__).resolve().parents[2] / 'migrations/versions/a12f0b6c9e21_quarantined_status_callbacks.py'
    spec = spec_from_file_location('_stage12_empty_downgrade', p)
    mod = module_from_spec(spec); spec.loader.exec_module(mod)
    with engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            mod.downgrade()
    assert not inspect(engine).has_table('daraja_status_queries')
    assert not inspect(engine).has_table('daraja_status_events')


@pytest.mark.parametrize('overrides', [
    {'receipt': None}, {'shortcode': None}, {'conversation_id': None},
    {'originator_conversation_id': 123},
])
def test_malformed_ack_types_rejected_without_type_errors(engine, overrides):
    with pytest.raises(QuarantineError):
        register_ack(engine, ack(**overrides), now=NOW)
    assert counts(engine) == (0,0)
