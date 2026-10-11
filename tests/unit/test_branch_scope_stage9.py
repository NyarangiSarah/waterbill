"""Stage 9: real SQL query/constraint tests, not post-fetch mocked filtering."""
from datetime import datetime, timedelta
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path
from types import SimpleNamespace

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import (
    Column, DateTime, Integer, MetaData, String, Table, create_engine, event,
    inspect, select, text,
)
from sqlalchemy.exc import IntegrityError

from modules.auth.branch_scope import ScopeDenied, scoped_customer_ids, scope_integrity_errors
from modules.utils.mobile_read_policy import (
    MobileReadDenied, authorize_branch_customer_read, authorize_read_user,
)

ROOT = Path(__file__).resolve().parents[2]
spec = spec_from_file_location('stage9_scope_migration', ROOT / 'migrations/versions/b942ae8139c1_reviewed_vending_branch_scopes.py')
migration = module_from_spec(spec)
spec.loader.exec_module(migration)
CLOCK = datetime(2026, 10, 9, 10, 0)


@pytest.fixture
def ownership_db(tmp_path):
    engine = create_engine('sqlite+pysqlite:///' + str(tmp_path / 'scope.sqlite'))

    @event.listens_for(engine, 'connect')
    def enable_fk(connection, _):
        connection.execute('PRAGMA foreign_keys = ON')

    md = MetaData()
    Table('users', md, Column('id', String(60), primary_key=True))
    Table('branches', md, Column('id', Integer, primary_key=True))
    Table('vending_points', md, Column('id', String(60), primary_key=True))
    customers = Table('customers', md,
                      Column('id', String(60), primary_key=True),
                      Column('customer_number', String(60), nullable=False, unique=True),
                      Column('vending_point_id', String(60), nullable=False))
    md.create_all(engine)
    with engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
        conn.execute(text("INSERT INTO users(id) VALUES ('checker'), ('approver'), ('person3')"))
        conn.execute(text('INSERT INTO branches(id) VALUES (11), (22)'))
        conn.execute(text("INSERT INTO vending_points(id) VALUES ('vp11'), ('vp22'), ('unassigned')"))
        conn.execute(text("INSERT INTO customers(id,customer_number,vending_point_id) VALUES "
                          "('c11','A-11','vp11'),('c22','B-22','vp22'),"
                          "('cx','NOMAP-01','unassigned')"))
    try:
        yield engine, customers
    finally:
        engine.dispose()


def assign(conn, point='vp11', branch=11, verified='checker', approved='approver',
           approved_at=CLOCK, revoked_at=None, evidence='a'*64):
    conn.execute(text('INSERT INTO vending_point_branch_scopes '
                      '(vending_point_id,branch_id,evidence_sha256,verified_by,approved_by,'
                      'approved_at,revoked_at) VALUES (:point,:branch,:evidence,:verified,'
                      ':approved,:approved_at,:revoked_at)'),
                 dict(point=point, branch=branch, evidence=evidence, verified=verified,
                      approved=approved, approved_at=approved_at, revoked_at=revoked_at))


def visible(engine, customers, branch, number, at=CLOCK + timedelta(minutes=1)):
    statement = scoped_customer_ids(customers, branch_id=branch,
                                    customer_number=number, at=at)
    with engine.connect() as conn:
        return conn.execute(statement).scalars().all()


def operator(**changes):
    data = dict(id='op1', branch_id=11, user_verified=True,
                active_inactive_status=None, has_reset_password=False,
                permissions=SimpleNamespace(accounts_module=True,
                                            system_privileges=True,
                                            all_branches_data=False))
    data.update(changes)
    return SimpleNamespace(**data)


def test_no_scope_rows_after_upgrade_denies_all_customers(ownership_db):
    engine, customers = ownership_db
    assert visible(engine, customers, 11, 'A-11') == []
    assert visible(engine, customers, 22, 'B-22') == []
    assert 'vending_point_branch_scopes' in inspect(engine).get_table_names()


def test_two_person_approved_mapping_enables_exact_branch_customer_only(ownership_db):
    engine, customers = ownership_db
    with engine.begin() as conn:
        assign(conn)
        assign(conn, point='vp22', branch=22)
    assert visible(engine, customers, 11, 'A-11') == ['c11']
    assert visible(engine, customers, 22, 'B-22') == ['c22']
    assert visible(engine, customers, 11, 'B-22') == []
    assert visible(engine, customers, 22, 'A-11') == []
    assert visible(engine, customers, 11, 'NOMAP-01') == []
    assert scope_integrity_errors(engine.connect()) == []


def test_future_approval_and_revoked_assignment_return_no_rows(ownership_db):
    engine, customers = ownership_db
    with engine.begin() as conn:
        assign(conn, approved_at=CLOCK + timedelta(days=2))
    assert visible(engine, customers, 11, 'A-11') == []
    assert visible(engine, customers, 11, 'A-11', at=CLOCK + timedelta(days=3)) == ['c11']
    with engine.begin() as conn:
        conn.execute(text("UPDATE vending_point_branch_scopes "
                          "SET revoked_at=:now WHERE vending_point_id='vp11'"),
                     {'now': CLOCK + timedelta(days=4)})
    assert visible(engine, customers, 11, 'A-11', at=CLOCK + timedelta(days=5)) == []


@pytest.mark.parametrize('changes', [
    dict(point='missing'), dict(branch=99), dict(verified='missing'),
    dict(approved='checker'), dict(evidence='abc'),
    dict(revoked_at=CLOCK-timedelta(seconds=1)),
])
def test_invalid_assignment_cannot_be_inserted(ownership_db, changes):
    engine, _ = ownership_db
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            assign(conn, **changes)


def test_duplicate_vending_point_cannot_be_cross_mapped(ownership_db):
    engine, customers = ownership_db
    with engine.begin() as conn:
        assign(conn)
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            assign(conn, branch=22)
    assert visible(engine, customers, 22, 'A-11') == []


@pytest.mark.parametrize('bad_branch', [0, -1, '11', None, True, 11.0])
def test_untrusted_branch_identifier_rejected(ownership_db, bad_branch):
    _, customers = ownership_db
    with pytest.raises(ScopeDenied):
        scoped_customer_ids(customers, branch_id=bad_branch, customer_number='A-11')


@pytest.mark.parametrize('bad_number', ['', None, 5, ' A-11', 'A-11\n', 'z'*61])
def test_malformed_customer_number_rejected(ownership_db, bad_number):
    _, customers = ownership_db
    with pytest.raises(ScopeDenied):
        scoped_customer_ids(customers, branch_id=11, customer_number=bad_number)


def test_customer_number_is_bound_and_not_dynamic_sql(ownership_db):
    engine, customers = ownership_db
    with engine.begin() as conn:
        assign(conn)
    assert visible(engine, customers, 11, "A-11' OR '1'='1") == []
    compiled = scoped_customer_ids(customers, branch_id=11, customer_number='A-11')
    assert 'A-11' not in str(compiled)


def test_unauthorized_scoped_operator_never_authorizes_global_finance(ownership_db):
    user = operator()
    assert authorize_branch_customer_read(user, 'op1', 'mobile_customer_bp.get_customer') == 11
    for endpoint in ('mobile_customer_bp.get_customers', 'mobile_payment_bp.get_payment',
                     'mobile_payment_bp.get_payments', 'mobile_meter_reading_bp.get_bill_by_reading'):
        with pytest.raises(MobileReadDenied):
            authorize_branch_customer_read(user, 'op1', endpoint)
    with pytest.raises(MobileReadDenied):
        authorize_read_user(user, 'op1', 'mobile_customer_bp.get_customer')


@pytest.mark.parametrize('changes', [
    dict(user_verified=False), dict(user_verified=1),
    dict(has_reset_password=True), dict(active_inactive_status='suspended'),
    dict(branch_id=0), dict(branch_id='11'), dict(branch_id=None),
    dict(id='other'), dict(permissions=None),
])
def test_scoped_operator_must_be_current_and_verified(changes):
    with pytest.raises(MobileReadDenied):
        authorize_branch_customer_read(operator(**changes), 'op1',
                                       'mobile_customer_bp.get_customer')


def test_permissions_have_to_be_actual_boolean_true():
    for field in ('accounts_module', 'system_privileges'):
        for false_grant in (False, 1, None, 'true'):
            user = operator()
            setattr(user.permissions, field, false_grant)
            with pytest.raises(MobileReadDenied):
                authorize_branch_customer_read(user, 'op1', 'mobile_customer_bp.get_customer')


def test_ownership_audit_detects_corrupt_approval_evidence(ownership_db):
    engine, _ = ownership_db
    with engine.begin() as conn:
        assign(conn)
    # Constraints should normally prevent bad evidence. Verify read-only
    # audit detects damaged manually-imported records if constraints are gone.
    with engine.begin() as conn:
        conn.exec_driver_sql('PRAGMA ignore_check_constraints = ON')
        conn.execute(text("UPDATE vending_point_branch_scopes SET approved_by='checker' "
                          "WHERE vending_point_id='vp11'"))
        assert 'self-reviewed' in ' '.join(scope_integrity_errors(conn))


def test_populated_scope_register_cannot_be_downgraded(ownership_db):
    engine, _ = ownership_db
    with engine.begin() as conn:
        assign(conn)
    with pytest.raises(RuntimeError, match='Cannot discard'):
        with engine.begin() as conn:
            with Operations.context(MigrationContext.configure(conn)):
                migration.downgrade()
    assert 'vending_point_branch_scopes' in inspect(engine).get_table_names()


def test_empty_scope_register_can_be_downgraded(ownership_db):
    engine, _ = ownership_db
    with engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            migration.downgrade()
    assert 'vending_point_branch_scopes' not in inspect(engine).get_table_names()
