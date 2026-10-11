"""Live SQLAlchemy transactions and the exact Stage 5 Alembic migration."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from uuid import uuid4
import os

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import OperationalError

from modules.utils.staging_replay import redeem_proof, ReplayRejected

ROOT = Path(__file__).resolve().parents[2]
MIGRATION = ROOT / 'migrations/versions/f42a0916d77c_staging_request_proof_replay.py'


def load_migration():
    spec = spec_from_file_location('_stage5_replay_migration', MIGRATION)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def database(tmp_path):
    engine = create_engine('sqlite+pysqlite:///' + str(tmp_path / 'replay.sqlite'))
    with engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            load_migration().upgrade()
    yield engine
    engine.dispose()


def test_migration_creates_a_unique_primary_key_and_auditable_index(database):
    inspection = inspect(database)
    assert 'staging_operator_proof_uses' in inspection.get_table_names()
    assert inspection.get_pk_constraint('staging_operator_proof_uses')['constrained_columns'] == ['fingerprint']
    assert 'ix_staging_proof_operator_used' in {
        i['name'] for i in inspection.get_indexes('staging_operator_proof_uses')}
    with database.connect() as conn:
        assert conn.execute(text('SELECT count(*) FROM staging_operator_proof_uses')).scalar_one() == 0


def test_atomic_consume_commits_once_and_rejects_duplicate_after_new_session(database):
    fingerprint = 'a' * 64
    with Session(database) as first:
        redeem_proof(first, fingerprint=fingerprint, operator_id='u-1', action='allocate_payment')
        assert not first.in_transaction()
    with Session(database) as second:
        with pytest.raises(ReplayRejected):
            redeem_proof(second, fingerprint=fingerprint, operator_id='u-1', action='allocate_payment')
        assert not second.in_transaction()
    with database.connect() as conn:
        record = conn.execute(text(
            'SELECT fingerprint, operator_id, action, used_at '
            'FROM staging_operator_proof_uses')).one()
        assert record[:3] == (fingerprint, 'u-1', 'allocate_payment')
        assert record[3]


def test_different_independently_issued_proofs_redeem_independently(database):
    with Session(database) as session:
        redeem_proof(session, fingerprint='b'*64, operator_id='a', action='allocate_payment')
        redeem_proof(session, fingerprint='c'*64, operator_id='b', action='apply_settlement')
    with database.connect() as conn:
        assert conn.execute(text('SELECT count(*) FROM staging_operator_proof_uses')).scalar_one() == 2


@pytest.mark.parametrize('data', [
    {'fingerprint': 'wrong'}, {'fingerprint': None},
    {'operator_id': 'user not allowed'}, {'operator_id': ''},
    {'action': 'reverse'}, {'action': 'pay-allocations'},
    {'fingerprint': 'A' * 64},
])
def test_invalid_proof_attributes_are_never_written(database, data):
    params = dict(fingerprint='d'*64, operator_id='u-1', action='allocate_payment')
    params.update(data)
    with Session(database) as session:
        with pytest.raises(ValueError):
            redeem_proof(session, **params)
    with database.connect() as conn:
        assert conn.execute(text('SELECT count(*) FROM staging_operator_proof_uses')).scalar_one() == 0


def test_nonexistent_replay_table_denies_authorization_instead_of_proceeding():
    engine = create_engine('sqlite+pysqlite:///:memory:')
    try:
        with Session(engine) as session:
            with pytest.raises(OperationalError):
                redeem_proof(session, fingerprint='f'*64,
                             operator_id='u-1', action='apply_settlement')
            assert not session.in_transaction()
    finally:
        engine.dispose()


def test_redemption_never_changes_existing_payment_or_bill_records(database):
    with database.begin() as connection:
        connection.execute(text('CREATE TABLE payments (id varchar(40) PRIMARY KEY, amount numeric)'))
        connection.execute(text("INSERT INTO payments (id, amount) VALUES ('P1', 35)"))
    with Session(database) as session:
        redeem_proof(session, fingerprint='e'*64, operator_id='u', action='apply_settlement')
    with database.connect() as connection:
        assert connection.execute(text('SELECT id, amount FROM payments')).one() == ('P1', 35)


def test_migration_refuses_to_discard_provenance_after_use(database):
    with Session(database) as session:
        redeem_proof(session, fingerprint='e'*64, operator_id='u', action='apply_settlement')
    with database.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            with pytest.raises(RuntimeError, match='refusing audit deletion'):
                load_migration().downgrade()
    assert 'staging_operator_proof_uses' in inspect(database).get_table_names()


def test_empty_authorization_register_can_be_downgraded(database):
    with database.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            load_migration().downgrade()
    assert 'staging_operator_proof_uses' not in inspect(database).get_table_names()


def test_database_rejects_bypassed_application_action_check(database):
    with database.begin() as connection:
        with pytest.raises(Exception):
            connection.execute(text("INSERT INTO staging_operator_proof_uses "
                "(fingerprint,operator_id,action,used_at) VALUES "
                "(:hash,'u','delete_payment',CURRENT_TIMESTAMP)"), {'hash':'f'*64})
    with database.connect() as connection:
        assert connection.execute(text('SELECT count(*) FROM staging_operator_proof_uses')).scalar_one() == 0


@pytest.mark.skipif(not os.getenv('WATERBILL_TEST_DATABASE_URL'),
                    reason='Requires isolated PostgreSQL CI database for parallel proof use')
def test_postgres_concurrent_redemption_allows_exactly_one_success():
    from scripts.postgres_test_safety import require_disposable_postgres
    uri = require_disposable_postgres(os.environ['WATERBILL_TEST_DATABASE_URL'])
    admin = create_engine(uri)
    schema = 'waterbill_st5_' + uuid4().hex[:14]
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA {schema}'))
    engine = create_engine(uri, connect_args={'options': f'-csearch_path={schema}'},
                           pool_size=2, max_overflow=0)
    try:
        with engine.begin() as conn:
            with Operations.context(MigrationContext.configure(conn)):
                load_migration().upgrade()
        def attempt(_):
            with Session(engine) as session:
                try:
                    redeem_proof(session, fingerprint='9'*64, operator_id='u',
                                 action='apply_settlement')
                    return 'success'
                except ReplayRejected:
                    return 'duplicate'
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, (1, 2)))
        assert sorted(results) == ['duplicate', 'success']
        with engine.connect() as conn:
            assert conn.execute(text('SELECT count(*) FROM staging_operator_proof_uses')).scalar_one() == 1
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS {schema} CASCADE'))
        admin.dispose()
