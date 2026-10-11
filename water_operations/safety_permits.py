"""Fieldwork permit evidence and stop-work readiness reviews.

All checks are administrative; hazardous work must be assessed and supervised
by qualified professionals under applicable site-specific safety procedures.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_utc, identifier, unique_by


class HazardCategory(str, Enum):
    CONFINED_SPACE = 'confined_space'
    EXCAVATION = 'excavation'
    ELECTRICAL = 'electrical'
    WORK_AT_HEIGHT = 'work_at_height'
    CHEMICAL = 'chemical'
    TRAFFIC = 'traffic'
    PRESSURE = 'pressure'


@dataclass(frozen=True)
class FieldPermit:
    permit_id: str
    site_id: str
    work_order: str
    started_at: datetime
    expires_at: datetime
    responsible_supervisor: str
    hazards: tuple[HazardCategory, ...]
    evidence_ref: str
    authorizer_id: str

    def __post_init__(self):
        for name in ('permit_id', 'site_id', 'work_order', 'responsible_supervisor',
                     'evidence_ref', 'authorizer_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'started_at', as_utc(self.started_at))
        object.__setattr__(self, 'expires_at', as_utc(self.expires_at))
        if self.expires_at <= self.started_at:
            raise DomainError('permit validity must be positive')
        if self.responsible_supervisor == self.authorizer_id:
            raise DomainError('fieldwork permit must have independent authorizer')
        hazards = tuple(HazardCategory(h) for h in self.hazards)
        if not hazards or len(set(hazards)) != len(hazards):
            raise DomainError('permit hazards must be nonempty and unique')
        object.__setattr__(self, 'hazards', hazards)


@dataclass(frozen=True)
class HazardControlEvidence:
    evidence_id: str
    permit_id: str
    hazard: HazardCategory
    control_code: str
    inspected_at: datetime
    inspector_id: str
    reviewed_by: str
    passed: bool
    source_ref: str

    def __post_init__(self):
        for name in ('evidence_id', 'permit_id', 'control_code', 'inspector_id',
                     'reviewed_by', 'source_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'hazard', HazardCategory(self.hazard))
        object.__setattr__(self, 'inspected_at', as_utc(self.inspected_at))
        if self.inspector_id == self.reviewed_by:
            raise DomainError('hazard-control inspection requires independent review')


@dataclass(frozen=True)
class IsolationEvidence:
    isolation_id: str
    permit_id: str
    asset_id: str
    isolated_at: datetime
    verified_at: datetime
    isolation_ref: str
    isolated_by: str
    verified_by: str
    release_at: datetime | None = None

    def __post_init__(self):
        for name in ('isolation_id', 'permit_id', 'asset_id', 'isolation_ref',
                     'isolated_by', 'verified_by'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'isolated_at', as_utc(self.isolated_at))
        object.__setattr__(self, 'verified_at', as_utc(self.verified_at))
        if self.verified_at < self.isolated_at:
            raise DomainError('isolation verified before performed')
        if self.isolated_by == self.verified_by:
            raise DomainError('independent isolation verification required')
        if self.release_at is not None:
            object.__setattr__(self, 'release_at', as_utc(self.release_at))
            if self.release_at < self.verified_at:
                raise DomainError('isolation release before verification')


@dataclass(frozen=True)
class ToolboxAttendance:
    attendance_id: str
    permit_id: str
    worker_id: str
    attended_at: datetime
    briefed_by: str
    hazards_understood: bool
    evidence_ref: str

    def __post_init__(self):
        for name in ('attendance_id', 'permit_id', 'worker_id', 'briefed_by', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'attended_at', as_utc(self.attended_at))
        if self.worker_id == self.briefed_by:
            raise DomainError('toolbox briefing must be delivered by another person')


@dataclass(frozen=True)
class PermitReadiness:
    permit_id: str
    active_at_review: bool
    independently_authorized: bool
    hazards_with_controls: tuple[str, ...]
    unmet_hazards: tuple[str, ...]
    workers_not_briefed: tuple[str, ...]
    pending_isolations: tuple[str, ...]
    can_request_supervisor_review: bool
    warnings: tuple[str, ...]


def review_field_permit(permit: FieldPermit,
                        controls: Iterable[HazardControlEvidence],
                        isolations: Iterable[IsolationEvidence],
                        attendance: Iterable[ToolboxAttendance],
                        required_workers: Sequence[str],
                        *, as_of: datetime) -> PermitReadiness:
    as_of = as_utc(as_of)
    controls = unique_by(controls, lambda r: r.evidence_id)
    isolations = unique_by(isolations, lambda r: r.isolation_id)
    attendance = unique_by(attendance, lambda r: r.attendance_id)
    if any(c.permit_id != permit.permit_id for c in (*controls, *isolations, *attendance)):
        raise DomainError('mixed field permit safety evidence')
    required_workers = tuple(required_workers)
    if len(set(required_workers)) != len(required_workers):
        raise DomainError('duplicate required fieldworker')
    for worker in required_workers:
        identifier(worker, 'worker_id')
    active = permit.started_at <= as_of <= permit.expires_at
    valid_controls = {c.hazard.value for c in controls if c.passed
                      and permit.started_at <= c.inspected_at <= as_of}
    unmet = tuple(sorted(h.value for h in permit.hazards if h.value not in valid_controls))
    briefed = {a.worker_id for a in attendance if a.hazards_understood
               and permit.started_at <= a.attended_at <= as_of}
    missing = tuple(sorted(set(required_workers) - briefed))
    pending = tuple(sorted(i.asset_id for i in isolations if i.verified_at > as_of or
                           (i.release_at is not None and i.release_at <= as_of)))
    warnings = []
    if not active:
        warnings.append('PERMIT_NOT_ACTIVE')
    if unmet:
        warnings.append('MISSING_PASSED_HAZARD_CONTROL_EVIDENCE')
    if missing:
        warnings.append('REQUIRED_WORKERS_NOT_BRIEFED')
    if pending:
        warnings.append('ISOLATION_NO_LONGER_VERIFIED_ACTIVE')
    if not isolations and (HazardCategory.ELECTRICAL in permit.hazards or HazardCategory.PRESSURE in permit.hazards):
        warnings.append('NO_ISOLATION_EVIDENCE_FOR_ENERGY_HAZARD')
    return PermitReadiness(permit.permit_id, active, True,
                           tuple(sorted(valid_controls)), unmet, missing, pending,
                           not warnings, tuple(warnings))


@dataclass(frozen=True)
class StopWorkNotice:
    notice_id: str
    permit_id: str
    raised_at: datetime
    raised_by: str
    hazard_ref: str
    evidence_ref: str
    cleared_at: datetime | None = None
    cleared_by: str = ''

    def __post_init__(self):
        for name in ('notice_id', 'permit_id', 'raised_by', 'hazard_ref', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'raised_at', as_utc(self.raised_at))
        if self.cleared_at:
            object.__setattr__(self, 'cleared_at', as_utc(self.cleared_at))
            if self.cleared_at < self.raised_at or not self.cleared_by or self.cleared_by == self.raised_by:
                raise DomainError('stop-work clearance needs later independent review')


def stop_work_dashboard(notices: Iterable[StopWorkNotice], as_of: datetime) -> dict[str, object]:
    as_of = as_utc(as_of)
    notices = unique_by(notices, lambda r: r.notice_id)
    pending = tuple(sorted(n.notice_id for n in notices
                           if n.raised_at <= as_of and (n.cleared_at is None or n.cleared_at > as_of)))
    return {'notices': len(notices), 'uncleared': pending,
            'permit_ids_with_active_stop_work': tuple(sorted({n.permit_id for n in notices
                                                               if n.notice_id in pending}))}
