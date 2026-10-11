"""Customer-service case state machine and statutory-clock preparation."""
from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import Enum
from .common import DomainError, as_utc, identifier

class CaseStatus(str, Enum):
    OPEN = 'open'
    TRIAGED = 'triaged'
    INVESTIGATING = 'investigating'
    WAITING_CUSTOMER = 'waiting_customer'
    RESOLVED = 'resolved'
    CLOSED = 'closed'
    REOPENED = 'reopened'

TRANSITIONS = {
    CaseStatus.OPEN: {CaseStatus.TRIAGED},
    CaseStatus.TRIAGED: {CaseStatus.INVESTIGATING, CaseStatus.WAITING_CUSTOMER},
    CaseStatus.INVESTIGATING: {CaseStatus.WAITING_CUSTOMER, CaseStatus.RESOLVED},
    CaseStatus.WAITING_CUSTOMER: {CaseStatus.INVESTIGATING},
    CaseStatus.RESOLVED: {CaseStatus.CLOSED, CaseStatus.REOPENED},
    CaseStatus.CLOSED: {CaseStatus.REOPENED},
    CaseStatus.REOPENED: {CaseStatus.INVESTIGATING},
}

@dataclass(frozen=True)
class CaseEvent:
    event_id: str
    actor: str
    timestamp: datetime
    from_status: CaseStatus
    to_status: CaseStatus
    explanation: str

@dataclass(frozen=True)
class CustomerCase:
    case_id: str
    customer_id: str
    kind: str
    priority: str
    created_at: datetime
    status: CaseStatus = CaseStatus.OPEN
    events: tuple[CaseEvent, ...] = ()

    def __post_init__(self):
        identifier(self.case_id, 'case_id')
        identifier(self.customer_id, 'customer_id')
        object.__setattr__(self, 'created_at', as_utc(self.created_at))
        if self.priority not in {'low', 'normal', 'high', 'urgent'}:
            raise DomainError('unsupported case priority')
        if self.kind not in {'billing', 'water_quality', 'supply', 'meter', 'payment', 'other'}:
            raise DomainError('unsupported case type')


def advance_case(case: CustomerCase, *, event_id: str, actor: str,
                 at: datetime, new_status: CaseStatus, explanation: str) -> CustomerCase:
    identifier(event_id, 'event_id')
    identifier(actor, 'actor')
    at = as_utc(at)
    if at < case.created_at or (case.events and at < case.events[-1].timestamp):
        raise DomainError('case event chronology invalid')
    if new_status not in TRANSITIONS[case.status]:
        raise DomainError(f'illegal transition: {case.status} to {new_status}')
    if not explanation.strip() or len(explanation) > 4000:
        raise DomainError('explanation is required and must be concise')
    if any(e.event_id == event_id for e in case.events):
        raise DomainError('duplicate event identifier')
    event = CaseEvent(event_id, actor, at, case.status, new_status, explanation.strip())
    return replace(case, status=new_status, events=case.events + (event,))


def case_elapsed(case: CustomerCase, at: datetime):
    at = as_utc(at)
    if at < case.created_at:
        raise DomainError('as-of precedes case creation')
    return at - case.created_at


def case_timeline(case: CustomerCase):
    return tuple((e.timestamp, e.actor, e.from_status.value, e.to_status.value)
                 for e in case.events)
