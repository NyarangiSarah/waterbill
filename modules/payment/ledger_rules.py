"""Financial settlement invariants independent of Flask and database drivers.

An issued bill has immutable statement fields (total_amount and
amount_brought_forward). Its water_charges are the *new* collectible debt for
that period; the previous balance printed on the statement is not new debt.
Allocations therefore attach to new charges once, never to repeated carryovers.
The mutable outstanding_due is a current rolling account balance.

Existing financial data without matching settlement evidence is NOT inferred or
silently rewritten. It must be reviewed and migrated independently.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from modules.billing.rules import decimal_value, stored_decimal

ZERO = Decimal("0.00")


class LedgerConflict(ValueError):
    """An existing record conflicts with the new accounting ledger."""


def exact_money(value: object, *, name: str, positive: bool = True) -> Decimal:
    """Reject floats, fractional cents, overflows and ambiguous JSON values."""
    if isinstance(value, float):
        raise ValueError(f"{name} must be a decimal string, not a float")
    raw = decimal_value(value, name=name)
    checked = stored_decimal(raw, name=name, strictly_positive=positive)
    if checked != raw:
        raise ValueError(f"{name} must have no fractional cents")
    return checked


def valid_operation_key(value: object) -> str:
    """An opaque caller-generated key; used only for idempotency, not identity."""
    if not isinstance(value, str) or not (12 <= len(value) <= 80):
        raise ValueError("Idempotency-Key must have 12-80 characters")
    if not all(ch.isalnum() or ch in "-_:." for ch in value):
        raise ValueError("Idempotency-Key has invalid characters")
    return value


@dataclass(frozen=True)
class BillBalance:
    bill_id: str
    direct_paid: Decimal
    outstanding: Decimal


def net_entries(entries: list) -> tuple[dict[str, Decimal], dict[str, Decimal]]:
    """Validate append-only journals, return credits by bill and payment.

    A reversal must reference precisely one original application, with the same
    amount, payment and bill; duplicate reversals are forbidden. Missing or
    mismatched reversal links fail closed rather than hiding accounting errors.
    """
    original = {}
    reversed_ids = set()
    seen_ids = set()
    for entry in entries:
        if entry.id in seen_ids:
            raise LedgerConflict("Duplicate settlement entry identifier")
        seen_ids.add(entry.id)
        kind = entry.entry_type
        if kind not in {"apply", "reverse"}:
            raise LedgerConflict("Unknown settlement entry type")
        exact_money(entry.amount, name="entry amount")
        if kind == "apply":
            if entry.reverses_entry_id is not None:
                raise LedgerConflict("Application cannot reference a reversal")
            original[entry.id] = entry
        elif not entry.reverses_entry_id:
            raise LedgerConflict("Reversal is missing its original entry")

    by_bill = defaultdict(lambda: ZERO)
    by_payment = defaultdict(lambda: ZERO)
    for entry in entries:
        amount = exact_money(entry.amount, name="entry amount")
        if entry.entry_type == "reverse":
            parent = original.get(entry.reverses_entry_id)
            if (parent is None or parent.payment_id != entry.payment_id
                    or parent.bill_id != entry.bill_id or
                    exact_money(parent.amount, name="entry amount") != amount):
                raise LedgerConflict("Reversal does not match a posted application")
            if parent.id in reversed_ids:
                raise LedgerConflict("A settlement was reversed twice")
            reversed_ids.add(parent.id)
            amount = -amount
        by_bill[entry.bill_id] += amount
        by_payment[entry.payment_id] += amount
    if any(amount < ZERO for amount in by_bill.values()):
        raise LedgerConflict("A bill has negative credited payments")
    if any(amount < ZERO for amount in by_payment.values()):
        raise LedgerConflict("A payment has negative net allocations")
    return dict(by_bill), dict(by_payment)


def project_balances(bills: list, entries: list, *, check_existing: bool) -> list[BillBalance]:
    """Compute a meter's updated balance without changing issued invoice fields.

    Bills must be a complete time-ordered sequence for this meter. The caller
    holds the meter and bill row locks through the eventual database commit.
    """
    if not bills:
        raise LedgerConflict("No bills exist for this meter")
    ordered = sorted(bills, key=lambda bill: (bill.bill_date, bill.id))
    if len({b.id for b in ordered}) != len(ordered):
        raise LedgerConflict("Duplicate bill in account ledger")
    if exact_money(ordered[0].amount_brought_forward,
                   name="opening balance", positive=False) != ZERO:
        raise LedgerConflict("Legacy opening balance requires a reviewed migration")

    amounts, _ = net_entries(entries)
    if set(amounts) - {b.id for b in ordered}:
        raise LedgerConflict("Settlement references a bill outside this account")

    current = ZERO
    projections = []
    for bill in ordered:
        charges = exact_money(bill.water_charges, name="water charges", positive=False)
        paid = amounts.get(bill.id, ZERO)
        if paid > charges:
            raise LedgerConflict("Settlement exceeds a bill's new water charges")
        if exact_money(bill.total_amount, name="statement total", positive=False) != (
            exact_money(bill.amount_brought_forward, name="statement carryover", positive=False)
            + charges
        ):
            raise LedgerConflict("Existing invoice statement is inconsistent")
        current = stored_decimal(current + charges - paid, name="rolling balance")
        if check_existing:
            old_paid = exact_money(bill.amount_paid, name="existing credited payments", positive=False)
            old_balance = exact_money(bill.outstanding_due,
                                      name="existing outstanding amount", positive=False)
            if old_paid != paid or old_balance != current:
                raise LedgerConflict("Legacy or inconsistent balances require manual reconciliation")
        projections.append(BillBalance(bill.id, paid, current))
    return projections
