"""Meter-reading field route quality, handover and exception-prevention reviews.

The route builder does not assign permissions, access private customer
locations, navigate public roads, or write meter readings to billing.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Iterable, Sequence

from .common import DomainError, as_date, as_utc, identifier, unique_by


@dataclass(frozen=True)
class MeterVisit:
    visit_id: str
    meter_id: str
    route_area: str
    reading_due_on: date
    priority: int
    access_category: str
    estimated_minutes: int
    account_authorization_ref: str

    def __post_init__(self):
        for name in ('visit_id', 'meter_id', 'route_area', 'account_authorization_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'reading_due_on', as_date(self.reading_due_on))
        if not 1 <= self.priority <= 5 or not 1 <= self.estimated_minutes <= 240:
            raise DomainError('meter visit urgency or service time out of supported bounds')
        if self.access_category not in {'accessible', 'appointment', 'restricted', 'unknown'}:
            raise DomainError('unknown meter access category')


@dataclass(frozen=True)
class ReaderAvailability:
    reader_id: str
    area_id: str
    workday: date
    available_minutes: int
    qualification_ref: str
    verified_on: date

    def __post_init__(self):
        for name in ('reader_id', 'area_id', 'qualification_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'workday', as_date(self.workday))
        object.__setattr__(self, 'verified_on', as_date(self.verified_on))
        if not 0 <= self.available_minutes <= 1440:
            raise DomainError('reader availability minutes outside supported range')
        if self.verified_on > self.workday:
            raise DomainError('reader qualification review occurs after workday')


@dataclass(frozen=True)
class VisitResult:
    result_id: str
    visit_id: str
    reader_id: str
    attempted_at: datetime
    outcome: str
    evidence_ref: str
    counter_ref: str = ''

    def __post_init__(self):
        for name in ('result_id', 'visit_id', 'reader_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'attempted_at', as_utc(self.attempted_at))
        if self.outcome not in {'read_verified', 'access_denied', 'meter_fault',
                                'unsafe_site', 'not_found', 'customer_absent'}:
            raise DomainError('unsupported meter reading visit result')
        if self.outcome == 'read_verified' and not self.counter_ref:
            raise DomainError('verified visit needs separate counter evidence')


@dataclass(frozen=True)
class RouteAssignment:
    reader_id: str
    workday: date
    visit_ids: tuple[str, ...]
    estimated_minutes: int
    assignments_review_only: bool


@dataclass(frozen=True)
class ReadingRoutePlan:
    assignments: tuple[RouteAssignment, ...]
    unallocated_visit_ids: tuple[str, ...]
    plan_warnings: tuple[str, ...]


def plan_meter_visits(visits: Iterable[MeterVisit],
                     readers: Iterable[ReaderAvailability],
                     *, workday: date) -> ReadingRoutePlan:
    workday = as_date(workday)
    visits = unique_by(visits, lambda x: x.visit_id)
    readers = unique_by(readers, lambda x: (x.reader_id, x.workday))
    available = sorted((r for r in readers if r.workday == workday), key=lambda r: (r.area_id, r.reader_id))
    committed = {r.reader_id: 0 for r in available}
    assigned = defaultdict(list)
    pending = []
    warnings = []
    for visit in sorted(visits, key=lambda v: (-v.priority, v.reading_due_on, v.visit_id)):
        if visit.access_category != 'accessible':
            pending.append(visit.visit_id)
            warnings.append('VISIT_REQUIRES_ACCESS_REVIEW')
            continue
        candidates = [r for r in available if r.area_id == visit.route_area
                      and committed[r.reader_id] + visit.estimated_minutes <= r.available_minutes]
        if not candidates:
            pending.append(visit.visit_id)
            continue
        chosen = min(candidates, key=lambda r: (committed[r.reader_id], r.reader_id))
        committed[chosen.reader_id] += visit.estimated_minutes
        assigned[chosen.reader_id].append(visit.visit_id)
    assignments = tuple(RouteAssignment(r.reader_id, workday,
                                        tuple(assigned[r.reader_id]), committed[r.reader_id], True)
                        for r in available)
    if pending:
        warnings.append('UNALLOCATED_VISITS')
    return ReadingRoutePlan(assignments, tuple(sorted(pending)), tuple(sorted(set(warnings))))


@dataclass(frozen=True)
class RouteCoverage:
    scheduled_visits: int
    attempted: int
    verified_reads: int
    unsafe_or_denied: int
    missing_evidence: tuple[str, ...]
    failed_or_unresolved: tuple[str, ...]
    completion_percent: Decimal | None


def meter_route_coverage(visits: Iterable[MeterVisit],
                         results: Iterable[VisitResult], *, workday: date) -> RouteCoverage:
    workday = as_date(workday)
    visits = unique_by(visits, lambda v: v.visit_id)
    results = unique_by(results, lambda r: r.result_id)
    known = {v.visit_id for v in visits}
    attempts = defaultdict(list)
    for result in results:
        if result.visit_id not in known:
            raise DomainError('field visit result for unknown meter stop')
        if result.attempted_at.date() != workday:
            continue
        attempts[result.visit_id].append(result)
    verified = 0
    blocked = 0
    failed = []
    for visit in visits:
        records = attempts.get(visit.visit_id, [])
        if not records:
            continue
        if len({r.reader_id for r in records}) > 1:
            failed.append(visit.visit_id)
            continue
        if any(r.outcome == 'read_verified' for r in records):
            verified += 1
        else:
            failed.append(visit.visit_id)
        blocked += any(r.outcome in {'unsafe_site', 'access_denied'} for r in records)
    missing = tuple(sorted(known - set(attempts)))
    percent = Decimal(verified) / len(visits) * 100 if visits else None
    return RouteCoverage(len(visits), len(attempts), verified, blocked, missing,
                         tuple(sorted(failed)), percent)


def reading_crew_portfolio(plans: Iterable[ReadingRoutePlan]) -> dict[str, object]:
    plans = tuple(plans)
    assigned = sum((len(a.visit_ids) for plan in plans for a in plan.assignments), 0)
    pending = sum((len(plan.unallocated_visit_ids) for plan in plans), 0)
    return {'plans': len(plans), 'assigned_visits': assigned, 'pending_visits': pending,
            'estimated_field_minutes': sum(a.estimated_minutes for p in plans for a in p.assignments)}
