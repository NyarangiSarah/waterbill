"""Monthly utility operating budgets, evidence-based variance and forecast.

No scenario in this module makes cash disbursements or accounting postings.
Budget approvals and actual expense data are supplied independently.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from statistics import median
from typing import Iterable, Sequence

from .common import DomainError, as_date, decimal_number, identifier, money, unique_by


@dataclass(frozen=True)
class CostCentre:
    centre_id: str
    branch_id: str
    department_code: str
    manager_id: str
    active_on: date
    closed_on: date | None = None

    def __post_init__(self):
        for name in ('centre_id', 'branch_id', 'department_code', 'manager_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'active_on', as_date(self.active_on))
        if self.closed_on:
            object.__setattr__(self, 'closed_on', as_date(self.closed_on))
            if self.closed_on < self.active_on:
                raise DomainError('cost centre closed before opening')


@dataclass(frozen=True)
class BudgetLine:
    line_id: str
    cost_centre: str
    month: date
    expense_code: str
    amount: Decimal
    currency: str
    approved_by: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('line_id', 'cost_centre', 'expense_code', 'currency',
                     'approved_by', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'month', as_date(self.month))
        if self.month.day != 1:
            raise DomainError('operating budget month must be first calendar day')
        object.__setattr__(self, 'amount', money(self.amount))


@dataclass(frozen=True)
class ActualCost:
    expense_id: str
    cost_centre: str
    posted_on: date
    expense_code: str
    amount: Decimal
    currency: str
    posting_evidence: str
    posted: bool

    def __post_init__(self):
        for name in ('expense_id', 'cost_centre', 'expense_code', 'currency', 'posting_evidence'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'posted_on', as_date(self.posted_on))
        object.__setattr__(self, 'amount', money(self.amount, negative=True))


@dataclass(frozen=True)
class BudgetTransfer:
    transfer_id: str
    from_line: str
    to_line: str
    amount: Decimal
    approved_on: date
    source_manager: str
    destination_manager: str
    finance_approver: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('transfer_id', 'from_line', 'to_line', 'source_manager',
                     'destination_manager', 'finance_approver', 'evidence_ref'):
            identifier(getattr(self, name), name)
        if self.from_line == self.to_line:
            raise DomainError('budget transfer must change destination line')
        object.__setattr__(self, 'approved_on', as_date(self.approved_on))
        object.__setattr__(self, 'amount', money(self.amount))
        if self.amount <= 0:
            raise DomainError('budget transfer amount must be positive')
        if len({self.source_manager, self.destination_manager, self.finance_approver}) != 3:
            raise DomainError('budget transfer needs independent managers and financial approver')


@dataclass(frozen=True)
class BudgetVariance:
    line_id: str
    period: date
    currency: str
    original_budget: Decimal
    adjusted_budget: Decimal
    actual_cost: Decimal
    variance_remaining: Decimal
    percent_used: Decimal | None
    requires_review: bool
    findings: tuple[str, ...]


def budget_variances(lines: Iterable[BudgetLine], actuals: Iterable[ActualCost],
                     transfers: Iterable[BudgetTransfer], *, as_of: date) -> tuple[BudgetVariance, ...]:
    as_of = as_date(as_of)
    lines = unique_by(lines, lambda x: x.line_id)
    actuals = unique_by(actuals, lambda x: x.expense_id)
    transfers = unique_by(transfers, lambda x: x.transfer_id)
    lookup = {x.line_id: x for x in lines}
    moved = defaultdict(lambda: Decimal('0'))
    for transfer in transfers:
        if transfer.from_line not in lookup or transfer.to_line not in lookup:
            raise DomainError('budget transfer references missing line')
        source = lookup[transfer.from_line]
        dest = lookup[transfer.to_line]
        if source.currency != dest.currency or source.month != dest.month:
            raise DomainError('budget transfer crosses currency or period')
        if transfer.approved_on <= as_of:
            moved[transfer.from_line] -= transfer.amount
            moved[transfer.to_line] += transfer.amount
    spent = defaultdict(lambda: Decimal('0'))
    for actual in actuals:
        if not actual.posted or actual.posted_on > as_of:
            continue
        matches = [x for x in lines if x.cost_centre == actual.cost_centre
                   and x.expense_code == actual.expense_code
                   and x.currency == actual.currency
                   and x.month.year == actual.posted_on.year
                   and x.month.month == actual.posted_on.month]
        if len(matches) != 1:
            raise DomainError('actual cost cannot match exactly one approved budget line')
        spent[matches[0].line_id] += actual.amount
    results = []
    for line in sorted(lines, key=lambda l: l.line_id):
        adjusted = line.amount + moved[line.line_id]
        used = spent[line.line_id]
        findings = []
        if adjusted < 0:
            findings.append('BUDGET_TRANSFER_EXCEEDS_AVAILABLE_LINE')
        if used > adjusted:
            findings.append('ACTUAL_SPEND_ABOVE_APPROVED_BUDGET')
        if used < 0:
            findings.append('NET_NEGATIVE_ACTUAL_COST_REQUIRES_RECONCILIATION')
        results.append(BudgetVariance(line.line_id, line.month, line.currency,
                                      line.amount, adjusted, used, adjusted - used,
                                      used * 100 / adjusted if adjusted > 0 else None,
                                      bool(findings), tuple(findings)))
    return tuple(results)


def budget_run_rate(variances: Sequence[BudgetVariance],
                    remaining_months: int) -> dict[str, object]:
    if not 0 <= remaining_months <= 120:
        raise DomainError('invalid remaining forecast horizon')
    variances = unique_by(variances, lambda v: v.line_id)
    by_currency = defaultdict(list)
    for row in variances:
        by_currency[row.currency].append(row.actual_cost)
    scenarios = {}
    for currency, values in sorted(by_currency.items()):
        estimate = Decimal(str(median(values))) if values else Decimal('0')
        scenarios[currency] = {'historical_median_cost': estimate,
                               'additional_cost_projection': money(estimate * remaining_months),
                               'observations': len(values)}
    return {'forecast_months': remaining_months, 'scenario_by_currency': scenarios,
            'basis': 'simple_median_only_not_cash_forecast'}
