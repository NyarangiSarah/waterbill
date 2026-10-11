"""Repeat-failure, asset downtime and maintenance follow-up reliability.

Intervals and failure attribution are supplied as verified maintenance
records. This code does not authorize engineering maintenance decisions.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from statistics import median
from typing import Iterable, Sequence

from .common import DomainError, as_utc, decimal_number, identifier, money, unique_by


@dataclass(frozen=True)
class FailureEvent:
    event_id: str
    asset_id: str
    opened_at: datetime
    restored_at: datetime | None
    failure_code: str
    impact_code: str
    evidence_ref: str
    verified_by: str

    def __post_init__(self):
        for name in ('event_id', 'asset_id', 'failure_code', 'impact_code',
                     'evidence_ref', 'verified_by'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'opened_at', as_utc(self.opened_at))
        if self.restored_at:
            object.__setattr__(self, 'restored_at', as_utc(self.restored_at))
            if self.restored_at < self.opened_at:
                raise DomainError('asset restoration before failure')


@dataclass(frozen=True)
class ReliabilityPolicy:
    policy_id: str
    asset_class: str
    repeat_window_days: int
    minimum_hours_between_failures: int
    warning_downtime_hours: int
    effective_at: datetime

    def __post_init__(self):
        for name in ('policy_id', 'asset_class'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'effective_at', as_utc(self.effective_at))
        if not 1 <= self.repeat_window_days <= 3650:
            raise DomainError('unsupported repeat-failure detection window')
        if not 0 <= self.minimum_hours_between_failures <= 3650:
            raise DomainError('invalid minimum inter-failure interval')
        if not 0 <= self.warning_downtime_hours <= 100000:
            raise DomainError('invalid downtime warning threshold')


@dataclass(frozen=True)
class FailureReview:
    asset_id: str
    failure_count: int
    latest_failed_at: datetime | None
    total_downtime_hours: Decimal
    median_time_to_restore_hours: Decimal | None
    repeat_failures: int
    still_unrestored: bool
    findings: tuple[str, ...]


def failure_reliability(asset_id: str, events: Iterable[FailureEvent],
                        policy: ReliabilityPolicy, *, as_of: datetime) -> FailureReview:
    identifier(asset_id, 'asset_id')
    as_of = as_utc(as_of)
    if policy.effective_at > as_of:
        raise DomainError('reliability policy not yet effective')
    events = unique_by(events, lambda e: e.event_id)
    if any(e.asset_id != asset_id for e in events):
        raise DomainError('failure history includes another asset')
    ordered = sorted((e for e in events if e.opened_at <= as_of),
                     key=lambda e: (e.opened_at, e.event_id))
    findings = []
    downtimes = []
    for event in ordered:
        end = min(event.restored_at or as_of, as_of)
        hours = Decimal(str((end - event.opened_at).total_seconds() / 3600))
        downtimes.append(hours)
        if hours >= policy.warning_downtime_hours and policy.warning_downtime_hours > 0:
            findings.append('PROLONGED_ASSET_DOWNTIME')
    for previous, later in zip(ordered, ordered[1:]):
        if previous.restored_at is None or previous.restored_at > later.opened_at:
            findings.append('OVERLAPPING_OR_UNCLOSED_FAILURE_EVENT')
    repeat = 0
    for event in ordered:
        earlier = [other for other in ordered if other.opened_at < event.opened_at
                   and (event.opened_at - other.opened_at).days <= policy.repeat_window_days
                   and other.failure_code == event.failure_code]
        if earlier:
            repeat += 1
    if repeat:
        findings.append('REPEATED_FAILURE_MODE')
    restored_hours = [Decimal(str((e.restored_at - e.opened_at).total_seconds() / 3600))
                      for e in ordered if e.restored_at and e.restored_at <= as_of]
    return FailureReview(asset_id, len(ordered), ordered[-1].opened_at if ordered else None,
                         sum(downtimes, Decimal('0')),
                         Decimal(str(median(restored_hours))) if restored_hours else None,
                         repeat, any(e.restored_at is None or e.restored_at > as_of for e in ordered),
                         tuple(sorted(set(findings))))


@dataclass(frozen=True)
class RepairEvidence:
    repair_id: str
    failure_event_id: str
    performed_at: datetime
    performed_by: str
    verified_by: str
    spare_ref: str
    evidence_ref: str
    corrective: bool

    def __post_init__(self):
        for name in ('repair_id', 'failure_event_id', 'performed_by',
                     'verified_by', 'spare_ref', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'performed_at', as_utc(self.performed_at))
        if self.performed_by == self.verified_by:
            raise DomainError('repair evidence requires independent verification')


@dataclass(frozen=True)
class MaintenanceFinding:
    repair_id: str
    failure_event_id: str
    code: str


def review_repairs(failures: Iterable[FailureEvent],
                   repairs: Iterable[RepairEvidence]) -> tuple[MaintenanceFinding, ...]:
    failures = unique_by(failures, lambda e: e.event_id)
    repairs = unique_by(repairs, lambda e: e.repair_id)
    known = {f.event_id: f for f in failures}
    findings = []
    repaired = defaultdict(list)
    for repair in repairs:
        event = known.get(repair.failure_event_id)
        if event is None:
            findings.append(MaintenanceFinding(repair.repair_id, repair.failure_event_id,
                                                'REPAIR_FOR_UNKNOWN_FAILURE'))
            continue
        if repair.performed_at < event.opened_at:
            findings.append(MaintenanceFinding(repair.repair_id, repair.failure_event_id,
                                                'REPAIR_PREDATES_FAILURE'))
        repaired[event.event_id].append(repair)
    for event in failures:
        if event.restored_at and not repaired[event.event_id]:
            findings.append(MaintenanceFinding('', event.event_id,
                                                'RESTORATION_WITHOUT_REPAIR_EVIDENCE'))
    return tuple(findings)


def reliability_portfolio(reviews: Iterable[FailureReview]) -> dict[str, object]:
    reviews = unique_by(reviews, lambda r: r.asset_id)
    return {'assets': len(reviews),
            'failure_events': sum(r.failure_count for r in reviews),
            'assets_with_repeat_failure': tuple(sorted(r.asset_id for r in reviews if r.repeat_failures)),
            'unrestored_assets': tuple(sorted(r.asset_id for r in reviews if r.still_unrestored)),
            'total_downtime_hours': sum((r.total_downtime_hours for r in reviews), Decimal('0'))}
