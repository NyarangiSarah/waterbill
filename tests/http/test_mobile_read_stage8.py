"""HTTP-level checks of the *actual* imported Flask mobile-read adapter.

Runs in GitHub CI with Flask installed. Does not replace a full WaterBill
application, branch-ownership or PostgreSQL integration test.
"""
import sys
import types
from types import SimpleNamespace

import pytest

flask = pytest.importorskip('flask')
from modules.utils.mobile_read_http import enforce_staging_read
from modules.utils.mobile_read_policy import issue_read_token
from modules.utils.service_auth import valid_service_bearer


READ_SECRET = 'read-scope-test-zY8s97gDh-AB_cdGH12efkl09XYUVNO4321'
SHARED = 'separate-service-token-ABCDEFGHIJKL-321-nopq-00345'
ENDPOINT = 'mobile_payment_bp.get_payment'
RESOURCE = '/api/mobile/payments/payment-777'


@pytest.fixture
def harness(monkeypatch):
    state = {
        'operator': SimpleNamespace(
            id='op101', user_verified=True, active_inactive_status=None,
            has_reset_password=False,
            permissions=SimpleNamespace(accounts_module=True,
                                        all_branches_data=True, system_privileges=True),
        ), 'db_down': False, 'query_calls': 0, 'view_calls': 0, 'rollbacks': 0,
    }

    class FakeSession:
        def get(self, model, subject):
            state['query_calls'] += 1
            if state['db_down']:
                raise RuntimeError('simulated DB unavailable')
            return state['operator'] if subject == 'op101' else None

        def rollback(self):
            state['rollbacks'] += 1

    orm = SimpleNamespace(session=FakeSession())
    fake_model = types.ModuleType('db.models.admin.user')
    fake_model.User = object
    monkeypatch.setitem(sys.modules, 'db.models.admin.user', fake_model)
    app = flask.Flask('waterbill_mobile_read_gate_test')
    app.config.update(
        SECRET_KEY='independent-session-secret-from-read-and-service-a2',
        MOBILE_API_TOKEN=SHARED,
        MOBILE_READ_TOKEN_SECRET=READ_SECRET,
        OPERATOR_TOKEN_SECRET='another-token-key-independent-of-read-and-service',
        PASSWORD_RECOVERY_KEY='independent-recovery-key-and-other-secret-334455',
    )
    monkeypatch.setenv('PROJECT_ENV', 'staging')
    bp = flask.Blueprint('mobile_payment_bp', __name__)

    @bp.route('/api/mobile/payments/<payment_id>', methods=['GET'])
    def get_payment(payment_id):
        state['view_calls'] += 1
        return flask.jsonify({'payment_id': payment_id, 'reader': flask.g.mobile_read_operator_id})

    app.register_blueprint(bp)

    @app.before_request
    def protect():
        if not valid_service_bearer(flask.request.headers.get('Authorization'), SHARED):
            return flask.jsonify({'error': 'Service identity required'}), 401
        return enforce_staging_read(app, orm)

    def headers(path=RESOURCE, query=b''):
        proof = issue_read_token('op101', READ_SECRET,
                                 endpoint=ENDPOINT, path=path, query=query)
        return {'Authorization': 'Bearer ' + SHARED,
                'X-Operator-Read-Proof': proof}

    with app.test_client() as client:
        yield client, state, app, headers


def test_shared_bearer_alone_never_reaches_data(harness):
    client, state, app, headers = harness
    assert client.get(RESOURCE, headers={'Authorization': 'Bearer ' + SHARED}).status_code == 401
    assert state['view_calls'] == 0


def test_wrong_service_bearer_denied_even_with_good_read_proof(harness):
    client, state, app, headers = harness
    supplied = headers()
    supplied['Authorization'] = 'Bearer bad'
    assert client.get(RESOURCE, headers=supplied).status_code == 401
    assert state['view_calls'] == 0


def test_valid_staging_grant_reads_only_requested_resource(harness):
    client, state, app, headers = harness
    response = client.get(RESOURCE, headers=headers())
    assert response.status_code == 200
    assert response.get_json() == {'payment_id': 'payment-777', 'reader': 'op101'}
    assert state['view_calls'] == 1
    assert client.get('/api/mobile/payments/payment-778', headers=headers()).status_code == 401
    assert client.get(RESOURCE + '?extra=yes', headers=headers()).status_code == 401
    assert state['view_calls'] == 1


def test_current_permission_revoke_blocks_cached_proof(harness):
    client, state, app, headers = harness
    supplied = headers()
    assert client.get(RESOURCE, headers=supplied).status_code == 200
    state['operator'].permissions.all_branches_data = False
    assert client.get(RESOURCE, headers=supplied).status_code == 403
    assert state['view_calls'] == 1


@pytest.mark.parametrize('state_change', [
    ('user_verified', False), ('active_inactive_status', 'suspended'),
    ('has_reset_password', True),
])
def test_disabled_account_never_reaches_payment_records(harness, state_change):
    client, state, app, headers = harness
    setattr(state['operator'], *state_change)
    assert client.get(RESOURCE, headers=headers()).status_code == 403
    assert state['view_calls'] == 0


def test_db_failure_is_503_and_rolls_back(harness):
    client, state, app, headers = harness
    state['db_down'] = True
    assert client.get(RESOURCE, headers=headers()).status_code == 503
    assert state['rollbacks'] == 1
    assert state['view_calls'] == 0


@pytest.mark.parametrize('environment', ['production', 'development', 'test'])
def test_no_environment_other_than_staging_can_read(harness, monkeypatch, environment):
    client, state, app, headers = harness
    monkeypatch.setenv('PROJECT_ENV', environment)
    assert client.get(RESOURCE, headers=headers()).status_code == 503
    assert state['query_calls'] == 0
    assert state['view_calls'] == 0


def test_configured_keys_must_be_independent(harness):
    client, state, app, headers = harness
    app.config['MOBILE_READ_TOKEN_SECRET'] = SHARED
    assert client.get(RESOURCE, headers=headers()).status_code == 503
    assert state['query_calls'] == 0
