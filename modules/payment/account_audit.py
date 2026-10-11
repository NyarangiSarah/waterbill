"""Read-only forensic reconciliation of one meter's financial records.

This module does not mutate SQLAlchemy objects or make provider-authenticity
claims. It detects mismatches requiring independently evidenced human review;
it MUST NOT be used to generate opening balances, fake provider receipts, or
synthetic migration rows. All public outputs use issue codes, not PII.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping
from types import SimpleNamespace
from decimal import Decimal
from typing import Iterable

from modules.payment.ledger_rules import LedgerConflict, exact_money, net_entries, project_balances

ZERO = Decimal("0.00")


def field(item, name: str):
    return item[name] if isinstance(item, Mapping) else getattr(item, name)


def value_status(item) -> str:
    status = field(item, "status")
    return str(getattr(status, "value", status)).lower()


@dataclass(frozen=True)
class AccountAudit:
    """Aggregate, deliberately identity-free output for one account."""

    ok: bool
    issue_codes: tuple[str, ...]
    bill_count: int
    payment_count: int
    settlement_count: int
    reversal_count: int
    new_charges: str | None
    net_credits: str | None
    account_outstanding: str | None

    def as_dict(self) -> dict:
        return {
            "ok": self.ok,
            "issue_codes": list(self.issue_codes),
            "counts": {
                "bills": self.bill_count,
                "payments": self.payment_count,
                "settlement_entries": self.settlement_count,
                "payment_reversals": self.reversal_count,
            },
            "totals": {
                "new_charges": self.new_charges,
                "net_credits": self.net_credits,
                "account_outstanding": self.account_outstanding,
            },
            "notice": "Read-only consistency audit; not proof of payment-provider settlement",
        }


def audit_account(
    *, meter_id: str, bills: Iterable, payments: Iterable,
    entries: Iterable, reversal_events: Iterable,
    legacy_allocations: Iterable = (), customer_id: str | None = None,
) -> AccountAudit:
    """Check allocations, ledger entries and issuance snapshots together.

    Caller must provide the complete ordered bill series for the account, all
    associated payments/credits, and their reversal events. The database CLI
    handles those selection requirements using server-side read-only queries.
    """
    # SQLAlchemy RowMapping implements Mapping; the pure financial primitives
    # below use attribute access, so normalize once without mutating originals.
    as_object = lambda item: SimpleNamespace(**dict(item)) if isinstance(item, Mapping) else item
    bills = [as_object(b) for b in bills]
    payments = [as_object(p) for p in payments]
    entries = [as_object(e) for e in entries]
    reversal_events = [as_object(r) for r in reversal_events]
    legacy_allocations = list(legacy_allocations)
    issues: set[str] = set()
    if not bills:
        issues.add("NO_BILLS")
    if legacy_allocations:
        issues.add("LEGACY_ALLOCATION_EVIDENCE")

    bill_ids = {field(b, "id") for b in bills}
    payment_ids = {field(p, "id") for p in payments}
    if len(bill_ids) != len(bills):
        issues.add("DUPLICATE_BILL_IDS")
    if len(payment_ids) != len(payments):
        issues.add("DUPLICATE_PAYMENT_IDS")

    for bill in bills:
        if field(bill, "meter_account_id") != meter_id:
            issues.add("FOREIGN_METER_BILL")
    for payment in payments:
        if field(payment, "meter_account_id") != meter_id:
            issues.add("FOREIGN_METER_PAYMENT")
        if customer_id is not None and field(payment, "customer_id") != customer_id:
            issues.add("PAYMENT_CUSTOMER_MISMATCH")
        if field(payment, "bill_id") is not None:
            issues.add("LEGACY_DIRECT_PAYMENT_LINK")

    for entry in entries:
        if field(entry, "payment_id") not in payment_ids:
            issues.add("MISSING_PAYMENT_FOR_ENTRY")
        if field(entry, "bill_id") not in bill_ids:
            issues.add("ENTRY_TO_FOREIGN_BILL")

    payment_event_counts: dict[str, int] = {}
    for event in reversal_events:
        pay_id = field(event, "payment_id")
        payment_event_counts[pay_id] = payment_event_counts.get(pay_id, 0) + 1
        if pay_id not in payment_ids:
            issues.add("ORPHAN_REVERSAL_EVENT")
    if any(n > 1 for n in payment_event_counts.values()):
        issues.add("DUPLICATE_REVERSAL_EVENT")

    net_by_bill: dict[str, Decimal] = {}
    net_by_payment: dict[str, Decimal] = {}
    try:
        net_by_bill, net_by_payment = net_entries(entries)
    except (LedgerConflict, ValueError):
        issues.add("BROKEN_SETTLEMENT_JOURNAL")

    if len({field(e, "operation_key") for e in entries}) != len(entries):
        issues.add("DUPLICATE_OPERATION_KEYS")
    if len({field(e, "operation_key") for e in reversal_events}) != len(reversal_events):
        issues.add("DUPLICATE_REVERSAL_KEYS")

    for payment in payments:
        p_id = field(payment, "id")
        status = value_status(payment)
        has_reversal = p_id in payment_event_counts
        credited = net_by_payment.get(p_id, ZERO)
        if (status == "reversed") != has_reversal:
            issues.add("PAYMENT_REVERSAL_STATUS_MISMATCH")
        if status not in {"completed", "reversed"} and credited > ZERO:
            issues.add("UNVERIFIED_PAYMENT_HAS_CREDITS")
        if status == "reversed" and credited != ZERO:
            issues.add("REVERSED_PAYMENT_HAS_CREDITS")
        try:
            amount = exact_money(field(payment, "amount"), name="payment amount")
            if credited > amount:
                issues.add("PAYMENT_OVERALLOCATED")
        except ValueError:
            issues.add("INVALID_PAYMENT_AMOUNT")

    if any(field(e, "entry_type") == "reverse" and
           field(e, "payment_id") not in payment_event_counts for e in entries):
        issues.add("REVERSE_ENTRY_MISSING_EVENT")

    new_charges = None
    net_credits = None
    outstanding = None
    try:
        projected = project_balances(bills, entries, check_existing=True)
        new_charges = format(sum((exact_money(field(b, "water_charges"),
                                              name="water charges", positive=False)
                                  for b in bills), ZERO), ".2f")
        net_credits = format(sum(net_by_bill.values(), ZERO), ".2f")
        outstanding = format(projected[-1].outstanding, ".2f")
    except (LedgerConflict, ValueError, IndexError, TypeError, AttributeError):
        issues.add("ACCOUNT_BALANCES_INCONSISTENT")

    return AccountAudit(
        ok=not issues,
        issue_codes=tuple(sorted(issues)),
        bill_count=len(bills),
        payment_count=len(payments),
        settlement_count=len(entries),
        reversal_count=len(reversal_events),
        new_charges=new_charges,
        net_credits=net_credits,
        account_outstanding=outstanding,
    )
