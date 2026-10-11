#!/usr/bin/env python3
"""Inspect one meter account without database writes or exposing customer PII.

Run only against an authorized, anonymized staging database. Requires the
latest migration and a read-only PostgreSQL database account. Never print the
connection URI, individual payment amounts, customer IDs or phone numbers.

    DB_URL=postgresql+psycopg2://... python scripts/audit_meter.py --meter-id UUID

The output is a coarse JSON aggregate and review checklist, NOT a migration.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from sqlalchemy import MetaData, Table, create_engine, or_, select, text

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modules.payment.account_audit import audit_account  # noqa: E402
from scripts.deploy_preflight import audit_connection  # noqa: E402


def audit_meter(connection, meter_id: str) -> dict:
    """Run read-only queries through a caller-controlled SQLAlchemy connection."""
    schema_errors = audit_connection(connection)
    if schema_errors:
        # Never return detailed amounts or DB internal content.
        return {"ok": False, "issue_codes": ["DATABASE_SCHEMA_NOT_READY"],
                "schema_findings": schema_errors}

    tables = {}
    metadata = MetaData()
    for name in ("bills", "payments", "settlement_entries", "payment_reversals",
                 "payment_allocations"):
        tables[name] = Table(name, metadata, autoload_with=connection)
    bills_table = tables["bills"]
    payments_table = tables["payments"]
    entries_table = tables["settlement_entries"]
    reversal_table = tables["payment_reversals"]
    allocations_table = tables["payment_allocations"]

    bill_rows = connection.execute(select(bills_table).where(
        bills_table.c.meter_account_id == meter_id).order_by(
        bills_table.c.bill_date, bills_table.c.id)).mappings().all()
    bill_ids = [b["id"] for b in bill_rows]
    direct_payments = connection.execute(select(payments_table).where(
        payments_table.c.meter_account_id == meter_id)).mappings().all()
    payment_ids = {p["id"] for p in direct_payments}
    entry_filter = []
    if bill_ids:
        entry_filter.append(entries_table.c.bill_id.in_(bill_ids))
    if payment_ids:
        entry_filter.append(entries_table.c.payment_id.in_(payment_ids))
    entry_rows = (connection.execute(select(entries_table).where(
        or_(*entry_filter))).mappings().all() if entry_filter else [])
    payment_ids.update(e["payment_id"] for e in entry_rows)
    payments = (connection.execute(select(payments_table).where(
        payments_table.c.id.in_(payment_ids))).mappings().all() if payment_ids else [])
    reversals = (connection.execute(select(reversal_table).where(
        reversal_table.c.payment_id.in_(payment_ids))).mappings().all() if payment_ids else [])
    legacy = (connection.execute(select(allocations_table).where(
        allocations_table.c.bill_id.in_(bill_ids))).mappings().all() if bill_ids else [])
    # The CLI does not attempt to infer the account owner's identity from
    # multiple historical customer records; it only validates the meter link.
    return audit_account(meter_id=meter_id, bills=bill_rows, payments=payments,
                         entries=entry_rows, reversal_events=reversals,
                         legacy_allocations=legacy).as_dict()


def main(argv=None, env=None):
    parser = argparse.ArgumentParser(description="Read-only per-meter financial audit")
    parser.add_argument("--meter-id", required=True, help="Exact meter-account ID")
    args = parser.parse_args(argv)
    if not 1 <= len(args.meter_id) <= 60 or any(ord(c) < 32 for c in args.meter_id):
        parser.error("meter-id must be a printable identifier of at most 60 characters")
    env = os.environ if env is None else env
    url = env.get("DB_URL") or env.get("DATABASE_URL")
    if not url:
        print("Cannot inspect: a database connection URL is required", file=sys.stderr)
        return 2
    engine = None
    try:
        engine = create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
        if engine.dialect.name != "postgresql":
            print("Only a read-only PostgreSQL connection is supported", file=sys.stderr)
            return 2
        with engine.connect() as connection:
            # Server-enforced even if the account is accidentally overprivileged.
            connection.execute(text("SET TRANSACTION READ ONLY"))
            result = audit_meter(connection, args.meter_id)
            print(json.dumps(result, sort_keys=True))
            return 0 if result["ok"] else 1
    except Exception:
        # Never echo exceptions, which may contain connection details or PII.
        print("Database inspection failed; review private operator logs", file=sys.stderr)
        return 2
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
