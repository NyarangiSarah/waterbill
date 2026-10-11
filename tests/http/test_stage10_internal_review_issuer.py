"""Actual Stage 10 Flask blueprint tests with isolated SQLite SQLAlchemy.

A fake login manager and fake DB user repository stand in for WaterBill's full
app, but requests pass through the REAL Flask decorators/CSRF/origin checks.
No real staff identities, production schema, payment credentials, or provider.
"""
import sys
import types
import time
from datetime import datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

flask = pytest.importorskip('flask')
flask_login = pytest.importorskip('flask_login')

from modules.auth.admin_policy import csrf_for_session
from modules.auth.stage10_http import stage10_bp
from modules.utils.mobile_read_policy import verify_read_token

BASE = 'https://localhost'
KEY = 'Stage10-HTTP-Read-Hf8d5aYUt2qCDpnR4vqJEo72TuPhA4x8N'
ROOT = Path(__file__).resolve().parents[2]


def rev(filename, alias):
    spec = spec_from_file_location(alias, ROOT / 'migrations/versions' / filename)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class LoggedUser(flask_login.UserMixin):
    def __init__(self, identity):
        self.id = identity


@pytest.fixture
def local_client(tmp_path, monkeypatch):
    engine = create_engine('sqlite+pysqlite:///' + str(tmp_path/'stage10_http.sqlite'))

    @event.listens_for(engine, 'connect')
    def foreign_keys(c, _):
        c.execute('PRAGMA foreign_keys = ON')

    with engine.begin() as c:
        c.exec_driver_sql('CREATE TABLE users(id VARCHAR(60) PRIMARY KEY)')
        c.exec_driver_sql('CREATE TABLE branches(id INTEGER PRIMARY KEY)')
        c.exec_driver_sql('CREATE TABLE vending_points(id VARCHAR(60) PRIMARY KEY)')
        with Operations.context(MigrationContext.configure(c)):
            rev('b942ae8139c1_reviewed_vending_branch_scopes.py','_s9_http10').upgrade()
            rev('e2c4b861c709_authenticated_scope_review.py','_s10_http10').upgrade()
        c.execute(text("INSERT INTO users(id) VALUES ('op1'),('op2')"))
        c.execute(text('INSERT INTO branches(id) VALUES (1), (2)'))
        c.execute(text("INSERT INTO vending_points(id) VALUES ('vp1'),('vp2')"))

    class DBQuery:
        def __init__(self, repository):
            self.repo = repository
            self.identity = None
        def filter_by(self, **kwargs):
            self.identity = kwargs.get('id')
            return self
        def with_for_update(self):
            return self
        def one_or_none(self):
            return self.repo.actors.get(self.identity)

    class DBSession:
        def __init__(self):
            self.session = Session(engine)
            flags = dict(admin_page=True, branches_clusters=True,
                         all_branches_data=True, update_permissions=True,
                         system_privileges=True, accounts_module=True)
            self.actors = {
                ident: SimpleNamespace(id=ident, auth_epoch=5, user_verified=True,
                    active_inactive_status=None, has_reset_password=False,
                    branch_id=1, permissions=SimpleNamespace(**flags))
                for ident in ('op1','op2')
            }
        def query(self, _model):
            return DBQuery(self)
        def get(self, _model, identity):
            return self.actors.get(identity)
        def connection(self):
            return self.session.connection()
        def commit(self):
            return self.session.commit()
        def rollback(self):
            return self.session.rollback()

    fake_db = DBSession()
    db_stub = types.ModuleType('db.create')
    db_stub.db = SimpleNamespace(session=fake_db)
    user_stub = types.ModuleType('db.models.admin.user')
    user_stub.User = object
    monkeypatch.setitem(sys.modules, 'db.create', db_stub)
    monkeypatch.setitem(sys.modules, 'db.models.admin.user', user_stub)
    monkeypatch.setenv('PROJECT_ENV', 'staging')

    app = flask.Flask('stage10_review_http')
    app.config.update(SECRET_KEY='stage10-test-cookie-secret-QkvOnPr0zz08RY4=',
        MOBILE_API_TOKEN='stage10-test-shared-backend-9aQYsK307V0c',
        OPERATOR_TOKEN_SECRET='stage10-test-individual-operator-90uMvKS73d0$',
        MOBILE_READ_TOKEN_SECRET=KEY, STAGING_ADMIN_ORIGIN=BASE,
        PASSWORD_RECOVERY_KEY='stage10-test-recovery-dNw27Mw32',
        SESSION_COOKIE_SECURE=True)
    login_manager = flask_login.LoginManager(app)
    @login_manager.user_loader
    def load_user(identity):
        return LoggedUser(identity) if identity in fake_db.actors else None
    app.register_blueprint(stage10_bp)
    with app.test_client() as client:
        yield client, fake_db, engine, monkeypatch
    fake_db.session.close()
    engine.dispose()


def authenticate(client, identity='op1', *, recent=True):
    with client.session_transaction(base_url=BASE) as session:
        session['_user_id'] = identity
        session['_fresh'] = True
        session['operator_login_id'] = identity
        session['operator_login_epoch'] = 5
        session['operator_login_at'] = int(time.time()) if recent else int(time.time())-500
        session['auth_epoch'] = 5
        return csrf_for_session(session)


def post(client, url, data, token, *, origin=BASE, base=BASE):
    headers = {'Origin': origin}
    if token is not None:
        headers['X-CSRF-Token'] = token
    return client.post(url, json=data, headers=headers, base_url=base)


def test_review_writes_have_real_flask_login_csrf_origin_and_audit(local_client):
    client, repository, engine, _ = local_client
    url = '/api/internal/staging/branch-reviews'
    data = {'vending_point_id': 'vp1', 'branch_id': 1, 'evidence_sha256': 'a'*64}
    assert post(client, url, data, None).status_code == 401
    csrf = authenticate(client)
    assert post(client, url, data, None).status_code == 403
    assert post(client, url, data, csrf, origin='https://evil.example').status_code == 403
    assert post(client, url, data, csrf, base='http://localhost', origin='http://localhost').status_code in {401, 403}
    result = post(client, url, data, csrf)
    assert result.status_code == 201, result.get_json()
    assert result.headers['Cache-Control'].startswith('no-store')
    review_id = result.get_json()['review_id']
    assert post(client, f'{url}/{review_id}/approve', {}, csrf).status_code == 409
    csrf = authenticate(client, 'op2')
    result = post(client, f'{url}/{review_id}/approve', {}, csrf)
    assert result.status_code == 200, result.get_json()
    with engine.connect() as c:
        assert c.execute(text("SELECT approved_by FROM vending_point_branch_scopes WHERE vending_point_id='vp1'")).scalar_one() == 'op2'
        assert c.execute(text("SELECT count(*) FROM scope_review_events")).scalar_one() == 2
    csrf = authenticate(client, 'op1')
    result = post(client, f'{url}/{review_id}/revoke', {}, csrf)
    assert result.status_code == 200, result.get_json()
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM vending_point_branch_scopes WHERE revoked_at IS NOT NULL")).scalar_one() == 1
        assert c.execute(text('SELECT count(*) FROM scope_review_events')).scalar_one() == 3


def test_staging_read_grant_denies_anonymous_stale_cross_origin_and_payment(local_client):
    client, repository, engine, monkeypatch = local_client
    url = '/api/internal/staging/read-grants'
    data = {'endpoint': 'mobile_customer_bp.get_customer',
            'path': '/api/mobile/customers/C101', 'query': ''}
    assert post(client, url, data, None).status_code == 401
    token = authenticate(client, recent=False)
    assert post(client, url, data, token).status_code == 403
    token = authenticate(client)
    assert post(client, url, data, token, origin='https://another.example').status_code == 403
    assert post(client, url, dict(data, operator_id='op2'), token).status_code == 403
    assert post(client, url, dict(data, endpoint='mobile_payment_bp.create_payment'), token).status_code == 403
    res = post(client, url, data, token)
    assert res.status_code == 201, res.get_json()
    proof = res.get_json()['read_proof']
    assert verify_read_token(proof, KEY, endpoint=data['endpoint'],path=data['path']) == 'op1'
    assert res.headers['Cache-Control'].startswith('no-store')
    repository.actors['op1'].user_verified = False
    assert post(client, url, data, token).status_code == 403
    repository.actors['op1'].user_verified = True
    monkeypatch.setenv('PROJECT_ENV', 'production')
    assert post(client, url, data, token).status_code == 503
