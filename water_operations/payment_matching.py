"""Read-only offline remittance matching and discrepancy generation."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from .common import DomainError, Finding, Severity, as_date, identifier, money, unique_by

@dataclass(frozen=True)
class BankLine:
    line_id: str
    receipt: str
    paid_on: date
    amount: Decimal
    account: str

    def __post_init__(self):
        identifier(self.line_id, 'line_id')
        identifier(self.receipt, 'receipt')
        object.__setattr__(self, 'paid_on', as_date(self.paid_on))
        object.__setattr__(self, 'amount', money(self.amount))

@dataclass(frozen=True)
class LedgerReceipt:
    payment_id: str
    receipt: str
    paid_on: date
    amount: Decimal
    account: str
    reversed: bool = False

    def __post_init__(self):
        identifier(self.payment_id, 'payment_id')
        identifier(self.receipt, 'receipt')
        object.__setattr__(self, 'paid_on', as_date(self.paid_on))
        object.__setattr__(self, 'amount', money(self.amount))

@dataclass(frozen=True)
class Match:
    bank_line_id: str
    ledger_id: str
    amount: Decimal

@dataclass(frozen=True)
class Reconciliation:
    matched: tuple[Match, ...]
    findings: tuple[Finding, ...]
    bank_total: Decimal
    ledger_total: Decimal
    matched_total: Decimal


def reconcile(bank_lines, receipts, *, date_tolerance_days=2):
    bank_lines = unique_by(bank_lines, lambda line: line.line_id)
    receipts = unique_by(receipts, lambda receipt: receipt.payment_id)
    if date_tolerance_days < 0:
        raise DomainError('date tolerance must be nonnegative')
    bank_by_receipt = {}
    ledger_by_receipt = {}
    findings = []
    for row in bank_lines:
        bank_by_receipt.setdefault(row.receipt, []).append(row)
    for row in receipts:
        if not row.reversed:
            ledger_by_receipt.setdefault(row.receipt, []).append(row)
    pairs = []
    for receipt in sorted(set(bank_by_receipt) | set(ledger_by_receipt)):
        bank = bank_by_receipt.get(receipt, [])
        ledger = ledger_by_receipt.get(receipt, [])
        if len(bank) > 1 or len(ledger) > 1:
            findings.append(Finding('DUPLICATE_REFERENCE', Severity.ERROR, receipt,
                                    'Reference is not unique on both sides'))
            continue
        if not bank:
            findings.append(Finding('MISSING_BANK', Severity.WARNING, receipt,
                                    'Ledger receipt has no bank confirmation'))
            continue
        if not ledger:
            findings.append(Finding('MISSING_LEDGER', Severity.WARNING, receipt,
                                    'Bank confirmation has no ledger record'))
            continue
        b, l = bank[0], ledger[0]
        if b.amount != l.amount:
            findings.append(Finding('AMOUNT_MISMATCH', Severity.ERROR, receipt,
                                    'Transaction amounts disagree'))
            continue
        if b.account != l.account:
            findings.append(Finding('ACCOUNT_MISMATCH', Severity.ERROR, receipt,
                                    'Transaction accounts disagree'))
            continue
        if abs((b.paid_on - l.paid_on).days) > date_tolerance_days:
            findings.append(Finding('DATE_MISMATCH', Severity.WARNING, receipt,
                                    'Posting dates differ beyond tolerance'))
            continue
        pairs.append(Match(b.line_id, l.payment_id, b.amount))
    return Reconciliation(tuple(pairs), tuple(findings),
                          sum((b.amount for b in bank_lines), Decimal('0')),
                          sum((r.amount for r in receipts if not r.reversed), Decimal('0')),
                          sum((m.amount for m in pairs), Decimal('0')))
