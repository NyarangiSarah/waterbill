#!/usr/bin/env python3
"""Read-only WaterBill deployment preflight.

Do not run migrations, seed customers, publish secrets or write to a database.
This is a *gate*, not a replacement for full payment-provider verification,
backup/restore rehearsal, authorization review or production smoke tests.

Usage:
    python scripts/deploy_preflight.py --mode staging
    python scripts/deploy_preflight.py --mode staging --connect
    python scripts/deploy_preflight.py --mode production --connect
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

HEAD_REVISION = "a12f0b6c9e21"
REQUIRED_TABLES = {
    "bills", "payments", "payment_allocations", "settlement_entries",
    "payment_reversals", "meter_accounts", "alembic_version",
    "staging_operator_proof_uses", "account_recovery_tokens", "account_recovery_limits",
    "vending_point_branch_scopes", "vending_points", "branches", "users",
    "scope_review_requests", "scope_review_events", "staging_read_grant_issues",
    "daraja_status_queries", "daraja_status_events",
}
PAYMENT_WRITE_ROUTES = (
    "create_payment", "apply_bill_settlement", "reverse_recorded_payment",
)


def validate_environment(env: dict[str, str], mode: str) -> list[str]:
    failures = []
    if mode not in {"production", "staging"}:
        raise ValueError("mode must be staging or production")
    uri = env.get("DB_URL") or env.get("DATABASE_URL")
    if not uri:
        failures.append("A DB_URL or DATABASE_URL is required")
    else:
        try:
            url = make_url(uri)
            if not url.drivername.startswith("postgresql"):
                failures.append("A PostgreSQL connection is required for deployment")
            if not url.database:
                failures.append("DB_URL must contain a database name")
        except (ValueError, TypeError, ArgumentError):
            failures.append("DB_URL is not a valid SQLAlchemy database URI")
    if (env.get("DB_URL") and env.get("DATABASE_URL")
            and env["DB_URL"] != env["DATABASE_URL"]):
        failures.append("DB_URL and DATABASE_URL disagree; supply only one")
    for name in ("SECRET_KEY", "MOBILE_API_TOKEN"):
        value = env.get(name, "")
        if len(value) < 32 or value.startswith(("REPLACE_", "CHANGE_ME")):
            failures.append(f"{name} must be a non-placeholder secret of at least 32 characters")
    if env.get("SECRET_KEY") and env.get("SECRET_KEY") == env.get("MOBILE_API_TOKEN"):
        failures.append("SECRET_KEY and MOBILE_API_TOKEN must be different secrets")
    if env.get("ALLOW_TEST_PAYMENT_INGESTION", "false").lower() in {"true", "1", "yes", "on"}:
        operator_secret = env.get("OPERATOR_TOKEN_SECRET", "")
        if (len(operator_secret) < 40 or operator_secret.startswith(("REPLACE_", "CHANGE_ME"))
                or len(set(operator_secret)) < 12 or operator_secret in {
                    env.get("SECRET_KEY"), env.get("MOBILE_API_TOKEN")
                }):
            failures.append("Independent staging OPERATOR_TOKEN_SECRET is required for test payment writes")
    recovery_key = env.get('PASSWORD_RECOVERY_KEY')
    recovery_base = env.get('PASSWORD_RECOVERY_BASE_URL')
    if recovery_key or recovery_base:
        try:
            from modules.auth.recovery_core import _secret, validate_base_url
            _secret(recovery_key)
            validate_base_url(recovery_base, production=mode == 'production')
            if recovery_key in {env.get('SECRET_KEY'), env.get('MOBILE_API_TOKEN'),
                                env.get('OPERATOR_TOKEN_SECRET')}:
                failures.append('Recovery signing key must differ from every other secret')
            if not env.get('MAIL_SERVER') or not env.get('MAIL_DEFAULT_SENDER'):
                failures.append('Recovery email requires a configured SMTP server and sender')
        except (ValueError, TypeError):
            failures.append('Recovery settings are unsafe or incomplete')
    if env.get('STAGE12_DARAJA_STATUS_INTAKE_ENABLED', 'false').lower() in {'1', 'true', 'on', 'yes'}:
        if mode != 'staging':
            failures.append('Daraja observation intake is staging-only')
        else:
            from modules.payment.status_quarantine import _ingress_key, QuarantineError
            try:
                _ingress_key(env.get('STAGE12_DARAJA_INGRESS_SECRET', ''), other_secrets=tuple(
                    env.get(k, '') for k in ('SECRET_KEY', 'MOBILE_API_TOKEN',
                                             'OPERATOR_TOKEN_SECRET', 'MOBILE_READ_TOKEN_SECRET',
                                             'PASSWORD_RECOVERY_KEY')
                ))
            except QuarantineError:
                failures.append('Stage 12 ingress requires an independent non-placeholder secret')
    if mode == "production":
        failures.append(
            "Production payment posting remains blocked: identity issuance, resource-scoped "
            "operator permissions and independent Safaricom settlement verification are incomplete"
        )
    return failures


def audit_revision_graph(migrations_directory: Path | None = None) -> list[str]:
    """Validate the shipped Alembic graph without importing Flask or DB drivers."""
    path = migrations_directory or Path(__file__).resolve().parents[1] / "migrations"
    try:
        config = AlembicConfig()
        config.set_main_option("script_location", str(path))
        revisions = ScriptDirectory.from_config(config)
        if revisions.get_heads() != [HEAD_REVISION]:
            return ["Migration repository does not have the approved single head"]
        loaded = list(revisions.walk_revisions())
        bases = [r for r in loaded if r.down_revision is None]
        if len(bases) != 1 or len({r.revision for r in loaded}) != len(loaded):
            return ["Migration graph has disconnected or duplicate revisions"]
        if len(loaded) < 3:
            return ["Migration chain is missing one of the original baseline revisions"]
        return []
    except Exception:
        return ["Migration graph could not be parsed; inspect version files"]


def audit_connection(connection) -> list[str]:
    """Read-only schema and financial consistency audit on an open connection.

    Uses only SQLAlchemy inspection and SELECT statements. Suitable for a
    disposable PostgreSQL staging connection; also tested on SQLite fixtures.
    Missing schema elements must never be treated as an empty, valid ledger.
    """
    failures = []
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    missing = REQUIRED_TABLES - tables
    if missing:
        return ["Required database tables missing: " + ", ".join(sorted(missing))]

    expected_columns = {
        "payments": {"id", "amount", "mpesa_transaction_id", "meter_account_id", "customer_id", "status", "bill_id"},
        "bills": {"id", "meter_account_id", "bill_date", "water_charges", "amount_brought_forward", "total_amount", "amount_paid", "outstanding_due"},
        "settlement_entries": {"id", "payment_id", "bill_id", "entry_type", "amount", "operation_key", "reverses_entry_id", "actor_id", "recorded_at"},
        "payment_reversals": {"id", "payment_id", "operation_key", "reason", "actor_id", "recorded_at"},
        "daraja_status_queries": {"id", "receipt_sha256", "merchant_shortcode",
                                  "originator_conversation_id", "conversation_id",
                                  "created_at", "expires_at", "state"},
        "daraja_status_events": {"id", "query_id", "event_kind", "payload_sha256",
                                 "reported_result_code", "receipt_sha256",
                                 "observed_at", "trust_level"},
    }
    expected_columns["payment_allocations"] = {"bill_id"}
    columns_present = {}
    for table, expected in expected_columns.items():
        actual = {c["name"] for c in inspector.get_columns(table)}
        columns_present[table] = actual
        if expected - actual:
            failures.append(f"{table}: missing columns: " + ", ".join(sorted(expected - actual)))

    token_cols = {c['name'] for c in inspector.get_columns('account_recovery_tokens')}
    required_token_cols = {'token_digest', 'subject_kind', 'subject_id', 'purpose',
                           'credential_digest', 'created_at', 'expires_at', 'used_at'}
    if required_token_cols - token_cols:
        failures.append('Recovery token table is missing required columns')
    throttle_cols = {c['name'] for c in inspector.get_columns('account_recovery_limits')}
    if {'bucket_key', 'window_started', 'hits'} - throttle_cols:
        failures.append('Recovery throttle table is missing required columns')
    for table, key in (('account_recovery_tokens', 'token_digest'),
                       ('account_recovery_limits', 'bucket_key')):
        pk = inspector.get_pk_constraint(table)
        if set(pk.get('constrained_columns') or ()) != {key}:
            failures.append(table + ': missing unique primary key')
    recovery_checks = {x.get('name') for x in inspector.get_check_constraints('account_recovery_tokens')}
    for required in ('ck_recovery_kind', 'ck_recovery_purpose', 'ck_recovery_expiry'):
        if required not in recovery_checks:
            failures.append('Recovery token register missing check: ' + required)
    if 'ck_recovery_hits_positive' not in {
            x.get('name') for x in inspector.get_check_constraints('account_recovery_limits')}:
        failures.append('Recovery rate-limit register lacks positive-hit check')
    if 'ix_recovery_subject' not in {
            i.get('name') for i in inspector.get_indexes('account_recovery_tokens')}:
        failures.append('Recovery subject revocation index is missing')
    for table in ('users', 'clients'):
        if table in tables and 'auth_epoch' not in {
                column['name'] for column in inspector.get_columns(table)}:
            failures.append(table + ': session revocation epoch is missing')

    proof_columns = {c["name"] for c in inspector.get_columns("staging_operator_proof_uses")}
    if {"fingerprint", "operator_id", "action", "used_at"} - proof_columns:
        failures.append("Staging operator proof register has missing columns")
    proof_indexes = {idx["name"] for idx in inspector.get_indexes("staging_operator_proof_uses")}
    if "ix_staging_proof_operator_used" not in proof_indexes:
        failures.append("Staging operator proof register is missing its audit index")
    proof_primary = inspector.get_pk_constraint("staging_operator_proof_uses")
    if set(proof_primary.get("constrained_columns") or ()) != {"fingerprint"}:
        failures.append("Staging operator proofs must have a unique fingerprint primary key")
    proof_checks = {item.get("name") for item in inspector.get_check_constraints(
        "staging_operator_proof_uses")}
    for mandatory in ("ck_staging_proof_fingerprint", "ck_staging_proof_action"):
        if mandatory not in proof_checks:
            failures.append("Staging proof register missing check constraint: " + mandatory)

    # Stage 9: independently reviewed, explicitly mapped resource ownership.
    # No automatic backfill is permitted: an empty mapping table is the safe
    # default and must NOT be treated as evidence of branch ownership.
    scope_cols = {c['name'] for c in inspector.get_columns('vending_point_branch_scopes')}
    required_scope = {'vending_point_id', 'branch_id', 'evidence_sha256',
                      'verified_by', 'approved_by', 'approved_at', 'revoked_at'}
    if required_scope - scope_cols:
        failures.append('Branch scopes: missing mandatory ownership columns')
    scope_pk = inspector.get_pk_constraint('vending_point_branch_scopes')
    if set(scope_pk.get('constrained_columns') or ()) != {'vending_point_id'}:
        failures.append('Branch scopes: vending point must have one exclusive scope')
    scope_fks = {(x.get('referred_table'), tuple(x.get('constrained_columns') or ()))
                 for x in inspector.get_foreign_keys('vending_point_branch_scopes')}
    for target, key in (('vending_points', 'vending_point_id'),
                        ('branches', 'branch_id'), ('users', 'verified_by'),
                        ('users', 'approved_by')):
        if (target, (key,)) not in scope_fks:
            failures.append('Branch scopes: missing foreign key ' + key)
    scope_checks = {x.get('name') for x in inspector.get_check_constraints(
        'vending_point_branch_scopes')}
    for name in ('ck_scope_independent_approval', 'ck_scope_positive_branch',
                 'ck_scope_evidence_digest', 'ck_scope_revocation_order'):
        if name not in scope_checks:
            failures.append('Branch scopes: missing check ' + name)
    scope_indexes = {x.get('name') for x in inspector.get_indexes('vending_point_branch_scopes')}
    if 'ix_scope_branch_active' not in scope_indexes:
        failures.append('Branch scopes: missing branch query index')
    if required_scope <= scope_cols:
        from modules.auth.branch_scope import scope_integrity_errors
        failures.extend(scope_integrity_errors(connection))

    # Stage 10: authorization decisions and proof issuance must leave durable
    # database evidence. A partially applied migration is NOT a ready database.
    review_columns = {
        'scope_review_requests': {'id', 'vending_point_id', 'branch_id', 'evidence_sha256',
                                  'requested_by', 'requested_at', 'status', 'reviewed_by', 'reviewed_at'},
        'scope_review_events': {'id', 'review_id', 'action', 'actor_id', 'occurred_at'},
        'staging_read_grant_issues': {'id', 'operator_id', 'proof_sha256', 'request_sha256',
                                     'auth_epoch', 'issued_at', 'expires_at'},
    }
    for table, expected in review_columns.items():
        actual = {column['name'] for column in inspector.get_columns(table)}
        if expected - actual:
            failures.append(table + ': missing audit columns')
        if set(inspector.get_pk_constraint(table).get('constrained_columns') or ()) != {'id'}:
            failures.append(table + ': missing primary key')
    required_review_indexes = {
        'scope_review_requests': {'ux_scope_one_pending_per_point', 'ix_scope_review_status_requested'},
        'scope_review_events': {'ix_scope_event_review_time'},
        'staging_read_grant_issues': {'ix_stage10_grants_operator_time'},
    }
    for table, expected in required_review_indexes.items():
        if expected - {index.get('name') for index in inspector.get_indexes(table)}:
            failures.append(table + ': missing critical concurrency/audit index')
    partial = next((x for x in inspector.get_indexes('scope_review_requests')
                    if x.get('name') == 'ux_scope_one_pending_per_point'), None)
    if partial is None or not partial.get('unique'):
        failures.append('Scope review concurrent pending assignments lack unique enforcement')
    checks_required = {
        'scope_review_requests': {'ck_scope_review_status', 'ck_scope_review_positive_branch',
                                  'ck_scope_review_evidence', 'ck_scope_review_independence',
                                  'ck_scope_review_decision'},
        'scope_review_events': {'ck_scope_event_action'},
    }
    for table, expected in checks_required.items():
        if expected - {x.get('name') for x in inspector.get_check_constraints(table)}:
            failures.append(table + ': missing authorization constraints')
    # Existence and uniqueness of grant fingerprints are server-enforced, not
    # application-only; otherwise the audit cannot prove each issuance.
    grant_uniques = {
        frozenset(x.get('column_names') or ())
        for x in inspector.get_unique_constraints('staging_read_grant_issues')
    }
    grant_uniques.update(frozenset(x.get('column_names') or ()) for x in
                         inspector.get_indexes('staging_read_grant_issues') if x.get('unique'))
    if frozenset({'proof_sha256'}) not in grant_uniques:
        failures.append('Staging read grant digest must be uniquely audited')
    if (all(expected <= {column['name'] for column in inspector.get_columns(table)}
            for table, expected in review_columns.items())):
        from modules.auth.scope_review import review_integrity_errors
        failures.extend(review_integrity_errors(connection))

    # Stage 12: asynchronous observations cannot be upgraded into payments.
    # Check both constraints and evidence-level invariants read-only.
    for table, checks in {
        'daraja_status_queries': {'ck_daraja_query_state', 'ck_daraja_query_expiration',
                                  'ck_daraja_receipt_digest', 'ck_daraja_query_merchant'},
        'daraja_status_events': {'ck_daraja_event_kind', 'ck_daraja_event_untrusted',
                                 'ck_daraja_event_hashes'},
    }.items():
        present = {x.get('name') for x in inspector.get_check_constraints(table)}
        if checks - present:
            failures.append('Daraja quarantine missing DB checks: ' + table)
    event_refs = {(fk.get('referred_table'), tuple(fk.get('constrained_columns') or ()))
                  for fk in inspector.get_foreign_keys('daraja_status_events')}
    if ('daraja_status_queries', ('query_id',)) not in event_refs:
        failures.append('Daraja events require a query foreign key')
    for table, name in (('daraja_status_queries', 'ix_daraja_query_expiry'),
                        ('daraja_status_events', 'ix_daraja_event_query_time')):
        if name not in {x.get('name') for x in inspector.get_indexes(table)}:
            failures.append('Daraja quarantine missing review index: ' + name)
    if connection.execute(text("SELECT 1 FROM daraja_status_events WHERE trust_level <> 'untrusted' LIMIT 1")).first():
        failures.append('A Daraja observation was incorrectly marked trusted')

    # Schema CHECKs do not protect against accidental UPDATE/DELETE of
    # previously observed callback evidence. Require actual database triggers.
    if connection.dialect.name == 'postgresql':
        trigger_sql = "SELECT tgname FROM pg_trigger WHERE tgrelid = 'daraja_status_events'::regclass AND NOT tgisinternal"
    elif connection.dialect.name == 'sqlite':
        trigger_sql = "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='daraja_status_events'"
    else:
        trigger_sql = None
    triggers = {record[0] for record in connection.execute(text(trigger_sql))} if trigger_sql else set()
    for required in ('tr_daraja_events_immutable_update',
                     'tr_daraja_events_immutable_delete'):
        if required not in triggers:
            failures.append('Daraja immutable audit trigger missing: ' + required)

    unique_required = {
        "payments": (("mpesa_transaction_id",),),
        "settlement_entries": (("operation_key",), ("reverses_entry_id",)),
        "payment_reversals": (("payment_id",), ("operation_key",)),
        "daraja_status_queries": (("originator_conversation_id",), ("conversation_id",)),
        "daraja_status_events": (("query_id", "event_kind", "payload_sha256"),),
    }
    for table, expected_keys in unique_required.items():
        unique_sets = {
            frozenset(record.get("column_names") or ())
            for record in inspector.get_unique_constraints(table)
        }
        unique_sets.update(
            frozenset(record.get("column_names") or ())
            for record in inspector.get_indexes(table) if record.get("unique")
        )
        for columns in expected_keys:
            if frozenset(columns) not in unique_sets:
                failures.append(f"{table}: missing unique constraint on {', '.join(columns)}")

    foreign_keys = {
        (fk.get("referred_table"), tuple(fk.get("constrained_columns") or ()))
        for fk in inspector.get_foreign_keys("settlement_entries")
    }
    for referent, column in (("payments", "payment_id"), ("bills", "bill_id"),
                             ("settlement_entries", "reverses_entry_id")):
        if (referent, (column,)) not in foreign_keys:
            failures.append(f"settlement_entries: missing foreign key {column} -> {referent}")

    checks = {c.get("name") for c in inspector.get_check_constraints("settlement_entries")}
    for name in ("ck_settlement_amount_positive", "ck_settlement_entry_shape"):
        if name not in checks:
            failures.append(f"settlement_entries: missing check constraint {name}")
    ledger_indexes = {idx["name"] for idx in inspector.get_indexes("settlement_entries")}
    for name in ("ix_settlement_payment_bill", "ix_settlement_bill_recorded"):
        if name not in ledger_indexes:
            failures.append(f"settlement_entries: missing index {name}")

    revisions = {row[0] for row in connection.execute(
        text("SELECT version_num FROM alembic_version"))}
    if revisions != {HEAD_REVISION}:
        failures.append("Database is not at the approved Stage 12 Alembic head")

    # Do not query using columns that do not exist on an incomplete deployment.
    if any(expected - columns_present[table] for table, expected in expected_columns.items()):
        return failures

    # These SELECTs flag ledger inconsistencies that can bypass field-level
    # CHECK/FK constraints (e.g., a valid FK pointing at the wrong payment).
    consistency_queries = {
        "Reversal references a mismatched original settlement": """
            SELECT 1 FROM settlement_entries r
            LEFT JOIN settlement_entries a ON a.id = r.reverses_entry_id
            WHERE r.entry_type = 'reverse' AND (
                a.id IS NULL OR a.entry_type <> 'apply'
                OR a.payment_id <> r.payment_id OR a.bill_id <> r.bill_id
                OR a.amount <> r.amount
            ) LIMIT 1
        """,
        "Settlement is assigned to a different meter from its payment": """
            SELECT 1 FROM settlement_entries e
            JOIN payments p ON p.id = e.payment_id
            JOIN bills b ON b.id = e.bill_id
            WHERE p.meter_account_id IS NULL
               OR p.meter_account_id <> b.meter_account_id LIMIT 1
        """,
        "Reversal event has a payment without reversed status": """
            SELECT 1 FROM payment_reversals r
            JOIN payments p ON p.id = r.payment_id
            WHERE LOWER(CAST(p.status AS VARCHAR)) <> 'reversed' LIMIT 1
        """,
        "A reversed payment has no reversal event": """
            SELECT 1 FROM payments p
            WHERE LOWER(CAST(p.status AS VARCHAR)) = 'reversed'
              AND NOT EXISTS (SELECT 1 FROM payment_reversals r
                              WHERE r.payment_id = p.id) LIMIT 1
        """,
        "A reversal is missing its payment reversal event": """
            SELECT 1 FROM settlement_entries e
            WHERE e.entry_type = 'reverse'
              AND NOT EXISTS (SELECT 1 FROM payment_reversals r
                              WHERE r.payment_id = e.payment_id) LIMIT 1
        """,
    }
    for message, query in consistency_queries.items():
        if connection.execute(text(query)).first() is not None:
            failures.append(message)
    return failures


def verify_database(uri: str) -> list[str]:
    """Inspect staging PostgreSQL with no database mutations or secret output."""
    engine = None
    try:
        engine = create_engine(uri, pool_pre_ping=True, connect_args={"connect_timeout": 5})
        if engine.dialect.name != "postgresql":
            return ["A real PostgreSQL connection is required for schema verification"]
        with engine.connect() as connection:
            # Enforce server-side read-only mode *before* inspecting metadata.
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            return audit_connection(connection)
    except Exception:
        return ["Database connection or schema check failed; inspect staging logs"]
    finally:
        if engine is not None:
            engine.dispose()


def main(argv=None, env=None) -> int:
    parser = argparse.ArgumentParser(description="Read-only WaterBill deployment preflight")
    parser.add_argument("--mode", choices=("production", "staging"), default="staging")
    parser.add_argument("--connect", action="store_true", help="Inspect the configured PostgreSQL schema")
    args = parser.parse_args(argv)
    env = dict(os.environ if env is None else env)
    failures = validate_environment(env, args.mode)
    failures.extend(audit_revision_graph())
    # Do not attempt connections if other critical validation failed.
    if args.connect and not failures:
        failures.extend(verify_database(env.get("DB_URL") or env["DATABASE_URL"]))
    if failures:
        print(f"WaterBill {args.mode} deployment: NOT READY")
        for failure in failures:
            print("- " + failure)
        return 1
    if not args.connect:
        print("WaterBill staging environment: CONFIG ONLY; database has NOT been checked")
    else:
        print("WaterBill staging: database schema and configuration preflight passed")
    print("Still required: provider authentication, scoped RBAC, live HTTP/DB tests, restore rehearsal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
