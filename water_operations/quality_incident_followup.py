"""Water-quality incident evidence review and corrective-action follow-up.

Health decisions, drinking-water notices and regulatory declarations must be
made by competent authorized professionals, not by this offline workflow.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, as_utc, identifier, unique_by


class QualityIncidentState(str, Enum):
    REPORTED = 'reported'
    VERIFYING = 'verifying'
    OPEN = 'open'
    MITIGATING = 'mitigating'
    EVIDENCE_REVIEW = 'evidence_review'
    CLOSED = 'closed'
    REJECTED = 'rejected'


@dataclass(frozen=True)
class QualityIncident:
    incident_id: str
    zone_id: str
    opened_at: datetime
    reported_by: str
    sample_refs: tuple[str, ...]
    suspected_issue: str
    public_contact_ref: str
    state: QualityIncidentState = QualityIncidentState.REPORTED
    assigned_reviewer: str = ''
    closure_verifier: str = ''
    last_event_at: datetime | None = None

    def __post_init__(self):
        for name in ('incident_id', 'zone_id', 'reported_by', 'public_contact_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'opened_at', as_utc(self.opened_at))
        object.__setattr__(self, 'state', QualityIncidentState(self.state))
        if not self.suspected_issue.strip():
            raise DomainError('quality incident requires description')
        if len(set(self.sample_refs)) != len(self.sample_refs):
            raise DomainError('duplicate quality sample references')
        for sample_ref in self.sample_refs:
            identifier(sample_ref, 'sample_ref')
        if self.last_event_at:
            object.__setattr__(self, 'last_event_at', as_utc(self.last_event_at))


@dataclass(frozen=True)
class QualityAction:
    event_id: str
    incident_id: str
    occurred_at: datetime
    actor_id: str
    action: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('event_id', 'incident_id', 'actor_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'occurred_at', as_utc(self.occurred_at))
        if self.action not in {'assign', 'verify_samples', 'reject_evidence',
                               'begin_mitigation', 'submit_evidence', 'close', 'reopen'}:
            raise DomainError('unsupported quality incident action')


QUALITY_STATES = {
    (QualityIncidentState.REPORTED, 'assign'): QualityIncidentState.VERIFYING,
    (QualityIncidentState.VERIFYING, 'verify_samples'): QualityIncidentState.OPEN,
    (QualityIncidentState.VERIFYING, 'reject_evidence'): QualityIncidentState.REJECTED,
    (QualityIncidentState.OPEN, 'begin_mitigation'): QualityIncidentState.MITIGATING,
    (QualityIncidentState.MITIGATING, 'submit_evidence'): QualityIncidentState.EVIDENCE_REVIEW,
    (QualityIncidentState.EVIDENCE_REVIEW, 'close'): QualityIncidentState.CLOSED,
    (QualityIncidentState.EVIDENCE_REVIEW, 'reopen'): QualityIncidentState.MITIGATING,
    (QualityIncidentState.CLOSED, 'reopen'): QualityIncidentState.VERIFYING,
}


def advance_quality_incident(incident: QualityIncident, event: QualityAction,
                             history: Iterable[QualityAction] = ()) -> QualityIncident:
    if event.incident_id != incident.incident_id:
        raise DomainError('incident ID mismatch')
    if any(e.event_id == event.event_id for e in history):
        raise DomainError('duplicate incident action')
    if event.occurred_at < (incident.last_event_at or incident.opened_at):
        raise DomainError('quality incident event out of order')
    new_state = QUALITY_STATES.get((incident.state, event.action))
    if new_state is None:
        raise DomainError('illegal quality incident transition')
    changes = {'state': new_state, 'last_event_at': event.occurred_at}
    if event.action == 'assign':
        if event.actor_id == incident.reported_by:
            raise DomainError('quality incident reviewer must differ from reporter')
        changes['assigned_reviewer'] = event.actor_id
    if event.action == 'verify_samples' and event.actor_id != incident.assigned_reviewer:
        raise DomainError('unassigned reviewer cannot verify samples')
    if event.action == 'close':
        if event.actor_id in {incident.reported_by, incident.assigned_reviewer}:
            raise DomainError('quality incident close requires independent evidence verifier')
        changes['closure_verifier'] = event.actor_id
    if event.action == 'reopen':
        changes['closure_verifier'] = ''
    return replace(incident, **changes)


@dataclass(frozen=True)
class CorrectiveAction:
    action_id: str
    incident_id: str
    action_category: str
    owner_id: str
    due_on: date
    created_on: date
    evidence_ref: str
    state: str = 'open'
    completed_on: date | None = None
    verifier_id: str = ''

    def __post_init__(self):
        for name in ('action_id', 'incident_id', 'action_category', 'owner_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'due_on', as_date(self.due_on))
        object.__setattr__(self, 'created_on', as_date(self.created_on))
        if self.due_on < self.created_on:
            raise DomainError('quality action due before creation')
        if self.state not in {'open', 'in_progress', 'submitted', 'verified', 'cancelled'}:
            raise DomainError('unsupported quality action state')
        if self.completed_on:
            object.__setattr__(self, 'completed_on', as_date(self.completed_on))
            if self.completed_on < self.created_on:
                raise DomainError('action completion predates creation')
        if self.state == 'verified':
            if not self.completed_on or not self.verifier_id or self.verifier_id == self.owner_id:
                raise DomainError('verified action requires independent completion evidence')


@dataclass(frozen=True)
class SamplingCheckpoint:
    checkpoint_id: str
    incident_id: str
    sample_id: str
    collected_on: date
    laboratory_status: str
    reviewed_by: str
    evidence_ref: str
    applies_to_zone: str

    def __post_init__(self):
        for name in ('checkpoint_id', 'incident_id', 'sample_id', 'reviewed_by',
                     'evidence_ref', 'applies_to_zone'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'collected_on', as_date(self.collected_on))
        if self.laboratory_status not in {'awaiting', 'valid', 'invalid', 'retest_required'}:
            raise DomainError('unsupported checkpoint lab evidence status')


@dataclass(frozen=True)
class FollowupAssessment:
    incident_id: str
    corrective_actions: int
    verified_actions: int
    overdue_actions: tuple[str, ...]
    supporting_samples: int
    invalid_samples: int
    can_propose_closure: bool
    reasons: tuple[str, ...]


def assess_quality_followup(incident: QualityIncident,
                            actions: Iterable[CorrectiveAction],
                            checkpoints: Iterable[SamplingCheckpoint],
                            *, as_of: date, min_valid_samples: int = 2) -> FollowupAssessment:
    as_of = as_date(as_of)
    if not 1 <= min_valid_samples <= 1000:
        raise DomainError('invalid sample evidence requirement')
    actions = unique_by(actions, lambda a: a.action_id)
    checkpoints = unique_by(checkpoints, lambda c: c.checkpoint_id)
    if any(a.incident_id != incident.incident_id for a in actions):
        raise DomainError('unrelated corrective action')
    if any(c.incident_id != incident.incident_id or c.applies_to_zone != incident.zone_id
           for c in checkpoints):
        raise DomainError('unrelated sample checkpoint')
    overdue = tuple(sorted(a.action_id for a in actions
                           if a.state not in {'verified', 'cancelled'} and a.due_on < as_of))
    verified = sum(a.state == 'verified' for a in actions)
    valid_samples = [c for c in checkpoints if c.laboratory_status == 'valid' and c.collected_on <= as_of]
    invalid_samples = sum(c.laboratory_status in {'invalid', 'retest_required'} for c in checkpoints)
    reasons = []
    if incident.state != QualityIncidentState.EVIDENCE_REVIEW:
        reasons.append('INCIDENT_NOT_AT_INDEPENDENT_REVIEW_STAGE')
    if not actions or verified != len(actions):
        reasons.append('CORRECTIVE_ACTIONS_NOT_ALL_VERIFIED')
    if overdue:
        reasons.append('OVERDUE_CORRECTIVE_ACTION')
    if len({c.sample_id for c in valid_samples}) < min_valid_samples:
        reasons.append('INSUFFICIENT_VALID_SAMPLE_EVIDENCE')
    if invalid_samples:
        reasons.append('UNRESOLVED_INVALID_LAB_CHECKPOINTS')
    if not incident.assigned_reviewer:
        reasons.append('MISSING_ASSIGNED_REVIEWER')
    return FollowupAssessment(incident.incident_id, len(actions), verified, overdue,
                              len(valid_samples), invalid_samples, not reasons, tuple(reasons))


def quality_incident_dashboard(incidents: Iterable[QualityIncident],
                               assessments: Iterable[FollowupAssessment]) -> dict[str, object]:
    incidents = unique_by(incidents, lambda i: i.incident_id)
    assessments = unique_by(assessments, lambda a: a.incident_id)
    by_id = {i.incident_id: i for i in incidents}
    if any(a.incident_id not in by_id for a in assessments):
        raise DomainError('assessment for unknown quality incident')
    by_state = defaultdict(int)
    for incident in incidents:
        by_state[incident.state.value] += 1
    return {'incidents': len(incidents), 'states': dict(sorted(by_state.items())),
            'review_ready': sum(a.can_propose_closure for a in assessments),
            'cases_with_overdue_followup': sum(bool(a.overdue_actions) for a in assessments),
            'not_assessed': tuple(sorted(set(by_id) - {a.incident_id for a in assessments}))}
