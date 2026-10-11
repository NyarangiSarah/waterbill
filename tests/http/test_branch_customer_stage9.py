"""Flask mini-app HTTP test of the *actual* Stage 9 customer route and gate.

This test uses SQLite rows and a deliberately small fake ORM adapter; it is
not a substitute for testing the full Flask-SQLAlchemy app with PostgreSQL.
"""
import importlib.util
import sys
import types
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, text
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext

flask = pytest.importorskip('flask')

from modules.auth.branch_scope import scoped_customer_ids
from modules.utils.mobile_read_http import enforce_staging_read
from modules.utils.mobile_read_policy import issue_read_token
from modules.utils.service_auth import valid_service_bearer

ROOT = Path(__file__).resolve().parents[2]
READ_KEY = 'stage9-staging-read-HJkV5aznL42mUPgqrO86ciYSD0x-=!29'
SERVICE = 'stage9-service-VAZxb3SMQM837a5nNr-345yPc06n'
CUSTOMER_PATH = '/api/mobile/customers/C-101'
CUSTOMER_EP = 'mobile_customer_bp.get_customer'


@pytest.fixture
def miniapp(tmp_path, monkeypatch):
    engine = create_engine('sqlite+pysqlite:///' + str(tmp_path/'branch_http.sqlite'))
    md = MetaData()
    Table('users', md, Column('id', String(60), primary_key=True))
    Table('branches', md, Column('id', Integer, primary_key=True))
    Table('vending_points', md, Column('id', String(60), primary_key=True))
    customers = Table('customers', md, Column('id', String(60), primary_key=True),
                      Column('customer_number', String(60), nullable=False),
                      Column('vending_point_id', String(60), nullable=False))
    md.create_all(engine)
    spec = importlib.util.spec_from_file_location('stage9_http_migration',
                ROOT/'migrations/versions/b942ae8139c1_reviewed_vending_branch_scopes.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    with engine.begin() as c:
        with Operations.context(MigrationContext.configure(c)):
            m.upgrade()
        c.execute(text("INSERT INTO users(id) VALUES ('reviewer'), ('approver')"))
        c.execute(text('INSERT INTO branches(id) VALUES (1), (2)'))
        c.execute(text("INSERT INTO vending_points(id) VALUES ('vp1'), ('vp2')"))
        c.execute(text("INSERT INTO customers(id,customer_number,vending_point_id) "
                       "VALUES ('c1','C-101','vp1'),('c2','C-102','vp2')"))
        c.execute(text("INSERT INTO vending_point_branch_scopes "
                       "(vending_point_id,branch_id,evidence_sha256,verified_by,"
                       "approved_by,approved_at) VALUES ('vp1',1,:h,'reviewer','approver',:d)"),
                  {'h': 'f'*64, 'd': datetime(2026, 1, 1)})
    state = {'calls': [], 'operator': SimpleNamespace(
        id='op1', user_verified=True, active_inactive_status=None,
        has_reset_password=False, branch_id=1,
        permissions=SimpleNamespace(accounts_module=True, system_privileges=True,
                                    all_branches_data=False))}

    class FakeDBSession:
        def get(self, _model, operator_id):
            return state['operator'] if operator_id == 'op1' else None

        def rollback(self):
            state['calls'].append('rollback')

    session = FakeDBSession()

    class CustomerService:
        def get_customer_by_number(self, number):
            state['calls'].append('global')
            with engine.connect() as c:
                row = c.execute(customers.select().where(
                    customers.c.customer_number == number)).mappings().first()
                return {'id': row['id']} if row else None

        def get_customer_by_number_scoped(self, number, branch):
            state['calls'].append('scoped')
            with engine.connect() as c:
                ids = c.execute(scoped_customer_ids(customers, branch_id=branch,
                                                    customer_number=number)).scalars().all()
            return {'id': ids[0]} if ids else None

    def db_stub():
        module = types.ModuleType('db.create')
        module.db = SimpleNamespace(session=session)
        return module

    customer_stub = types.ModuleType('modules.customer.customer')
    customer_stub.Customers = CustomerService
    user_stub = types.ModuleType('db.models.admin.user')
    user_stub.User = object
    monkeypatch.setitem(sys.modules, 'db.create', db_stub())
    monkeypatch.setitem(sys.modules, 'modules.customer.customer', customer_stub)
    monkeypatch.setitem(sys.modules, 'db.models.admin.user', user_stub)
    routes_spec = importlib.util.spec_from_file_location('stage9_customer_route_http',
                                                          ROOT/'views/api2/customers.py')
    routes = importlib.util.module_from_spec(routes_spec)
    routes_spec.loader.exec_module(routes)
    app = flask.Flask('stage9_http_gate')
    app.config.update(SECRET_KEY='a'*50, MOBILE_API_TOKEN=SERVICE,
                      MOBILE_READ_TOKEN_SECRET=READ_KEY,
                      OPERATOR_TOKEN_SECRET='b'*50,
                      PASSWORD_RECOVERY_KEY='c'*50)
    monkeypatch.setenv('PROJECT_ENV', 'staging')
    app.register_blueprint(routes.mobile_customer_bp)

    @app.before_request
    def gated():
        if not valid_service_bearer(flask.request.headers.get('Authorization'), SERVICE):
            return flask.jsonify({'error': 'Not authenticated'}), 401
        return enforce_staging_read(app, SimpleNamespace(session=session))

    def headers(path=CUSTOMER_PATH, endpoint=CUSTOMER_EP):
        proof = issue_read_token('op1', READ_KEY, endpoint=endpoint,
                                 path=path, query=b'')
        return {'Authorization': 'Bearer ' + SERVICE,
                'X-Operator-Read-Proof': proof}
    try:
        with app.test_client() as client:
            yield client, engine, state, headers
    finally:
        engine.dispose()


def test_single_customer_uses_database_scope_not_global_fetch(miniapp):
    client, _, state, headers = miniapp
    response = client.get(CUSTOMER_PATH, headers=headers())
    assert response.status_code == 200 and response.get_json() == {'id': 'c1'}
    assert state['calls'] == ['scoped']


def test_unmapped_and_wrong_branch_customer_are_not_visible(miniapp):
    client, _, state, headers = miniapp
    other = '/api/mobile/customers/C-102'
    assert client.get(other, headers=headers(path=other)).status_code == 404
    assert state['calls'] == ['scoped']
    state['operator'].branch_id = 2
    assert client.get(CUSTOMER_PATH, headers=headers()).status_code == 404
    assert 'global' not in state['calls']


def test_branch_scoped_operator_cannot_use_customer_list(miniapp):
    client, _, state, headers = miniapp
    path = '/api/mobile/customers'
    response = client.get(path, headers=headers(path=path, endpoint='mobile_customer_bp.get_customers'))
    assert response.status_code == 403
    assert not state['calls']


def test_global_permission_uses_global_path(miniapp):
    client, _, state, headers = miniapp
    state['operator'].permissions.all_branches_data = True
    response = client.get(CUSTOMER_PATH, headers=headers())
    assert response.status_code == 200
    assert state['calls'] == ['global']


def test_expired_approval_does_not_fallback_to_global(miniapp):
    client, engine, state, headers = miniapp
    with engine.begin() as c:
        c.execute(text("UPDATE vending_point_branch_scopes SET revoked_at='2026-01-02 00:00:00'"))
    assert client.get(CUSTOMER_PATH, headers=headers()).status_code == 404
    assert 'global' not in state['calls']


def test_production_rejects_both_global_and_branch_access(miniapp, monkeypatch):
    client, _, state, headers = miniapp
    monkeypatch.setenv('PROJECT_ENV', 'production')
    assert client.get(CUSTOMER_PATH, headers=headers()).status_code == 503
    assert not state['calls']
