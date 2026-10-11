"""Grant milestone, eligible expenditure and restricted-funding review.

This is advisory oversight, not financial statements or approval to draw,
spend, or reclassify external donor funds.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable, Sequence

from .common import DomainError, as_date, identifier, money, unique_by


@dataclass(frozen=True)
class FundingAgreement:
    grant_id: str
    donor_ref: str
    utility_project_ref: str
    currency: str
    maximum_award: Decimal
    effective_on: date
    expires_on: date
    eligible_cost_codes: tuple[str, ...]
    agreement_evidence: str
    financial_owner_id: str

    def __post_init__(self):
        for name in ('grant_id', 'donor_ref', 'utility_project_ref', 'currency',
                     'agreement_evidence', 'financial_owner_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        object.__setattr__(self, 'expires_on', as_date(self.expires_on))
        if self.expires_on <= self.effective_on:
            raise DomainError('grant ends before effective date')
        object.__setattr__(self, 'maximum_award', money(self.maximum_award))
        if not self.eligible_cost_codes:
            raise DomainError('grant agreement requires eligible cost categories')
        if len(set(self.eligible_cost_codes)) != len(self.eligible_cost_codes):
            raise DomainError('duplicate grant cost category')


@dataclass(frozen=True)
class FundingMilestone:
    milestone_id: str
    grant_id: str
    due_on: date
    required_evidence_ref: str
    target_amount: Decimal
    verified_on: date | None = None
    verified_by: str = ''

    def __post_init__(self):
        for name in ('milestone_id', 'grant_id', 'required_evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'due_on', as_date(self.due_on))
        object.__setattr__(self, 'target_amount', money(self.target_amount))
        if self.verified_on is not None:
            object.__setattr__(self, 'verified_on', as_date(self.verified_on))
            if not self.verified_by:
                raise DomainError('verified grant milestone requires reviewer identity')


@dataclass(frozen=True)
class GrantExpenditure:
    expense_id: str
    grant_id: str
    incurred_on: date
    cost_code: str
    amount: Decimal
    posted: bool
    receipt_ref: str
    procurement_ref: str
    authorized_by: str

    def __post_init__(self):
        for name in ('expense_id', 'grant_id', 'cost_code', 'receipt_ref',
                     'procurement_ref', 'authorized_by'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'incurred_on', as_date(self.incurred_on))
        object.__setattr__(self, 'amount', money(self.amount))


@dataclass(frozen=True)
class GrantDrawdown:
    drawdown_id: str
    grant_id: str
    requested_on: date
    amount: Decimal
    finance_approver: str
    programme_approver: str
    donor_receipt_ref: str = ''

    def __post_init__(self):
        for name in ('drawdown_id', 'grant_id', 'finance_approver', 'programme_approver'):
            identifier(getattr(self, name), name)
        if self.finance_approver == self.programme_approver:
            raise DomainError('grant drawdown requires independent approvers')
        object.__setattr__(self, 'requested_on', as_date(self.requested_on))
        object.__setattr__(self, 'amount', money(self.amount))
        if self.donor_receipt_ref:
            identifier(self.donor_receipt_ref, 'donor_receipt_ref')


@dataclass(frozen=True)
class GrantPosition:
    grant_id: str
    award_ceiling: Decimal
    eligible_posted_expenditure: Decimal
    ineligible_posted_expenditure: Decimal
    received_drawdowns: Decimal
    pending_drawdowns: Decimal
    remaining_authorized_balance: Decimal
    overdue_milestones: tuple[str, ...]
    warnings: tuple[str, ...]


def grant_position(agreement: FundingAgreement,
                   milestones: Iterable[FundingMilestone],
                   expenditures: Iterable[GrantExpenditure],
                   drawdowns: Iterable[GrantDrawdown],
                   *, as_of: date) -> GrantPosition:
    as_of = as_date(as_of)
    milestones = unique_by(milestones, lambda r: r.milestone_id)
    expenditures = unique_by(expenditures, lambda r: r.expense_id)
    drawdowns = unique_by(drawdowns, lambda r: r.drawdown_id)
    if any(x.grant_id != agreement.grant_id for x in (*milestones, *expenditures, *drawdowns)):
        raise DomainError('mixed grant accounting records')
    valid, invalid = Decimal('0'), Decimal('0')
    warnings = []
    for expense in expenditures:
        if not expense.posted or expense.incurred_on > as_of:
            continue
        if expense.cost_code in agreement.eligible_cost_codes and \
           agreement.effective_on <= expense.incurred_on <= agreement.expires_on:
            valid += expense.amount
        else:
            invalid += expense.amount
    received = sum((d.amount for d in drawdowns if d.requested_on <= as_of and d.donor_receipt_ref), Decimal('0'))
    pending = sum((d.amount for d in drawdowns if d.requested_on <= as_of and not d.donor_receipt_ref), Decimal('0'))
    late = tuple(sorted(m.milestone_id for m in milestones if m.due_on < as_of and not m.verified_on))
    if late:
        warnings.append('GRANT_MILESTONES_OVERDUE')
    if valid > agreement.maximum_award:
        warnings.append('ELIGIBLE_SPENDING_ABOVE_AWARD')
    if received > agreement.maximum_award:
        warnings.append('DRAWDOWNS_ABOVE_GRANT_CEILING')
    if invalid:
        warnings.append('INELIGIBLE_OR_OUT_OF_PERIOD_EXPENDITURE')
    if pending:
        warnings.append('UNCONFIRMED_GRANT_DRAWDOWNS')
    return GrantPosition(agreement.grant_id, agreement.maximum_award, valid, invalid,
                         received, pending, max(Decimal('0'), agreement.maximum_award - valid),
                         late, tuple(warnings))


def grant_portfolio(agreements: Iterable[FundingAgreement],
                    positions: Iterable[GrantPosition]) -> dict[str, object]:
    agreements = unique_by(agreements, lambda a: a.grant_id)
    positions = unique_by(positions, lambda p: p.grant_id)
    known = {a.grant_id: a for a in agreements}
    by_currency = defaultdict(lambda: {'award': Decimal('0'), 'spent': Decimal('0'),
                                       'received': Decimal('0'), 'unconfirmed': Decimal('0')})
    for position in positions:
        if position.grant_id not in known:
            raise DomainError('grant position references unknown agreement')
        currency = known[position.grant_id].currency
        result = by_currency[currency]
        result['award'] += position.award_ceiling
        result['spent'] += position.eligible_posted_expenditure
        result['received'] += position.received_drawdowns
        result['unconfirmed'] += position.pending_drawdowns
    return {'agreements': len(agreements), 'reviewed': len(positions),
            'currency_totals': dict(sorted(by_currency.items())),
            'grants_requiring_review': tuple(sorted(p.grant_id for p in positions if p.warnings))}
