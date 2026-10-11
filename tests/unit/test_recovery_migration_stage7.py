"""Execute actual Stage 7 Alembic upgrade/downgrade in disposable SQLite.

Does not claim to validate legacy production schema or PostgreSQL behavior.
"""
from importlib.util import spec_from_file_location, module_from_spec
from pathlib import Path

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, inspect, text
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from modules.auth import recovery_core as rc

ROOT = Path(__file__).resolve().parents[2]
spec = spec_from_file_location('stage7_migration', ROOT / 'migrations/versions/7b71c6d8e2f0_account_recovery_one_time_tokens.py')
migration = module_from_spec(spec)
spec.loader.exec_module(migration)


@pytest.fixture
def migrated(tmp_path):
    engine = create_engine(f'sqlite+pysqlite:///{tmp_path / "stage7.sqlite"}')
    md = MetaData()
    Table('users', md, Column('id', String(60), primary_key=True),
          Column('name', String(128)))
    Table('clients', md, Column('id', String(60), primary_key=True),
          Column('name', String(128)))
    md.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users(id,name) VALUES ('user-1','A')"))
        conn.execute(text("INSERT INTO clients(id,name) VALUES ('client-1','B')"))
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
    try:
        yield engine
    finally:
        engine.dispose()


def test_real_migration_preserves_existing_account_rows_and_adds_epochs(migrated):
    inspector = inspect(migrated)
    assert {'account_recovery_tokens', 'account_recovery_limits'} <= set(inspector.get_table_names())
    for table in ('users', 'clients'):
        assert 'auth_epoch' in {column['name'] for column in inspector.get_columns(table)}
        with migrated.connect() as conn:
            assert conn.execute(text(f'SELECT auth_epoch FROM {table}')).scalar_one() == 0
    assert {c['name'] for c in inspector.get_columns('account_recovery_tokens')} == set(rc.tokens.c.keys())
    assert {c['name'] for c in inspector.get_columns('account_recovery_limits')} == set(rc.limits.c.keys())
    assert {c['name'] for c in inspector.get_indexes('account_recovery_tokens')} >= {'ix_recovery_subject'}
    assert {x['name'] for x in inspector.get_check_constraints('account_recovery_tokens')} >= {
        'ck_recovery_kind', 'ck_recovery_purpose', 'ck_recovery_expiry',
    }


def test_migration_rejects_downgrade_after_a_real_recovery_event(migrated):
    with migrated.begin() as conn:
        rc.issue_token(conn, secret='S' * 45, kind='user', subject_id='user-1',
                       purpose='reset', current_password_hash='old_password_hash')
    with migrated.begin() as conn:
        with pytest.raises(RuntimeError, match='history exists'):
            with Operations.context(MigrationContext.configure(conn)):
                migration.downgrade()
    assert 'account_recovery_tokens' in inspect(migrated).get_table_names()


def test_epoch_change_alone_protects_against_destructive_rollback(migrated):
    with migrated.begin() as conn:
        conn.execute(text("UPDATE users SET auth_epoch=1 WHERE id='user-1'"))
    with migrated.begin() as conn:
        with pytest.raises(RuntimeError, match='invalidated sessions'):
            with Operations.context(MigrationContext.configure(conn)):
                migration.downgrade()


def test_empty_migration_can_be_undone_safely(migrated):
    with migrated.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            migration.downgrade()
    assert 'account_recovery_tokens' not in inspect(migrated).get_table_names()
    assert 'auth_epoch' not in {c['name'] for c in inspect(migrated).get_columns('users')}
