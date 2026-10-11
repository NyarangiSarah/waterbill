"""Field-service crew eligibility, shift capacity and non-binding job dispatch.

No location tracking, GPS collection or automatic worker assignment is
performed. Planned allocations have to be approved by a human dispatcher.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import Iterable, Mapping, Sequence

from .common import DomainError, as_utc, decimal_number, identifier, unique_by


class JobPriority(str, Enum):
    LOW = 'low'
    NORMAL = 'normal'
    HIGH = 'high'
    EMERGENCY = 'emergency'


PRIORITY_WEIGHT = {JobPriority.LOW:1,JobPriority.NORMAL:2,
                   JobPriority.HIGH:4,JobPriority.EMERGENCY:8}


@dataclass(frozen=True)
class Qualification:
    code: str
    valid_from: datetime
    expires_at: datetime
    evidence_ref: str

    def __post_init__(self):
        identifier(self.code,'code')
        identifier(self.evidence_ref,'evidence_ref')
        object.__setattr__(self,'valid_from',as_utc(self.valid_from))
        object.__setattr__(self,'expires_at',as_utc(self.expires_at))
        if self.expires_at <= self.valid_from:
            raise DomainError('qualification validity inverted')


@dataclass(frozen=True)
class Crew:
    crew_id: str
    supervisor_id: str
    members: tuple[str, ...]
    qualifications: tuple[Qualification, ...]
    home_zone: str
    max_shift_hours: Decimal = Decimal('8')
    vehicle_class: str = 'none'
    active: bool = True

    def __post_init__(self):
        identifier(self.crew_id,'crew_id')
        identifier(self.supervisor_id,'supervisor_id')
        identifier(self.home_zone,'home_zone')
        identifier(self.vehicle_class,'vehicle_class')
        unique_by(self.members,lambda x:x)
        for member in self.members:
            identifier(member,'member')
        if not self.members:
            raise DomainError('crew must have at least one member')
        unique_by(self.qualifications,lambda q:(q.code,q.valid_from))
        limit = decimal_number(self.max_shift_hours,field='max_shift_hours')
        if not Decimal('1')<=limit<=Decimal('16'):
            raise DomainError('invalid maximum shift hours')
        object.__setattr__(self,'max_shift_hours',limit)


@dataclass(frozen=True)
class Shift:
    shift_id: str
    crew_id: str
    starts: datetime
    ends: datetime
    approved_by: str
    off_duty_reason: str = ''

    def __post_init__(self):
        for name in ('shift_id','crew_id','approved_by'):
            identifier(getattr(self,name),name)
        object.__setattr__(self,'starts',as_utc(self.starts))
        object.__setattr__(self,'ends',as_utc(self.ends))
        if self.ends<=self.starts or self.ends-self.starts>timedelta(hours=24):
            raise DomainError('shift has invalid time span')


@dataclass(frozen=True)
class FieldJob:
    job_id: str
    zone_id: str
    received_at: datetime
    priority: JobPriority
    needed_qualifications: tuple[str, ...]
    planned_hours: Decimal
    earliest: datetime
    latest_finish: datetime
    min_staff: int = 1
    needs_vehicle_class: str = 'none'
    public_safety_review_required: bool = False

    def __post_init__(self):
        identifier(self.job_id,'job_id')
        identifier(self.zone_id,'zone_id')
        identifier(self.needs_vehicle_class,'needs_vehicle_class')
        for skill in self.needed_qualifications:
            identifier(skill,'qualification')
        unique_by(self.needed_qualifications,lambda x:x)
        object.__setattr__(self,'priority',JobPriority(self.priority))
        for field in ('received_at','earliest','latest_finish'):
            object.__setattr__(self,field,as_utc(getattr(self,field)))
        if self.latest_finish<=self.earliest:
            raise DomainError('job cannot end before it may start')
        hours = decimal_number(self.planned_hours,field='planned_hours')
        if not Decimal('0.25')<=hours<=Decimal('72'):
            raise DomainError('job hours outside supported range')
        object.__setattr__(self,'planned_hours',hours)
        if not isinstance(self.min_staff,int) or not 1<=self.min_staff<=50:
            raise DomainError('invalid minimum staffing')


@dataclass(frozen=True)
class ProposedAssignment:
    job_id: str
    crew_id: str
    shift_id: str
    starts: datetime
    finishes: datetime
    qualifications_verified: tuple[str, ...]
    travel_allowance_minutes: int
    reason: str
    human_approval_required: bool = True


@dataclass(frozen=True)
class DispatchPlan:
    assignments: tuple[ProposedAssignment, ...]
    unassigned: tuple[tuple[str,str], ...]
    workload_hours: tuple[tuple[str,Decimal], ...]
    conflicts: tuple[str, ...]


def crew_valid_skills(crew: Crew, at: datetime) -> frozenset[str]:
    at = as_utc(at)
    return frozenset(q.code for q in crew.qualifications if q.valid_from<=at<q.expires_at)


def eligible_crew(job: FieldJob, crew: Crew, shift: Shift) -> tuple[bool, tuple[str, ...]]:
    reasons = []
    if not crew.active:
        reasons.append('CREW_INACTIVE')
    if crew.crew_id!=shift.crew_id:
        reasons.append('CREW_SHIFT_MISMATCH')
    if len(crew.members)<job.min_staff:
        reasons.append('INSUFFICIENT_STAFF')
    if job.needs_vehicle_class!='none' and job.needs_vehicle_class!=crew.vehicle_class:
        reasons.append('VEHICLE_CLASS_MISMATCH')
    if not set(job.needed_qualifications).issubset(crew_valid_skills(crew,shift.starts)):
        reasons.append('MISSING_OR_EXPIRED_QUALIFICATION')
    if shift.off_duty_reason:
        reasons.append('CREW_OFF_DUTY')
    if shift.ends<=job.earliest or shift.starts>=job.latest_finish:
        reasons.append('SHIFT_OUTSIDE_JOB_WINDOW')
    if Decimal((shift.ends-shift.starts).total_seconds())/Decimal('3600')>crew.max_shift_hours:
        reasons.append('SHIFT_EXCEEDS_CREW_LIMIT')
    return not reasons,tuple(reasons)


def detect_shift_conflicts(shifts: Sequence[Shift]) -> tuple[str, ...]:
    unique_by(shifts,lambda s:s.shift_id)
    by_crew = defaultdict(list)
    for shift in shifts:
        by_crew[shift.crew_id].append(shift)
    conflicts = []
    for crew,rows in sorted(by_crew.items()):
        rows.sort(key=lambda row:(row.starts,row.shift_id))
        for first,second in zip(rows,rows[1:]):
            if second.starts<first.ends:
                conflicts.append(f'{crew}:{first.shift_id}:{second.shift_id}:OVERLAPPING_SHIFTS')
    return tuple(conflicts)


def detect_member_conflicts(crews: Sequence[Crew], shifts: Sequence[Shift]) -> tuple[str, ...]:
    by_id = {c.crew_id:c for c in unique_by(crews,lambda c:c.crew_id)}
    member_shifts = defaultdict(list)
    for shift in unique_by(shifts,lambda s:s.shift_id):
        if shift.crew_id not in by_id:
            raise DomainError('shift refers to unknown crew')
        for member in by_id[shift.crew_id].members:
            member_shifts[member].append(shift)
    conflicts = []
    for member,rows in sorted(member_shifts.items()):
        rows.sort(key=lambda x:(x.starts,x.shift_id))
        for first,second in zip(rows,rows[1:]):
            if second.starts<first.ends and first.crew_id!=second.crew_id:
                conflicts.append(f'{member}:DOUBLE_BOOKED:{first.shift_id}:{second.shift_id}')
    return tuple(conflicts)


def _first_open_slot(job: FieldJob, crew: Crew, shift: Shift,
                    occupied: Sequence[tuple[datetime,datetime]],
                    travel_allowance: timedelta) -> tuple[datetime,datetime] | None:
    # UTC and integer microseconds avoid float time arithmetic in slot fitting.
    length = timedelta(seconds=float(job.planned_hours*Decimal('3600')))
    earliest = max(job.earliest,shift.starts)
    last = min(job.latest_finish,shift.ends)
    for busy_start,busy_end in sorted(occupied):
        if busy_end<=earliest:
            continue
        if earliest+length<=last and earliest+length+travel_allowance<=busy_start:
            return earliest,earliest+length
        earliest = max(earliest,busy_end+travel_allowance)
    if earliest+length<=last:
        return earliest,earliest+length
    return None


def propose_dispatch(jobs: Sequence[FieldJob], crews: Sequence[Crew],
                    shifts: Sequence[Shift], *,
                    travel_minutes_by_zone: Mapping[tuple[str,str],int] | None = None,
                    max_jobs: int = 1000) -> DispatchPlan:
    """Greedy, deterministic advisory schedule with capacity and skills checks."""
    if not isinstance(max_jobs,int) or not 1<=max_jobs<=50000:
        raise DomainError('max_jobs out of range')
    jobs = unique_by(jobs,lambda j:j.job_id)
    crews = unique_by(crews,lambda c:c.crew_id)
    shifts = unique_by(shifts,lambda s:s.shift_id)
    crew_by_id = {crew.crew_id:crew for crew in crews}
    travel = travel_minutes_by_zone or {}
    conflicts = detect_shift_conflicts(shifts)+detect_member_conflicts(crews,shifts)
    if conflicts:
        return DispatchPlan((),tuple((job.job_id,'SHIFT_CONFLICT') for job in jobs),(),conflicts)
    if any(shift.crew_id not in crew_by_id for shift in shifts):
        raise DomainError('shift references unregistered crew')
    allocations: dict[str,list[tuple[datetime,datetime]]] = defaultdict(list)
    assigned = []
    missed = []
    sorted_jobs = sorted(jobs,key=lambda job:(-PRIORITY_WEIGHT[job.priority],
                                               job.earliest,job.received_at,job.job_id))
    for job in sorted_jobs[:max_jobs]:
        if job.public_safety_review_required:
            missed.append((job.job_id,'SAFETY_REVIEW_REQUIRED'))
            continue
        candidates = []
        for shift in shifts:
            crew = crew_by_id[shift.crew_id]
            ok,_ = eligible_crew(job,crew,shift)
            if not ok:
                continue
            distance_key = (crew.home_zone,job.zone_id)
            extra = travel.get(distance_key,0 if crew.home_zone==job.zone_id else None)
            if extra is None or not isinstance(extra,int) or not 0<=extra<=240:
                continue  # unknown transfer time must not be invented
            slot = _first_open_slot(job,crew,shift,allocations[shift.shift_id],
                                    timedelta(minutes=extra))
            if slot is None:
                continue
            candidates.append((slot[0],extra,crew.crew_id,shift.shift_id,slot))
        if not candidates:
            missed.append((job.job_id,'NO_ELIGIBLE_AVAILABLE_CREW'))
            continue
        _,extra,crew_id,shift_id,(start,finish) = min(candidates)
        assigned.append(ProposedAssignment(job.job_id,crew_id,shift_id,start,finish,
                                           tuple(sorted(set(job.needed_qualifications))),extra,
                                           'Suitable active, qualified shift with reported transfer allowance'))
        allocations[shift_id].append((start,finish))
    missed.extend((job.job_id,'MAX_JOBS_LIMIT') for job in sorted_jobs[max_jobs:])
    totals = defaultdict(lambda:Decimal('0'))
    for assignment in assigned:
        totals[assignment.crew_id] += Decimal(str((assignment.finishes-assignment.starts).total_seconds()))/Decimal('3600')
    return DispatchPlan(tuple(assigned),tuple(missed),tuple(sorted(totals.items())),())


def verify_dispatch_plan(plan: DispatchPlan, jobs: Sequence[FieldJob],
                         crews: Sequence[Crew], shifts: Sequence[Shift]) -> tuple[str, ...]:
    by_job = {job.job_id:job for job in jobs}
    by_crew = {crew.crew_id:crew for crew in crews}
    by_shift = {shift.shift_id:shift for shift in shifts}
    conflicts = []
    by_resource = defaultdict(list)
    for allocation in plan.assignments:
        job = by_job.get(allocation.job_id)
        crew = by_crew.get(allocation.crew_id)
        shift = by_shift.get(allocation.shift_id)
        if not job or not crew or not shift:
            conflicts.append(f'{allocation.job_id}:UNKNOWN_REFERENCE')
            continue
        if allocation.starts<shift.starts or allocation.finishes>shift.ends:
            conflicts.append(f'{job.job_id}:OUTSIDE_SHIFT')
        if not set(job.needed_qualifications).issubset(crew_valid_skills(crew,allocation.starts)):
            conflicts.append(f'{job.job_id}:INVALID_SKILLS')
        by_resource[allocation.shift_id].append(allocation)
    for shift_id,rows in by_resource.items():
        rows.sort(key=lambda item:(item.starts,item.job_id))
        for first,second in zip(rows,rows[1:]):
            if second.starts<first.finishes:
                conflicts.append(f'{shift_id}:OVERLAPPING_ASSIGNMENTS')
    return tuple(conflicts)


def dispatch_utilization(plan: DispatchPlan, shifts: Sequence[Shift]) -> tuple[dict, ...]:
    worked = dict(plan.workload_hours)
    shifts_by_crew = defaultdict(Decimal)
    for shift in unique_by(shifts,lambda s:s.shift_id):
        shifts_by_crew[shift.crew_id] += Decimal(str((shift.ends-shift.starts).total_seconds()))/Decimal('3600')
    rows = []
    for crew,hours in sorted(shifts_by_crew.items()):
        filled = worked.get(crew,Decimal('0'))
        if filled>hours:
            raise DomainError('allocated hours exceed available hours')
        rows.append({'crew_id':crew,'available_hours':hours,
                     'planned_hours':filled,'utilization':filled/hours if hours else None,
                     'not_authorized':'Proposed work requires dispatcher review'})
    return tuple(rows)
