"""HTTP tests for the *real* Flask admin decorator using an isolated miniapp.

Runs in GitHub Actions with Flask/Flask-Login installed. No WaterBill database,
real user records, external logins or payment integration are used. These
checks DO NOT substitute for end-to-end WaterBill application smoke tests.
"""
import sys
import types
from types import SimpleNamespace

import pytest

flask = pytest.importorskip('flask')
flask_login = pytest.importorskip('flask_login')
from modules.auth.admin_gate import require_admin
from modules.auth.admin_policy import REQUIRED_ADMIN_FLAGS, csrf_for_session


class LoggedInUser(flask_login.UserMixin):
    def __init__(self, identity):
        self.id = identity


@pytest.fixture
def http_client(monkeypatch):
    state = {'operator': SimpleNamespace(
        id='operator-101', user_verified=True,
        active_inactive_status=None, has_reset_password=False,
        permissions=SimpleNamespace(**{
            flag: True for flags in REQUIRED_ADMIN_FLAGS.values() for flag in flags
        }),
    ), 'down': False, 'rolled_back': False, 'mutations': 0}

    class FakeSession:
        def get(self, model, subject):
            if state['down']:
                raise RuntimeError('simulated offline database')
            return state['operator'] if subject == 'operator-101' else None

        def rollback(self):
            state['rolled_back'] = True

    db = types.ModuleType('db.create')
    db.db = SimpleNamespace(session=FakeSession())
    user_model = types.ModuleType('db.models.admin.user')
    user_model.User = object
    monkeypatch.setitem(sys.modules, 'db.create', db)
    monkeypatch.setitem(sys.modules, 'db.models.admin.user', user_model)

    app = flask.Flask('waterbill_stage6_admin_gate_test')
    app.config['SECRET_KEY'] = 'unit-only-unique-session-key-do-not-deploy'
    login_manager = flask_login.LoginManager(app)

    @login_manager.user_loader
    def load_user(identity):
        return LoggedInUser(identity)

    @app.route('/admin/users/<user_id>', methods=['POST'])
    @flask_login.login_required
    @require_admin('manage_privileges')
    def change_user(user_id):
        state['mutations'] += 1
        return flask.jsonify({'success': True}), 200

    @app.route('/admin/users/<user_id>', methods=['GET'])
    @flask_login.login_required
    @require_admin('view_accounts', allow_self=True)
    def view_user(user_id):
        return flask.jsonify({'success': True}), 200

    with app.test_client() as client:
        yield client, state


def authenticate(client):
    with client.session_transaction() as session:
        session['_user_id'] = 'operator-101'
        session['_fresh'] = True
        return csrf_for_session(session)


def test_real_admin_gate_rejects_anonymous_post(http_client):
    client, state = http_client
    assert client.post('/admin/users/someone').status_code == 401
    assert state['mutations'] == 0


def test_real_admin_gate_requires_csrf(http_client):
    client, state = http_client
    token = authenticate(client)
    assert client.post('/admin/users/someone').status_code == 403
    assert client.post('/admin/users/someone', headers={'X-CSRF-Token': 'x'*43}).status_code == 403
    assert state['mutations'] == 0
    assert client.post('/admin/users/someone', headers={'X-CSRF-Token': token}).status_code == 200
    assert state['mutations'] == 1


def test_real_admin_gate_checks_current_database_permissions_each_time(http_client):
    client, state = http_client
    token = authenticate(client)
    assert client.post('/admin/users/someone', headers={'X-CSRF-Token': token}).status_code == 200
    state['operator'].permissions.system_privileges = False
    assert client.post('/admin/users/someone', headers={'X-CSRF-Token': token}).status_code == 403
    assert state['mutations'] == 1


def test_real_admin_gate_revoked_user_or_scope_never_changes_data(http_client):
    client, state = http_client
    token = authenticate(client)
    state['operator'].active_inactive_status = 'suspended'
    assert client.post('/admin/users/someone', headers={'X-CSRF-Token': token}).status_code == 403
    state['operator'].active_inactive_status = None
    state['operator'].user_verified = False
    assert client.post('/admin/users/someone', headers={'X-CSRF-Token': token}).status_code == 403
    assert state['mutations'] == 0


def test_real_admin_gate_database_failure_fails_closed(http_client):
    client, state = http_client
    token = authenticate(client)
    state['down'] = True
    assert client.post('/admin/users/someone', headers={'X-CSRF-Token': token}).status_code == 503
    assert state['rolled_back']
    assert state['mutations'] == 0


def test_self_read_exception_not_other_person_data(http_client):
    client, state = http_client
    authenticate(client)
    state['operator'].permissions = None
    assert client.get('/admin/users/operator-101').status_code == 200
    assert client.get('/admin/users/operator-102').status_code == 403
