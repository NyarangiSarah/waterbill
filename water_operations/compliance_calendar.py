"""Configurable reporting obligations and independent filing-evidence review.

This module does not encode current Kenyan law or claim regulator approval.
Every obligation must reference a user-reviewed, current controlling policy.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, identifier, unique_by


class ObligationFrequency(str, Enum):
    MONTHLY = 'monthly'
    QUARTERLY = 'quarterly'
    ANNUAL = 'annual'
    ON_EVENT = 'on_event'


@dataclass(frozen=True)
class Obligation:
    obligation_id: str
    owner_branch: str
    authority_ref: str
    description: str
    policy_document_ref: str
    effective_on: date
    expires_on: date | None
    frequency: ObligationFrequency
    due_days_after_period: int
    risk_level: str
    accountable_role: str

    def __post_init__(self):
        for name in ('obligation_id', 'owner_branch', 'authority_ref',
                     'policy_document_ref', 'accountable_role'):
            identifier(getattr(self, name), name)
        if not self.description.strip():
            raise DomainError('compliance obligation description required')
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        if self.expires_on is not None:
            object.__setattr__(self, 'expires_on', as_date(self.expires_on))
            if self.expires_on < self.effective_on:
                raise DomainError('obligation ends before policy effective date')
        object.__setattr__(self, 'frequency', ObligationFrequency(self.frequency))
        if not 0 <= self.due_days_after_period <= 366:
            raise DomainError('unsupported filing grace period')
        if self.risk_level not in {'low', 'medium', 'high', 'critical'}:
            raise DomainError('invalid compliance risk level')


@dataclass(frozen=True)
class FilingEvidence:
    filing_id: str
    obligation_id: str
    period_start: date
    period_end: date
    filed_on: date
    receipt_ref: str
    prepared_by: str
    independently_reviewed_by: str
    outcome: str

    def __post_init__(self):
        for name in ('filing_id', 'obligation_id', 'receipt_ref',
                     'prepared_by', 'independently_reviewed_by'):
            identifier(getattr(self, name), name)
        for name in ('period_start', 'period_end', 'filed_on'):
            object.__setattr__(self, name, as_date(getattr(self, name)))
        if self.period_end < self.period_start:
            raise DomainError('filing period dates are reversed')
        if self.filed_on < self.period_end:
            raise DomainError('filing date precedes reporting period end')
        if self.prepared_by == self.independently_reviewed_by:
            raise DomainError('filing requires independent verification')
        if self.outcome not in {'accepted', 'submitted', 'returned', 'rejected'}:
            raise DomainError('unsupported regulator filing status')


@dataclass(frozen=True)
class FilingWindow:
    obligation_id: str
    starts_on: date
    ends_on: date
    due_on: date
    filed_on: date | None
    status: str
    supporting_receipts: tuple[str, ...]
    warnings: tuple[str, ...]


def _month_end(day: date) -> date:
    if day.month == 12:
        return date(day.year, 12, 31)
    return date(day.year, day.month + 1, 1) - timedelta(days=1)


def filing_windows(obligation: Obligation, from_date: date, to_date: date,
                   evidence: Iterable[FilingEvidence],
                   *, reviewed_on: date) -> tuple[FilingWindow, ...]:
    from_date = as_date(from_date)
    to_date = as_date(to_date)
    reviewed_on = as_date(reviewed_on)
    if to_date < from_date or (to_date - from_date).days > 365 * 10:
        raise DomainError('filing window must be positive and bounded')
    if obligation.frequency == ObligationFrequency.ON_EVENT:
        return ()
    evidence = unique_by(evidence, lambda e: e.filing_id)
    if any(e.obligation_id != obligation.obligation_id for e in evidence):
        raise DomainError('filing references a different obligation')
    current = max(from_date, obligation.effective_on)
    if obligation.expires_on is not None:
        to_date = min(to_date, obligation.expires_on)
    result = []
    while current <= to_date:
        if obligation.frequency == ObligationFrequency.MONTHLY:
            period_end = _month_end(current)
        elif obligation.frequency == ObligationFrequency.QUARTERLY:
            qend_month = ((current.month - 1) // 3 + 1) * 3
            period_end = _month_end(date(current.year, qend_month, 1))
        else:
            period_end = date(current.year, 12, 31)
        period_start = (date(current.year, current.month, 1)
                        if obligation.frequency == ObligationFrequency.MONTHLY else
                        date(current.year, ((current.month - 1) // 3) * 3 + 1, 1)
                        if obligation.frequency == ObligationFrequency.QUARTERLY else
                        date(current.year, 1, 1))
        due = period_end + timedelta(days=obligation.due_days_after_period)
        filings = [e for e in evidence if e.period_start == period_start and e.period_end == period_end]
        accepted = [e for e in filings if e.outcome == 'accepted']
        warnings = []
        if len(accepted) > 1:
            warnings.append('MULTIPLE_ACCEPTED_RECEIPTS_REQUIRE_RECONCILIATION')
        if any(e.outcome in {'rejected', 'returned'} for e in filings):
            warnings.append('FILING_REJECTED_OR_RETURNED')
        final = min(accepted, key=lambda e: (e.filed_on, e.filing_id)) if accepted else None
        if final:
            status = 'filed_on_time' if final.filed_on <= due else 'filed_late'
        else:
            status = 'overdue' if reviewed_on > due else 'awaiting_due_date'
        result.append(FilingWindow(obligation.obligation_id, period_start, period_end,
                                   due, final.filed_on if final else None, status,
                                   tuple(sorted(e.receipt_ref for e in filings)), tuple(warnings)))
        current = period_end + timedelta(days=1)
    return tuple(result)


@dataclass(frozen=True)
class ComplianceException:
    exception_id: str
    obligation_id: str
    identified_on: date
    severity: str
    evidence_ref: str
    owner_id: str
    due_on: date
    resolved_on: date | None = None
    verification_ref: str = ''

    def __post_init__(self):
        for name in ('exception_id', 'obligation_id', 'evidence_ref', 'owner_id'):
            identifier(getattr(self, name), name)
        for name in ('identified_on', 'due_on', 'resolved_on'):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, as_date(value))
        if self.due_on < self.identified_on:
            raise DomainError('exception due date precedes detection')
        if self.resolved_on is not None:
            if self.resolved_on < self.identified_on or not self.verification_ref:
                raise DomainError('closed compliance exception needs resolution evidence')
        if self.severity not in {'low', 'medium', 'high', 'critical'}:
            raise DomainError('unsupported compliance exception severity')


def compliance_dashboard(obligations: Iterable[Obligation],
                         windows: Iterable[FilingWindow],
                         exceptions: Iterable[ComplianceException],
                         *, as_of: date) -> dict[str, object]:
    as_of = as_date(as_of)
    obligations = unique_by(obligations, lambda x: x.obligation_id)
    exceptions = unique_by(exceptions, lambda x: x.exception_id)
    known = {o.obligation_id for o in obligations}
    if any(e.obligation_id not in known for e in exceptions):
        raise DomainError('compliance exception references unknown obligation')
    if any(w.obligation_id not in known for w in windows):
        raise DomainError('filing window references unknown obligation')
    due = sum(w.status == 'overdue' for w in windows)
    late = sum(w.status == 'filed_late' for w in windows)
    outstanding = [e for e in exceptions if e.resolved_on is None]
    return {'obligations': len(obligations), 'overdue_filings': due, 'late_filings': late,
            'unresolved_exceptions': len(outstanding),
            'overdue_exceptions': sum(e.due_on < as_of for e in outstanding),
            'critical_unresolved': tuple(sorted(e.exception_id for e in outstanding if e.severity == 'critical'))}
