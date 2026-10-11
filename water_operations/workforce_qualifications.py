"""Crew authorizations, shift fatigue, training validity and safe staffing advice.

No result grants a statutory licence or overrides certified safety procedures.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, as_utc, identifier, unique_by


@dataclass(frozen=True)
class Worker:
    worker_id: str
    branch_id: str
    position_code: str
    employed_from: date
    employed_until: date | None = None
    is_active: bool = True

    def __post_init__(self):
        for name in ('worker_id', 'branch_id', 'position_code'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'employed_from', as_date(self.employed_from))
        if self.employed_until is not None:
            object.__setattr__(self, 'employed_until', as_date(self.employed_until))
            if self.employed_until < self.employed_from:
                raise DomainError('staff employment dates reversed')


@dataclass(frozen=True)
class Qualification:
    qualification_id: str
    worker_id: str
    skill_code: str
    issued_on: date
    expires_on: date
    issuer_ref: str
    verification_ref: str
    revoked_on: date | None = None

    def __post_init__(self):
        for name in ('qualification_id', 'worker_id', 'skill_code', 'issuer_ref', 'verification_ref'):
            identifier(getattr(self, name), name)
        for field in ('issued_on', 'expires_on', 'revoked_on'):
            v = getattr(self, field)
            if v is not None:
                object.__setattr__(self, field, as_date(v))
        if self.expires_on < self.issued_on:
            raise DomainError('staff qualification expires before issue')
        if self.revoked_on and self.revoked_on < self.issued_on:
            raise DomainError('staff qualification revoked before issuance')


@dataclass(frozen=True)
class Shift:
    shift_id: str
    worker_id: str
    branch_id: str
    starts_at: datetime
    ends_at: datetime
    shift_type: str
    approved_by: str

    def __post_init__(self):
        for name in ('shift_id', 'worker_id', 'branch_id', 'approved_by'):
            identifier(getattr(self, name), name)
        for field in ('starts_at', 'ends_at'):
            object.__setattr__(self, field, as_utc(getattr(self, field)))
        if self.ends_at <= self.starts_at or self.ends_at - self.starts_at > timedelta(hours=24):
            raise DomainError('invalid shift duration')
        if self.shift_type not in {'field', 'on_call', 'office', 'training'}:
            raise DomainError('invalid shift type')
        if self.worker_id == self.approved_by:
            raise DomainError('self-approved shift not permitted')


@dataclass(frozen=True)
class Leave:
    leave_id: str
    worker_id: str
    starts_at: datetime
    ends_at: datetime
    approved_by: str
    category: str

    def __post_init__(self):
        for name in ('leave_id', 'worker_id', 'approved_by'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'starts_at', as_utc(self.starts_at))
        object.__setattr__(self, 'ends_at', as_utc(self.ends_at))
        if self.ends_at <= self.starts_at or self.approved_by == self.worker_id:
            raise DomainError('invalid leave interval or self-approval')
        if self.category not in {'annual', 'sick', 'training', 'other'}:
            raise DomainError('unsupported leave category')


@dataclass(frozen=True)
class WorkRequirement:
    requirement_id: str
    work_order: str
    branch_id: str
    starts_at: datetime
    ends_at: datetime
    skill_codes: tuple[str, ...]
    min_workers: int
    maximum_hours_in_7_days: int = 60
    minimum_rest_hours: int = 11

    def __post_init__(self):
        for name in ('requirement_id', 'work_order', 'branch_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'starts_at', as_utc(self.starts_at))
        object.__setattr__(self, 'ends_at', as_utc(self.ends_at))
        if self.ends_at <= self.starts_at:
            raise DomainError('work requirement has invalid time window')
        if len(set(self.skill_codes)) != len(self.skill_codes):
            raise DomainError('repeated required skill')
        for skill in self.skill_codes:
            identifier(skill, 'skill')
        if not 1 <= self.min_workers <= 100:
            raise DomainError('crew count out of supported range')
        if not 1 <= self.minimum_rest_hours <= 48:
            raise DomainError('minimum rest hours outside supported range')
        if not 1 <= self.maximum_hours_in_7_days <= 168:
            raise DomainError('weekly hours ceiling invalid')


@dataclass(frozen=True)
class CrewEligibility:
    worker_id: str
    eligible: bool
    reasons: tuple[str, ...]
    matched_skills: tuple[str, ...]
    previous_seven_day_hours: Decimal


def assess_crew(requirement: WorkRequirement, workers: Iterable[Worker],
                qualifications: Iterable[Qualification], shifts: Iterable[Shift],
                leaves: Iterable[Leave]) -> tuple[CrewEligibility, ...]:
    workers = unique_by(workers, lambda r: r.worker_id)
    qualifications = unique_by(qualifications, lambda r: r.qualification_id)
    shifts = unique_by(shifts, lambda r: r.shift_id)
    leaves = unique_by(leaves, lambda r: r.leave_id)
    skills = defaultdict(set)
    for q in qualifications:
        if q.issued_on <= requirement.starts_at.date() <= q.expires_on:
            if q.revoked_on is None or q.revoked_on > requirement.starts_at.date():
                skills[q.worker_id].add(q.skill_code)
    result = []
    for worker in workers:
        reasons = []
        if worker.branch_id != requirement.branch_id:
            reasons.append('DIFFERENT_BRANCH')
        if not worker.is_active or worker.employed_from > requirement.starts_at.date():
            reasons.append('NOT_ACTIVELY_EMPLOYED')
        if worker.employed_until and worker.employed_until < requirement.ends_at.date():
            reasons.append('EMPLOYMENT_ENDS_BEFORE_WORK')
        missing = set(requirement.skill_codes) - skills[worker.worker_id]
        if missing:
            reasons.append('REQUIRED_SKILLS_NOT_VERIFIED')
        for leave in leaves:
            if leave.worker_id == worker.worker_id and leave.starts_at < requirement.ends_at and leave.ends_at > requirement.starts_at:
                reasons.append('APPROVED_LEAVE_CONFLICT')
        previous_window = requirement.starts_at - timedelta(days=7)
        recent_hours = Decimal('0')
        last_end = None
        for shift in sorted((s for s in shifts if s.worker_id == worker.worker_id), key=lambda s: s.starts_at):
            if shift.starts_at < requirement.ends_at and shift.ends_at > requirement.starts_at:
                reasons.append('OVERLAPPING_ASSIGNED_SHIFT')
            if previous_window < shift.ends_at <= requirement.starts_at:
                recent_hours += Decimal(str((shift.ends_at - max(previous_window, shift.starts_at)).total_seconds() / 3600))
            if shift.ends_at <= requirement.starts_at:
                last_end = max(last_end, shift.ends_at) if last_end else shift.ends_at
        if last_end and requirement.starts_at - last_end < timedelta(hours=requirement.minimum_rest_hours):
            reasons.append('INSUFFICIENT_REST')
        new_hours = Decimal(str((requirement.ends_at - requirement.starts_at).total_seconds() / 3600))
        if recent_hours + new_hours > requirement.maximum_hours_in_7_days:
            reasons.append('WEEKLY_HOURS_ABOVE_POLICY')
        result.append(CrewEligibility(worker.worker_id, not reasons, tuple(sorted(set(reasons))),
                                      tuple(sorted(skills[worker.worker_id] & set(requirement.skill_codes))),
                                      recent_hours))
    return tuple(result)


@dataclass(frozen=True)
class CrewPlan:
    work_order: str
    selected_workers: tuple[str, ...]
    qualified_candidates: int
    covered_skill_codes: tuple[str, ...]
    unfilled: int
    warnings: tuple[str, ...]


def propose_crew(requirement: WorkRequirement,
                 eligibilities: Sequence[CrewEligibility]) -> CrewPlan:
    eligibilities = unique_by(eligibilities, lambda e: e.worker_id)
    available = sorted((r for r in eligibilities if r.eligible),
                       key=lambda r: (r.previous_seven_day_hours, r.worker_id))
    selected = []
    covered = set()
    needed = set(requirement.skill_codes)
    # Prefer a worker who adds needed skills at each step; avoid mutating shifts.
    while len(selected) < requirement.min_workers and available:
        choices = sorted(available, key=lambda r: (-len(set(r.matched_skills) - covered),
                                                  r.previous_seven_day_hours, r.worker_id))
        chosen = choices[0]
        selected.append(chosen)
        covered.update(chosen.matched_skills)
        available.remove(chosen)
    warnings = []
    if len(selected) < requirement.min_workers:
        warnings.append('NOT_ENOUGH_ELIGIBLE_WORKERS')
    if needed - covered:
        warnings.append('REQUIRED_SKILL_COVERAGE_INCOMPLETE')
    return CrewPlan(requirement.work_order, tuple(e.worker_id for e in selected),
                    sum(e.eligible for e in eligibilities), tuple(sorted(covered)),
                    max(0, requirement.min_workers - len(selected)), tuple(warnings))


def qualification_expiry_report(workers: Sequence[Worker],
                                qualifications: Sequence[Qualification],
                                as_of: date, days_ahead: int = 60) -> tuple[tuple[str, str, date], ...]:
    as_of = as_date(as_of)
    if not 0 <= days_ahead <= 3650:
        raise DomainError('invalid qualification expiry horizon')
    known = {worker.worker_id for worker in workers}
    result = []
    for qualification in qualifications:
        if qualification.worker_id not in known:
            raise DomainError('qualification belongs to unknown worker')
        if as_of <= qualification.expires_on <= as_of + timedelta(days=days_ahead):
            result.append((qualification.worker_id, qualification.skill_code, qualification.expires_on))
    return tuple(sorted(result))
