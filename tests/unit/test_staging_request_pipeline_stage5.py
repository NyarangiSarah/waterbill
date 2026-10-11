"""Combined identity+request binding+RBAC+actual DB redemption.

Not a Flask HTTP test. The final deployment still requires a running Flask app,
PostgreSQL and an authenticated internal issuer. These checks exercise each
policy step against real SQLAlchemy transactions rather than mocking the ledger.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from modules.utils.action_proof import issue_action_proof, verify_action_proof
from modules.utils.operator_policy import (
    OperatorAuthError, issue_staging_token, validate_operator_user,
)
from modules.utils.staging_replay import redeem_proof, ReplayRejected

ROOT = Path(__file__).resolve().parents[2]
KEY = 'Stage5-identity-provider-key-Staging-N67hR7oQ3!'
NOW = 1800000000
ENDPOINT = 'mobile_payment_bp.apply_bill_settlement'
PATH = '/api/mobile/payments/pay-123/settlements'
BODY = b'{"bill_id":"bill-123","amount":"17.50"}'
IK = 'unique-ledger-action-12345'


def user(*, active=True, verified=True, allowed=True):
    return SimpleNamespace(
        id='operator-5', user_verified=verified,
        active_inactive_status=None if active else 'suspended',
        has_reset_password=False,
        permissions=SimpleNamespace(accounts_module=True, pay_allocations=allowed,
                                    all_branches_data=True),
    )


@pytest.fixture
def engine(tmp_path):
    path = ROOT / 'migrations/versions/f42a0916d77c_staging_request_proof_replay.py'
    spec = spec_from_file_location('_stage5_fullchain_migration', path)
    mig = module_from_spec(spec)
    spec.loader.exec_module(mig)
    database = create_engine('sqlite+pysqlite:///' + str(tmp_path / 'chain.sqlite'))
    with database.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            mig.upgrade()
    yield database
    database.dispose()


def verify_and_redeem(session, operator, *, key=KEY, path=PATH, body=BODY,
                      token=None, signature=None):
    auth = token or issue_staging_token('operator-5', key, now=NOW)
    proof = signature or issue_action_proof(
        auth, key, endpoint=ENDPOINT, method='POST', path=PATH,
        body=BODY, operation_key=IK, now=NOW)
    operator_id = validate_operator_user(operator, 'operator-5', 'apply_settlement')
    verified = verify_action_proof(
        proof, auth, key, endpoint=ENDPOINT, method='POST', path=path,
        body=body, operation_key=IK, now=NOW)
    redeem_proof(session, fingerprint=verified.fingerprint, operator_id=operator_id,
                 action=verified.action)
    return auth, proof


def test_replay_of_real_signed_payment_request_cannot_commit_twice(engine):
    with Session(engine) as first:
        identity, proof = verify_and_redeem(first, user())
    with Session(engine) as second:
        with pytest.raises(ReplayRejected):
            verify_and_redeem(second, user(), token=identity, signature=proof)
    with engine.connect() as conn:
        assert conn.execute(text('SELECT count(*) FROM staging_operator_proof_uses')).scalar_one() == 1


@pytest.mark.parametrize('bad_operator', [
    user(active=False), user(verified=False), user(allowed=False),
    SimpleNamespace(id='operator-5', user_verified=True, has_reset_password=True),
    None,
])
def test_denied_operators_cannot_redeem_any_proof(engine, bad_operator):
    with Session(engine) as session:
        with pytest.raises(OperatorAuthError):
            verify_and_redeem(session, bad_operator)
    with engine.connect() as conn:
        assert conn.execute(text('SELECT count(*) FROM staging_operator_proof_uses')).scalar_one() == 0


def test_request_retargeting_fails_without_burning_unrelated_proof(engine):
    with Session(engine) as session:
        with pytest.raises(OperatorAuthError):
            verify_and_redeem(session, user(), body=BODY.replace(b'17.50', b'71.50'))
    with engine.connect() as conn:
        assert conn.execute(text('SELECT count(*) FROM staging_operator_proof_uses')).scalar_one() == 0


def test_app_guard_orders_per_request_checks_and_never_falls_back():
    text_source = (ROOT / 'app.py').read_text()
    sections = [
        'mobile_write_block_reason(', 'financial_action_for_endpoint(request.endpoint)',
        'verify_staging_token(token, operator_secret)',
        'verify_action_proof(', 'validate_operator_user(operator, operator_id, action)',
        'redeem_proof(db.session,', 'g.operator_id = operator_id',
    ]
    found = [text_source.index(piece) for piece in sections]
    assert found == sorted(found)
    assert '"Operation authorization was already used"' in text_source
    assert '"Operation authorization unavailable"' in text_source
    assert 'request.query_string or request.content_length is None' in text_source
