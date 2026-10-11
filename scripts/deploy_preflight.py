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

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

HEAD_REVISION = "d591e367a442"
REQUIRED_TABLES = {
    "bills", "payments", "payment_allocations", "settlement_entries",
    "payment_reversals", "meter_accounts", "alembic_version",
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
    for name in ("SECRET_KEY", "MOBILE_API_TOKEN"):
        value = env.get(name, "")
        if len(value) < 32 or value.startswith(("REPLACE_", "CHANGE_ME")):
            failures.append(f"{name} must be a non-placeholder secret of at least 32 characters")
    if mode == "production":
        failures.append(
            "Production payment-provider verification and per-operator RBAC "
            "are not implemented; payment-writing routes remain disabled"
        )
    return failures


def verify_database(uri: str) -> list[str]:
    """Query only metadata/SELECTs; never print URI or credentials."""
    failures = []
    engine = None
    try:
        engine = create_engine(uri, pool_pre_ping=True, connect_args={"connect_timeout": 5})
        with engine.connect() as connection:
            current = connection.execute(text("SELECT CURRENT_DATABASE()"))
            current.scalar_one()
            tables = set(inspect(connection).get_table_names())
            missing = REQUIRED_TABLES - tables
            if missing:
                failures.append("Required database tables missing: " + ", ".join(sorted(missing)))
            if "alembic_version" in tables:
                revisions = {row[0] for row in connection.execute(
                    text("SELECT version_num FROM alembic_version"))}
                if revisions != {HEAD_REVISION}:
                    failures.append("Database is not at the approved Stage 2 Alembic head")
            if "settlement_entries" in tables:
                columns = {col["name"] for col in inspect(connection).get_columns("settlement_entries")}
                for col in ("payment_id", "bill_id", "operation_key", "reverses_entry_id"):
                    if col not in columns:
                        failures.append(f"Settlement ledger is missing its {col} column")
    except Exception:
        failures.append("Database connection or schema check failed; inspect staging logs")
    finally:
        if engine is not None:
            engine.dispose()
    return failures


def main(argv=None, env=None) -> int:
    parser = argparse.ArgumentParser(description="Read-only WaterBill deployment preflight")
    parser.add_argument("--mode", choices=("production", "staging"), default="staging")
    parser.add_argument("--connect", action="store_true", help="Inspect the configured PostgreSQL schema")
    args = parser.parse_args(argv)
    env = dict(os.environ if env is None else env)
    failures = validate_environment(env, args.mode)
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
    print("Still required: payment-provider authenticity checks, RBAC, live endpoint testing, restore rehearsal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
