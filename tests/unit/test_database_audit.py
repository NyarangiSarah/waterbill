"""Real SQLAlchemy metadata and SELECT-only audits on disposable SQLite DBs.

The PostgreSQL job must independently verify row locks, migration semantics,
server-enforced READ ONLY transactions and live type constraints.
"""
from datetime import datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from decimal import Decimal

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import (
    Column, DateTime, ForeignKey, MetaData, Numeric, String, Table,
    UniqueConstraint, create_engine, event, text,
)

ROOT = Path(__file__).resolve().parents[2]


def module_from(path, name):
    spec = spec_from_file_location(name, ROOT / path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


audit = module_from("scripts/deploy_preflight.py", "_stage3_deploy_audit")
meter = module_from("scripts/audit_meter.py", "_stage3_meter_audit")
migration = module_from("migrations/versions/d591e367a442_append_only_settlement_ledger.py",
                        "_stage3_migration")
recovery_migration = module_from("migrations/versions/7b71c6d8e2f0_account_recovery_one_time_tokens.py",
                                "_stage7_recovery_migration")
proof_migration = module_from("migrations/versions/f42a0916d77c_staging_request_proof_replay.py",
                              "_stage5_migration")
scope_migration = module_from("migrations/versions/b942ae8139c1_reviewed_vending_branch_scopes.py",
                              "_stage9_scope_migration")
stage10_migration = module_from("migrations/versions/e2c4b861c709_authenticated_scope_review.py",
                                "_stage10_auth_migration")
stage12_migration = module_from("migrations/versions/a12f0b6c9e21_quarantined_status_callbacks.py",
                                "_stage12_status_migration")


@pytest.fixture
def finance_db(tmp_path):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'audit.sqlite'}")

    @event.listens_for(engine, "connect")
    def foreign_keys(dbapi_conn, record):
        dbapi_conn.execute("PRAGMA foreign_keys = ON")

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
          Column("total_amount", Numeric(10, 2)),
          Column("amount_paid", Numeric(10, 2)),
          Column("outstanding_due", Numeric(10, 2)))
    Table("payment_allocations", md,
          Column("id", String(60), primary_key=True),
          Column("bill_id", String(60), ForeignKey("bills.id")))
    Table("alembic_version", md, Column("version_num", String(32), primary_key=True))
    md.create_all(engine)
    with engine.begin() as connection:
        with Operations.context(MigrationContext.configure(connection)):
            migration.upgrade()
            proof_migration.upgrade()
            recovery_migration.upgrade()
            scope_migration.upgrade()
            stage10_migration.upgrade()
            stage12_migration.upgrade()
        connection.execute(text("INSERT INTO alembic_version(version_num) VALUES (:rev)"),
                           {"rev": audit.HEAD_REVISION})
        connection.execute(text("INSERT INTO meter_accounts(id) VALUES ('M1'), ('M2')"))
        connection.execute(text("INSERT INTO bills(id,meter_account_id,bill_date,"
                                "water_charges,amount_brought_forward,total_amount,"
                                "amount_paid,outstanding_due) "
                                "VALUES ('B1','M1','2026-01-01 00:00:00',80,0,80,0,80),"
                                "('B2','M2','2026-01-01 00:00:00',30,0,30,0,30)"))
    try:
        yield engine
    finally:
        engine.dispose()


def test_real_sqlite_schema_migration_inspects_all_integrity_constraints(finance_db):
    with finance_db.connect() as conn:
        assert audit.audit_connection(conn) == []


def test_missing_payment_uniqueness_fails_schema_audit(finance_db):
    # SQLite allows a realistic constraint regression rehearsal by replacing
    # an otherwise empty table; there are no payments in this fixture.
    with finance_db.begin() as conn:
        conn.execute(text("PRAGMA foreign_keys=OFF"))
        conn.execute(text("DROP TABLE payments"))
        conn.execute(text("CREATE TABLE payments (id VARCHAR(60) PRIMARY KEY,"
                          "meter_account_id VARCHAR(60), customer_id VARCHAR(60),"
                          "bill_id VARCHAR(60), mpesa_transaction_id VARCHAR(50),"
                          "status VARCHAR(20), amount NUMERIC(10,2))"))
    with finance_db.connect() as conn:
        assert any("missing unique constraint on mpesa_transaction_id" in e
                   for e in audit.audit_connection(conn))


def test_alembic_wrong_head_cannot_be_reported_ready(finance_db):
    with finance_db.begin() as conn:
        conn.execute(text("UPDATE alembic_version SET version_num='c842e29bd1f0'"))
    with finance_db.connect() as conn:
        assert any("approved Stage 12 Alembic head" in e for e in audit.audit_connection(conn))


def test_payment_to_foreign_meter_is_reported(finance_db):
    with finance_db.begin() as conn:
        conn.execute(text("INSERT INTO payments(id,meter_account_id,customer_id,"
                          "mpesa_transaction_id,status,amount) "
                          "VALUES ('P1','M1','C1','txn1','completed',80)"))
        conn.execute(text("INSERT INTO settlement_entries(id,payment_id,bill_id,entry_type,"
                          "amount,operation_key,actor_id) "
                          "VALUES ('E1','P1','B2','apply',10,'operation-foreign-0001','tester')"))
    with finance_db.connect() as conn:
        assert "Settlement is assigned to a different meter from its payment" in audit.audit_connection(conn)


def test_reversal_parent_cross_bill_mismatch_detected_even_if_fk_is_valid(finance_db):
    with finance_db.begin() as conn:
        conn.execute(text("INSERT INTO payments(id,meter_account_id,customer_id,"
                          "mpesa_transaction_id,status,amount) "
                          "VALUES ('P1','M1','C1','txn1','reversed',80)"))
        conn.execute(text("INSERT INTO settlement_entries(id,payment_id,bill_id,entry_type,"
                          "amount,operation_key,actor_id) "
                          "VALUES ('E1','P1','B1','apply',10,'operation-original-0001','tester')"))
        conn.execute(text("INSERT INTO settlement_entries(id,payment_id,bill_id,entry_type,"
                          "amount,operation_key,actor_id,reverses_entry_id) "
                          "VALUES ('E2','P1','B2','reverse',10,'operation-reversed-0001','tester','E1')"))
    with finance_db.connect() as conn:
        assert "Reversal references a mismatched original settlement" in audit.audit_connection(conn)


def test_reversed_status_requires_reversal_event(finance_db):
    with finance_db.begin() as conn:
        conn.execute(text("INSERT INTO payments(id,meter_account_id,customer_id,"
                          "mpesa_transaction_id,status,amount) "
                          "VALUES ('P1','M1','C1','txn1','reversed',80)"))
    with finance_db.connect() as conn:
        assert "A reversed payment has no reversal event" in audit.audit_connection(conn)


def test_reversal_event_requires_reversed_status(finance_db):
    with finance_db.begin() as conn:
        conn.execute(text("INSERT INTO payments(id,meter_account_id,customer_id,"
                          "mpesa_transaction_id,status,amount) "
                          "VALUES ('P1','M1','C1','txn1','completed',80)"))
        conn.execute(text("INSERT INTO payment_reversals(id,payment_id,"
                          "operation_key,reason,actor_id) "
                          "VALUES ('R1','P1','reversed-provider-001','Refund confirmed','tester')"))
    with finance_db.connect() as conn:
        assert "Reversal event has a payment without reversed status" in audit.audit_connection(conn)


def test_matching_reversal_has_no_false_positive(finance_db):
    with finance_db.begin() as conn:
        conn.execute(text("INSERT INTO payments(id,meter_account_id,customer_id,"
                          "mpesa_transaction_id,status,amount) "
                          "VALUES ('P1','M1','C1','txn1','reversed',80)"))
        conn.execute(text("INSERT INTO settlement_entries(id,payment_id,bill_id,entry_type,"
                          "amount,operation_key,actor_id) "
                          "VALUES ('E1','P1','B1','apply',10,'operation-original-0001','tester')"))
        conn.execute(text("INSERT INTO settlement_entries(id,payment_id,bill_id,entry_type,"
                          "amount,operation_key,actor_id,reverses_entry_id) "
                          "VALUES ('E2','P1','B1','reverse',10,'operation-reversed-0001','tester','E1')"))
        conn.execute(text("INSERT INTO payment_reversals(id,payment_id,"
                          "operation_key,reason,actor_id) "
                          "VALUES ('R1','P1','reversed-provider-001','Refund confirmed','tester')"))
    with finance_db.connect() as conn:
        assert audit.audit_connection(conn) == []


def test_per_meter_report_checks_live_sqlite_records_without_mutation(finance_db):
    with finance_db.connect() as conn:
        clean = meter.audit_meter(conn, "M1")
        assert clean["ok"]
        assert clean["totals"]["account_outstanding"] == "80.00"
        assert "M1" not in str(clean)
        assert "C1" not in str(clean)
        assert "txn" not in str(clean)
        untouched = conn.execute(text("SELECT COUNT(*) FROM settlement_entries")).scalar_one()
        assert untouched == 0


def test_meter_audit_catches_invoice_drift(finance_db):
    with finance_db.begin() as conn:
        conn.execute(text("UPDATE bills SET outstanding_due=79 WHERE id='B1'"))
    with finance_db.connect() as conn:
        bad = meter.audit_meter(conn, "M1")
    assert not bad["ok"]
    assert "ACCOUNT_BALANCES_INCONSISTENT" in bad["issue_codes"]


def test_meter_audit_catches_legacy_bill_allocations(finance_db):
    with finance_db.begin() as conn:
        conn.execute(text("INSERT INTO payment_allocations(id,bill_id) VALUES ('L1','B1')"))
    with finance_db.connect() as conn:
        bad = meter.audit_meter(conn, "M1")
    assert "LEGACY_ALLOCATION_EVIDENCE" in bad["issue_codes"]


def test_meter_audit_no_bills_does_not_fabricate_an_opening_balance(finance_db):
    with finance_db.connect() as conn:
        result = meter.audit_meter(conn, "UNKNOWN")
    assert "NO_BILLS" in result["issue_codes"]
    assert result["totals"]["account_outstanding"] is None


def test_missing_revision_table_does_not_pass_audit():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.connect() as conn:
        failures = audit.audit_connection(conn)
    assert failures and "alembic_version" in failures[0]
    engine.dispose()


def test_readonly_meter_cli_rejects_non_postgresql_url(capsys):
    result = meter.main(["--meter-id", "M1"], {"DB_URL": "sqlite:///:memory:"})
    assert result == 2
    assert "read-only PostgreSQL" in capsys.readouterr().err


def test_preflight_requires_distinct_secrets():
    env = {"DB_URL": "postgresql+psycopg2://db.invalid/audit",
           "SECRET_KEY": "a" * 45, "MOBILE_API_TOKEN": "a" * 45}
    assert any("different secrets" in e for e in audit.validate_environment(env, "staging"))


def test_stage9_missing_branch_scope_query_index_blocks_deployment(finance_db):
    with finance_db.begin() as conn:
        conn.execute(text('DROP INDEX ix_scope_branch_active'))
    with finance_db.connect() as conn:
        assert any('missing branch query index' in e for e in audit.audit_connection(conn))


def test_stage9_scope_primary_key_and_review_controls_verified(finance_db):
    inspector = __import__('sqlalchemy').inspect(finance_db)
    assert set(inspector.get_pk_constraint('vending_point_branch_scopes')['constrained_columns']) == {'vending_point_id'}
    assert {'ck_scope_independent_approval', 'ck_scope_positive_branch',
            'ck_scope_evidence_digest', 'ck_scope_revocation_order'} <= {
                c['name'] for c in inspector.get_check_constraints('vending_point_branch_scopes')}
