"""Stage 10 login-bound proof issuance and audit, against a real SQLite DB.

No Flask session is fabricated by production code: fixtures model an earlier
verified password login; the HTTP suite checks actual session/CSRF boundaries.
"""
from datetime import datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, event, text

from modules.auth.read_grant_issuer import (
    FRESH_LOGIN_SECONDS, GRANT_TTL_SECONDS, IssuanceDenied,
    authenticated_staff, issue_authenticated_read_grant, validate_issuance_request,
)
from modules.utils.mobile_read_policy import verify_read_token, MobileReadDenied

AT = 1791633600
KEY = 'waterbill-stage10-testing-read-key-8vTQQKhsco5GP7Ewm#08A8371Z'
ENDPOINT = 'mobile_customer_bp.get_customer'
PATH = '/api/mobile/customers/C-001'
REQUEST = {'endpoint': ENDPOINT, 'path': PATH, 'query': ''}
ROOT = Path(__file__).resolve().parents[2]


def migration():
    path = ROOT / 'migrations/versions/e2c4b861c709_authenticated_scope_review.py'
    spec = spec_from_file_location('_stage10_read_issuer_test_migration', path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def engine(tmp_path):
    engine = create_engine('sqlite+pysqlite:///' + str(tmp_path/'issuer.sqlite'))

    @event.listens_for(engine, 'connect')
    def fk(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')

    with engine.begin() as c:
        c.exec_driver_sql('CREATE TABLE users (id VARCHAR(60) PRIMARY KEY)')
        c.exec_driver_sql('CREATE TABLE branches (id INTEGER PRIMARY KEY)')
        c.exec_driver_sql('CREATE TABLE vending_points (id VARCHAR(60) PRIMARY KEY)')
        with Operations.context(MigrationContext.configure(c)):
            migration().upgrade()
        c.execute(text("INSERT INTO users(id) VALUES ('op1'),('op2')"))
    yield engine
    engine.dispose()


def operator(subject='op1', **changes):
    grant = dict(accounts_module=True, system_privileges=True, all_branches_data=True)
    grant.update(changes.pop('flags', {}))
    data = dict(id=subject, user_verified=True, active_inactive_status=None,
                has_reset_password=False, branch_id=11, auth_epoch=5,
                permissions=SimpleNamespace(**grant))
    data.update(changes)
    return SimpleNamespace(**data)


def logged_session(subject='op1', at=AT-20, epoch=5):
    return {'operator_login_id': subject, 'operator_login_at': at,
            'operator_login_epoch': epoch, 'auth_epoch': epoch}


_DEFAULT = object()

def issue(c, actor=None, session=None, data=_DEFAULT, now=AT):
    return issue_authenticated_read_grant(c, actor=operator() if actor is None else actor,
        session_data=logged_session() if session is None else session,
        signing_key=KEY, request_data=REQUEST if data is _DEFAULT else data, now=now)


def test_real_authenticated_issuer_returns_exact_request_scoped_proof(engine):
    with engine.begin() as c:
        raw = issue(c)
        assert verify_read_token(raw, KEY, endpoint=ENDPOINT, path=PATH, now=AT) == 'op1'
        row = c.execute(text('SELECT operator_id,proof_sha256,request_sha256,auth_epoch,issued_at,expires_at '
                             'FROM staging_read_grant_issues')).mappings().one()
        assert row['operator_id'] == 'op1'
        assert row['auth_epoch'] == 5
        assert row['proof_sha256'] != raw and len(row['proof_sha256']) == 64
        assert row['request_sha256'] != raw and len(row['request_sha256']) == 64
        assert (datetime.fromisoformat(row['expires_at']) - datetime.fromisoformat(row['issued_at'])).total_seconds() == GRANT_TTL_SECONDS
    with pytest.raises(MobileReadDenied):
        verify_read_token(raw, KEY, endpoint=ENDPOINT, path=PATH, now=AT + GRANT_TTL_SECONDS)
    with pytest.raises(MobileReadDenied):
        verify_read_token(raw, KEY, endpoint=ENDPOINT, path=PATH+'-other', now=AT)


@pytest.mark.parametrize('session', [
    {}, {'operator_login_id': 'op2', 'operator_login_at': AT-5, 'operator_login_epoch': 5},
    {'operator_login_id': 'op1', 'operator_login_at': AT-5, 'operator_login_epoch': 4},
    {'operator_login_id': 'op1', 'operator_login_at': AT+1, 'operator_login_epoch': 5},
    {'operator_login_id': 'op1', 'operator_login_at': AT-181, 'operator_login_epoch': 5},
    {'operator_login_id': 'op1', 'operator_login_at': True, 'operator_login_epoch': 5},
    {'operator_login_id': 'op1', 'operator_login_at': AT-1, 'operator_login_epoch': True},
])
def test_session_must_bind_recent_verified_login(session, engine):
    with engine.begin() as c:
        with pytest.raises(IssuanceDenied):
            issue(c, session=session)
        assert c.execute(text('SELECT count(*) FROM staging_read_grant_issues')).scalar_one() == 0


@pytest.mark.parametrize('fault', [
    {'user_verified': False}, {'active_inactive_status': 'disabled'},
    {'has_reset_password': True}, {'permissions': None},
    {'flags': {'accounts_module': False}}, {'flags': {'all_branches_data': 1}},
    {'flags': {'system_privileges': False}}, {'auth_epoch': 6},
])
def test_current_operator_status_and_permissions_take_precedence(engine, fault):
    with engine.begin() as c:
        with pytest.raises(IssuanceDenied):
            issue(c, actor=operator(**fault))
        assert c.execute(text('SELECT count(*) FROM staging_read_grant_issues')).scalar_one() == 0


@pytest.mark.parametrize('data', [
    {'endpoint': ENDPOINT, 'path': PATH},
    dict(REQUEST, operator_id='op2'),
    {'endpoint': 'mobile_payment_bp.create_payment', 'path': PATH, 'query': ''},
    {'endpoint': ENDPOINT, 'path': 'https://example.com/', 'query': ''},
    {'endpoint': ENDPOINT, 'path': PATH+'?x=1', 'query': ''},
    {'endpoint': ENDPOINT, 'path': PATH, 'query': '\r\n'},
    {'endpoint': ENDPOINT, 'path': PATH, 'query': '\u2603'},
    {'endpoint': ENDPOINT, 'path': PATH, 'query': 'x'*2049},
    {'endpoint': ENDPOINT, 'path': PATH, 'query': None},
    [], None,
])
def test_rejects_client_selected_id_financial_purpose_and_bad_envelope(engine, data):
    with engine.begin() as c:
        with pytest.raises(IssuanceDenied):
            issue(c, data=data)
        assert c.execute(text('SELECT count(*) FROM staging_read_grant_issues')).scalar_one() == 0


def test_twelve_grants_per_window_limit_protected_by_durable_db_counter(engine):
    with engine.begin() as c:
        tokens = [issue(c, now=AT+i) for i in range(12)]
        assert len(set(tokens)) == 12
        with pytest.raises(IssuanceDenied, match='rate limit'):
            issue(c, now=AT+12)
    with engine.begin() as c:
        assert c.execute(text('SELECT COUNT(*) FROM staging_read_grant_issues')).scalar_one() == 12
        # This session is no longer freshly authenticated after 5 minutes,
        # so reauthentication is mandatory even though rate window reset.
        with pytest.raises(IssuanceDenied):
            issue(c, now=AT+301)
        raw = issue(c, now=AT+301, session=logged_session(at=AT+300))
        assert verify_read_token(raw, KEY, endpoint=ENDPOINT, path=PATH, now=AT+301) == 'op1'


def test_branch_user_issuer_cannot_issue_broad_report_read(engine):
    branch = operator(flags={'all_branches_data': False})
    with engine.begin() as c:
        proof = issue(c, actor=branch)
        assert verify_read_token(proof, KEY, endpoint=ENDPOINT, path=PATH, now=AT) == 'op1'
        with pytest.raises(IssuanceDenied):
            issue(c, actor=branch, data={'endpoint': 'mobile_payment_bp.get_payments',
                                         'path': '/api/mobile/payments', 'query': ''})


def test_transaction_rollback_does_not_leave_audited_credential(engine):
    with pytest.raises(RuntimeError):
        with engine.begin() as c:
            issue(c)
            raise RuntimeError('simulate persistence failure before token released')
    with engine.connect() as c:
        assert c.execute(text('SELECT COUNT(*) FROM staging_read_grant_issues')).scalar_one() == 0


def test_independent_session_does_not_change_requested_operator_identity(engine):
    session = logged_session(subject='op2')
    with engine.begin() as c:
        with pytest.raises(IssuanceDenied):
            issue(c, session=session)
