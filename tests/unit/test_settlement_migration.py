"""Exercise actual Alembic revision against a throwaway SQLAlchemy database.

SQLite confirms table/constraint creation and downgrade guards. The separate
PostgreSQL CI job runs the same upgrade on a real Postgres server.
"""
from contextlib import contextmanager
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import os
from uuid import uuid4

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import (
    Column, MetaData, String, Table, create_engine, inspect, text,
)

ROOT = Path(__file__).resolve().parents[2]
MIGRATION = ROOT / "migrations/versions/d591e367a442_append_only_settlement_ledger.py"


def load_migration():
    spec = spec_from_file_location("_stage2_revision_direct", MIGRATION)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@contextmanager
def migrated_db(sqlite_file=None):
    url = os.getenv("WATERBILL_TEST_DATABASE_URL")
    schema = None
    admin_engine = None
    if url:
        from scripts.postgres_test_safety import require_disposable_postgres
        require_disposable_postgres(url)
        admin_engine = create_engine(url)
        if admin_engine.dialect.name != "postgresql":
            raise AssertionError("WATERBILL_TEST_DATABASE_URL must point to PostgreSQL")
        schema = "waterbill_migration_" + uuid4().hex[:16]
        with admin_engine.begin() as conn:
            conn.execute(text(f"CREATE SCHEMA {schema}"))
        engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    else:
        if sqlite_file is None:
            raise AssertionError("sqlite_file required without PostgreSQL")
        engine = create_engine("sqlite+pysqlite:///" + str(sqlite_file))
    try:
        with engine.begin() as conn:
            parents = MetaData()
            Table("payments", parents, Column("id", String(60), primary_key=True))
            Table("bills", parents, Column("id", String(60), primary_key=True))
            parents.create_all(conn)
            context = MigrationContext.configure(conn)
            with Operations.context(context):
                load_migration().upgrade()
        yield engine
    finally:
        engine.dispose()
        if schema:
            with admin_engine.begin() as conn:
                conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
            admin_engine.dispose()


def test_revision_does_not_touch_existing_payment_and_bill_tables(tmp_path):
    with migrated_db(tmp_path / "stage2.sqlite") as engine:
        tables = set(inspect(engine).get_table_names())
        assert {"payments", "bills", "settlement_entries", "payment_reversals"} <= tables
        inspector = inspect(engine)
        entries = {c["name"] for c in inspector.get_columns("settlement_entries")}
        assert {"payment_id", "bill_id", "entry_type", "amount", "operation_key",
                "reverses_entry_id", "actor_id", "recorded_at"} <= entries
        parents = {fk["referred_table"] for fk in inspector.get_foreign_keys("settlement_entries")}
        assert {"payments", "bills", "settlement_entries"} <= parents
        unique = {frozenset(constraint["column_names"])
                  for constraint in inspector.get_unique_constraints("settlement_entries")}
        assert frozenset({"operation_key"}) in unique
        assert frozenset({"reverses_entry_id"}) in unique
        checks = {constraint["name"] for constraint in inspector.get_check_constraints("settlement_entries")}
        assert {"ck_settlement_amount_positive", "ck_settlement_entry_shape"} <= checks
        reversal_unique = {frozenset(c["column_names"])
                           for c in inspector.get_unique_constraints("payment_reversals")}
        assert frozenset({"payment_id"}) in reversal_unique
        assert frozenset({"operation_key"}) in reversal_unique


def test_revision_refuses_destructive_downgrade_with_audit_records(tmp_path):
    with migrated_db(tmp_path / "downgrade.sqlite") as engine:
        with engine.begin() as connection:
            connection.execute(text("INSERT INTO payments (id) VALUES ('P-1')"))
            connection.execute(text("INSERT INTO bills (id) VALUES ('B-1')"))
            connection.execute(text("INSERT INTO settlement_entries "
                "(id, payment_id, bill_id, entry_type, amount, operation_key, actor_id) "
                "VALUES ('S-1', 'P-1', 'B-1', 'apply', 5.00, 'unique-operation-key', 'ci-test')"))
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                with pytest.raises(RuntimeError, match="refusing destructive downgrade"):
                    load_migration().downgrade()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT COUNT(*) FROM settlement_entries")).scalar_one() == 1


def test_revision_can_be_reversed_if_no_financial_events_exist(tmp_path):
    with migrated_db(tmp_path / "empty.sqlite") as engine:
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                load_migration().downgrade()
        tables = set(inspect(engine).get_table_names())
        assert "settlement_entries" not in tables
        assert "payment_reversals" not in tables
        assert {"payments", "bills"} <= tables


@pytest.mark.skipif(not os.getenv("WATERBILL_TEST_DATABASE_URL"),
                    reason="requires disposable PostgreSQL CI instance")
def test_postgres_runs_real_migration_and_enforces_constraints(tmp_path):
    with migrated_db() as engine:
        assert engine.dialect.name == "postgresql"
        with engine.begin() as connection:
            connection.execute(text("INSERT INTO payments (id) VALUES ('P-1')"))
            connection.execute(text("INSERT INTO bills (id) VALUES ('B-1')"))
            connection.execute(text(
                "INSERT INTO settlement_entries (id, payment_id, bill_id, "
                "entry_type, amount, operation_key, actor_id) "
                "VALUES ('E-1', 'P-1', 'B-1', 'apply', 1.00, 'postgres-migration-key', 'ci')"
            ))
            with connection.begin_nested() as savepoint:
                with pytest.raises(Exception, match="(?i)duplicate"):
                    connection.execute(text(
                        "INSERT INTO settlement_entries (id, payment_id, bill_id, "
                        "entry_type, amount, operation_key, actor_id) "
                        "VALUES ('E-2', 'P-1', 'B-1', 'apply', 1.00, 'postgres-migration-key', 'ci')"
                    ))
                savepoint.rollback()
            with connection.begin_nested() as savepoint:
                with pytest.raises(Exception, match="(?i)check"):
                    connection.execute(text(
                        "INSERT INTO settlement_entries (id, payment_id, bill_id, "
                        "entry_type, amount, operation_key, actor_id) "
                        "VALUES ('E-3', 'P-1', 'B-1', 'reverse', 1.00, 'pg-bad-reverse', 'ci')"
                    ))
                savepoint.rollback()
            assert connection.execute(text("SELECT COUNT(*) FROM settlement_entries")).scalar_one() == 1
