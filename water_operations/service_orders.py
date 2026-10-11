"""Field work orders: safe scheduling, evidence and approval rules."""
from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from enum import Enum
from .common import DomainError, identifier, as_utc, money

class JobState(str, Enum):
    REQUESTED = 'requested'
    APPROVED = 'approved'
    SCHEDULED = 'scheduled'
    IN_PROGRESS = 'in_progress'
    SUBMITTED = 'submitted'
    VERIFIED = 'verified'
    CANCELLED = 'cancelled'
    RETURNED = 'returned'

MOVES = {
    JobState.REQUESTED: {JobState.APPROVED, JobState.CANCELLED},
    JobState.APPROVED: {JobState.SCHEDULED, JobState.CANCELLED},
    JobState.SCHEDULED: {JobState.IN_PROGRESS, JobState.CANCELLED},
    JobState.IN_PROGRESS: {JobState.SUBMITTED, JobState.CANCELLED},
    JobState.SUBMITTED: {JobState.VERIFIED, JobState.RETURNED},
    JobState.RETURNED: {JobState.IN_PROGRESS, JobState.CANCELLED},
    JobState.VERIFIED: set(),
    JobState.CANCELLED: set(),
}

@dataclass(frozen=True)
class JobEvidence:
    evidence_id: str
    kind: str
    value: str
    captured_at: datetime
    supplied_by: str

    def __post_init__(self):
        identifier(self.evidence_id)
        identifier(self.supplied_by)
        object.__setattr__(self, 'captured_at', as_utc(self.captured_at))
        if self.kind not in {'photo_digest', 'meter_serial', 'gps_reference', 'note', 'receipt_reference'}:
            raise DomainError('unknown evidence kind')
        if not self.value or len(self.value) > 2048:
            raise DomainError('invalid evidence value')

@dataclass(frozen=True)
class WorkEvent:
    event_id: str
    actor: str
    at: datetime
    from_state: JobState
    to_state: JobState
    reason: str

@dataclass(frozen=True)
class WorkOrder:
    job_id: str
    account_id: str
    job_type: str
    requested_by: str
    state: JobState = JobState.REQUESTED
    assigned_to: str | None = None
    estimate: Decimal = Decimal('0')
    evidence: tuple[JobEvidence, ...] = ()
    events: tuple[WorkEvent, ...] = ()

    def __post_init__(self):
        identifier(self.job_id)
        identifier(self.account_id)
        identifier(self.requested_by)
        if self.job_type not in {'install', 'replace', 'repair', 'disconnect', 'reconnect',
                                 'leak_investigation', 'sampling', 'inspection'}:
            raise DomainError('unsupported job type')
        object.__setattr__(self, 'estimate', money(self.estimate))


def assign(order: WorkOrder, technician: str) -> WorkOrder:
    identifier(technician, 'technician')
    if order.state not in {JobState.APPROVED, JobState.SCHEDULED}:
        raise DomainError('job is not approved for assignment')
    return replace(order, assigned_to=technician)


def add_evidence(order: WorkOrder, evidence: JobEvidence) -> WorkOrder:
    if order.state not in {JobState.IN_PROGRESS, JobState.RETURNED}:
        raise DomainError('field evidence only accepted during work')
    if order.assigned_to != evidence.supplied_by:
        raise DomainError('evidence must come from assigned technician')
    if any(item.evidence_id == evidence.evidence_id for item in order.evidence):
        raise DomainError('duplicate evidence identifier')
    return replace(order, evidence=order.evidence + (evidence,))


def move(order: WorkOrder, *, event_id: str, actor: str, at: datetime,
         to_state: JobState, reason: str) -> WorkOrder:
    identifier(event_id)
    identifier(actor)
    at = as_utc(at)
    if to_state not in MOVES[order.state]:
        raise DomainError('invalid work order transition')
    if not reason.strip():
        raise DomainError('work order event requires a reason')
    if order.events and at < order.events[-1].at:
        raise DomainError('work order events must be chronological')
    if any(e.event_id == event_id for e in order.events):
        raise DomainError('duplicate work order event')
    if to_state == JobState.IN_PROGRESS:
        if not order.assigned_to or actor != order.assigned_to:
            raise DomainError('assigned technician must start work')
    if to_state == JobState.SUBMITTED:
        if actor != order.assigned_to:
            raise DomainError('only assigned technician may submit')
        if not order.evidence:
            raise DomainError('completion evidence required')
    if to_state == JobState.VERIFIED:
        if actor == order.assigned_to or actor == order.requested_by:
            raise DomainError('verification must be independent')
    record = WorkEvent(event_id, actor, at, order.state, to_state, reason.strip())
    return replace(order, state=to_state, events=order.events + (record,))


def order_audit(order: WorkOrder) -> tuple[str, ...]:
    problems = []
    if order.state in {JobState.IN_PROGRESS, JobState.SUBMITTED, JobState.VERIFIED}:
        if not order.assigned_to:
            problems.append('MISSING_TECHNICIAN')
    if order.state in {JobState.SUBMITTED, JobState.VERIFIED} and not order.evidence:
        problems.append('MISSING_EVIDENCE')
    if order.events and order.events[-1].to_state != order.state:
        problems.append('EVENT_STATE_MISMATCH')
    for first, second in zip(order.events, order.events[1:]):
        if first.to_state != second.from_state:
            problems.append('BROKEN_EVENT_CHAIN')
            break
        if first.at > second.at:
            problems.append('NONMONOTONIC_EVENT_TIME')
            break
    return tuple(problems)
