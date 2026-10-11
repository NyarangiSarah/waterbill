"""PostgreSQL-only database rehearsal; skipped locally without CI PostgreSQL.

The entire test runs in a unique temporary schema and drops it afterward.
Do not set WATERBILL_TEST_DATABASE_URL to a customer or production database.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import os
from uuid import uuid4

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import (
    Column, DateTime, ForeignKey, MetaData, Numeric, String, Table,
    UniqueConstraint, create_engine, text,
)

ROOT = Path(__file__).resolve().parents[2]


def load(name, location):
    spec = spec_from_file_location(name, ROOT / location)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.skipif(not os.getenv("WATERBILL_TEST_DATABASE_URL"),
                    reason="disposable PostgreSQL CI instance required")
def test_pg_stage3_schema_audit_and_server_enforced_readonly():
    from sqlalchemy.exc import DBAPIError

    deploy = load("_stage3_pg_deploy", "scripts/deploy_preflight.py")
    meter_audit = load("_stage3_pg_meter", "scripts/audit_meter.py")
    migration = load("_stage3_pg_ledger_migration",
                     "migrations/versions/d591e367a442_append_only_settlement_ledger.py")
    proof_migration = load("_stage5_pg_proof_migration",
                           "migrations/versions/f42a0916d77c_staging_request_proof_replay.py")
    recovery_migration = load("_stage7_pg_recovery_migration",
                              "migrations/versions/7b71c6d8e2f0_account_recovery_one_time_tokens.py")
    scope_migration = load("_stage9_pg_scope_migration",
                           "migrations/versions/b942ae8139c1_reviewed_vending_branch_scopes.py")
    stage10_migration = load("_stage10_pg_review_issuer",
                             "migrations/versions/e2c4b861c709_authenticated_scope_review.py")
    stage12_migration = load("_stage12_pg_status_quarantine",
                             "migrations/versions/a12f0b6c9e21_quarantined_status_callbacks.py")
    url = os.environ["WATERBILL_TEST_DATABASE_URL"]
    from scripts.postgres_test_safety import require_disposable_postgres
    require_disposable_postgres(url)
    admin = create_engine(url)
    assert admin.dialect.name == "postgresql", "Never run this test outside temporary PostgreSQL"
    schema = "waterbill_s3_" + uuid4().hex[:14]
    with admin.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    try:
        md = MetaData()
        Table("users", md, Column("id", String(60), primary_key=True))
        Table("branches", md, Column("id", __import__('sqlalchemy').Integer, primary_key=True))
        Table("vending_points", md, Column("id", String(60), primary_key=True))
        Table("clients", md, Column("id", String(60), primary_key=True))
        Table("meter_accounts", md, Column("id", String(60), primary_key=True))
        Table("payments", md,
              Column("id", String(60), primary_key=True),
              Column("meter_account_id", String(60), ForeignKey("meter_accounts.id")),
              Column("customer_id", String(60)), Column("bill_id", String(60)),
              Column("mpesa_transaction_id", String(50)),
              Column("status", String(20)), Column("amount", Numeric(10, 2)),
              UniqueConstraint("mpesa_transaction_id", name="uq_mpesa_transaction_id"))
        Table("bills", md,
              Column("id", String(60), primary_key=True),
              Column("meter_account_id", String(60), ForeignKey("meter_accounts.id")),
              Column("bill_date", DateTime), Column("water_charges", Numeric(10, 2)),
              Column("amount_brought_forward", Numeric(10, 2)),
              Column("total_amount", Numeric(10, 2)), Column("amount_paid", Numeric(10, 2)),
              Column("outstanding_due", Numeric(10, 2)))
        Table("payment_allocations", md,
              Column("id", String(60), primary_key=True),
              Column("bill_id", String(60), ForeignKey("bills.id")))
        Table("alembic_version", md, Column("version_num", String(32), primary_key=True))
        md.create_all(engine)
        with engine.begin() as conn:
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
                proof_migration.upgrade()
                recovery_migration.upgrade()
                scope_migration.upgrade()
                stage10_migration.upgrade()
                stage12_migration.upgrade()
            conn.execute(text("INSERT INTO alembic_version(version_num) VALUES (:rev)"),
                         {"rev": deploy.HEAD_REVISION})
            conn.execute(text("INSERT INTO meter_accounts(id) VALUES ('M-1')"))
            conn.execute(text(
                "INSERT INTO bills(id,meter_account_id,bill_date,water_charges,"
                "amount_brought_forward,total_amount,amount_paid,outstanding_due) "
                "VALUES ('B-1','M-1','2026-01-01',100,0,100,0,100)"
            ))
        with engine.connect() as conn:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            assert deploy.audit_connection(conn) == []
            report = meter_audit.audit_meter(conn, "M-1")
            assert report["ok"] and report["totals"]["account_outstanding"] == "100.00"
            with pytest.raises(DBAPIError, match="(?i)read.only"):
                conn.execute(text("INSERT INTO meter_accounts(id) VALUES ('M-FORBIDDEN')"))
            conn.rollback()
        with engine.connect() as conn:
            assert conn.execute(text("SELECT COUNT(*) FROM meter_accounts")).scalar_one() == 1
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        admin.dispose()
