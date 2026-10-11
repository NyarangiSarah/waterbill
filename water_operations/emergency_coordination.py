"""Incident command evidence, resource availability and mutual-aid requests.

This module coordinates review and escalation, not incident-response orders,
medical guidance, water safety clearance or dispatch to emergency services.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_utc, decimal_number, identifier, unique_by


class IncidentLevel(str, Enum):
    WATCH = 'watch'
    LOCAL = 'local'
    MAJOR = 'major'
    CRITICAL = 'critical'


class CommandState(str, Enum):
    OPEN = 'open'
    STABILIZING = 'stabilizing'
    RECOVERY = 'recovery'
    REVIEW = 'review'
    CLOSED = 'closed'


@dataclass(frozen=True)
class OperationalIncident:
    incident_id: str
    zone_id: str
    category: str
    opened_at: datetime
    reported_by: str
    commander_id: str
    severity: IncidentLevel
    state: CommandState = CommandState.OPEN
    closure_verified_by: str = ''
    last_event_at: datetime | None = None

    def __post_init__(self):
        for name in ('incident_id', 'zone_id', 'category', 'reported_by', 'commander_id'):
            identifier(getattr(self, name), name)
        if self.reported_by == self.commander_id:
            raise DomainError('incident reporter and commander must differ')
        object.__setattr__(self, 'opened_at', as_utc(self.opened_at))
        object.__setattr__(self, 'severity', IncidentLevel(self.severity))
        object.__setattr__(self, 'state', CommandState(self.state))
        if self.last_event_at:
            object.__setattr__(self, 'last_event_at', as_utc(self.last_event_at))


@dataclass(frozen=True)
class IncidentAction:
    action_id: str
    incident_id: str
    occurred_at: datetime
    actor_id: str
    action: str
    evidence_ref: str
    notes_category: str

    def __post_init__(self):
        for name in ('action_id', 'incident_id', 'actor_id', 'evidence_ref', 'notes_category'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'occurred_at', as_utc(self.occurred_at))
        if self.action not in {'stabilize', 'begin_recovery', 'submit_for_review',
                               'verify_close', 'reopen', 'escalate'}:
            raise DomainError('unsupported emergency command event')


def advance_incident(incident: OperationalIncident, action: IncidentAction,
                     previous_actions: Iterable[IncidentAction] = ()) -> OperationalIncident:
    if action.incident_id != incident.incident_id:
        raise DomainError('event references another incident')
    if any(e.action_id == action.action_id for e in previous_actions):
        raise DomainError('duplicate incident command action')
    if action.occurred_at < (incident.last_event_at or incident.opened_at):
        raise DomainError('incident action predates previous event')
    transitions = {
        (CommandState.OPEN, 'stabilize'): CommandState.STABILIZING,
        (CommandState.STABILIZING, 'begin_recovery'): CommandState.RECOVERY,
        (CommandState.RECOVERY, 'submit_for_review'): CommandState.REVIEW,
        (CommandState.REVIEW, 'verify_close'): CommandState.CLOSED,
        (CommandState.REVIEW, 'reopen'): CommandState.STABILIZING,
        (CommandState.CLOSED, 'reopen'): CommandState.STABILIZING,
    }
    if action.action == 'escalate':
        if action.actor_id != incident.commander_id:
            raise DomainError('incident escalation must be approved by commander')
        next_level = {IncidentLevel.WATCH: IncidentLevel.LOCAL,
                      IncidentLevel.LOCAL: IncidentLevel.MAJOR,
                      IncidentLevel.MAJOR: IncidentLevel.CRITICAL}.get(incident.severity)
        if next_level is None:
            raise DomainError('incident is already at configured critical level')
        return replace(incident, severity=next_level, last_event_at=action.occurred_at)
    next_state = transitions.get((incident.state, action.action))
    if next_state is None:
        raise DomainError('invalid incident state transition')
    if action.action == 'verify_close':
        if action.actor_id in {incident.commander_id, incident.reported_by}:
            raise DomainError('incident closure requires independent reviewer')
        return replace(incident, state=next_state,
                       closure_verified_by=action.actor_id, last_event_at=action.occurred_at)
    if action.action != 'reopen' and action.actor_id != incident.commander_id:
        raise DomainError('only incident commander may make intermediate state changes')
    return replace(incident, state=next_state,
                   closure_verified_by='' if action.action == 'reopen' else incident.closure_verified_by,
                   last_event_at=action.occurred_at)


@dataclass(frozen=True)
class IncidentResource:
    resource_id: str
    kind: str
    owner_branch: str
    quantity_available: Decimal
    unit: str
    verified_at: datetime
    review_expires_at: datetime
    requires_operator_skill: str = ''

    def __post_init__(self):
        for name in ('resource_id', 'kind', 'owner_branch', 'unit'):
            identifier(getattr(self, name), name)
        for field in ('verified_at', 'review_expires_at'):
            object.__setattr__(self, field, as_utc(getattr(self, field)))
        if self.review_expires_at <= self.verified_at:
            raise DomainError('resource verification validity must be positive')
        object.__setattr__(self, 'quantity_available', decimal_number(self.quantity_available,
                                                field='quantity_available'))
        if self.requires_operator_skill:
            identifier(self.requires_operator_skill, 'requires_operator_skill')


@dataclass(frozen=True)
class ResourceRequest:
    request_id: str
    incident_id: str
    kind: str
    quantity_required: Decimal
    unit: str
    required_by: datetime
    requested_by: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('request_id', 'incident_id', 'kind', 'unit', 'requested_by', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'quantity_required', decimal_number(self.quantity_required,
                                                field='quantity_required'))
        object.__setattr__(self, 'required_by', as_utc(self.required_by))
        if self.quantity_required <= 0:
            raise DomainError('incident resource request must be positive')


@dataclass(frozen=True)
class AllocationProposal:
    request_id: str
    proposed: tuple[tuple[str, Decimal], ...]
    missing_quantity: Decimal
    requires_external_support: bool
    warnings: tuple[str, ...]


def propose_incident_resources(requests: Iterable[ResourceRequest],
                               resources: Iterable[IncidentResource],
                               *, as_of: datetime,
                               operator_skills: Iterable[str] = ()) -> tuple[AllocationProposal, ...]:
    as_of = as_utc(as_of)
    requests = unique_by(requests, lambda x: x.request_id)
    resources = unique_by(resources, lambda x: x.resource_id)
    operator_skills = set(operator_skills)
    available = {r.resource_id: r.quantity_available for r in resources}
    results = []
    for request in sorted(requests, key=lambda r: (r.required_by, r.request_id)):
        remaining = request.quantity_required
        picks = []
        warnings = []
        if request.required_by < as_of:
            warnings.append('RESOURCE_REQUIREMENT_PAST_DUE')
        for res in sorted(resources, key=lambda r: (r.owner_branch, r.resource_id)):
            if res.kind != request.kind or res.unit != request.unit:
                continue
            if not res.verified_at <= as_of <= res.review_expires_at:
                warnings.append('RESOURCE_STALE_OR_NOT_YET_VERIFIED')
                continue
            if res.requires_operator_skill and res.requires_operator_skill not in operator_skills:
                warnings.append('MISSING_RESOURCE_OPERATOR_QUALIFICATION')
                continue
            qty = min(available[res.resource_id], remaining)
            if qty <= 0:
                continue
            picks.append((res.resource_id, qty))
            available[res.resource_id] -= qty
            remaining -= qty
            if remaining <= 0:
                break
        results.append(AllocationProposal(request.request_id, tuple(picks), remaining,
                                          remaining > 0, tuple(sorted(set(warnings)))))
    return tuple(results)


@dataclass(frozen=True)
class ImpactReport:
    incident_id: str
    customers_affected: int
    critical_sites_affected: int
    hospitals_flagged: bool
    observed_start: datetime
    expected_restoration: datetime | None
    data_confidence: str
    evidence_ref: str

    def __post_init__(self):
        identifier(self.incident_id, 'incident_id')
        identifier(self.evidence_ref, 'evidence_ref')
        for field in ('customers_affected', 'critical_sites_affected'):
            value = getattr(self, field)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise DomainError('impact population must be nonnegative integer')
        object.__setattr__(self, 'observed_start', as_utc(self.observed_start))
        if self.expected_restoration is not None:
            object.__setattr__(self, 'expected_restoration', as_utc(self.expected_restoration))
            if self.expected_restoration < self.observed_start:
                raise DomainError('expected restoration predates observed incident')
        if self.data_confidence not in {'verified', 'approximate', 'unknown'}:
            raise DomainError('impact confidence must be explicit')


@dataclass(frozen=True)
class IncidentBrief:
    incident_id: str
    severity: str
    state: str
    affected_customers: int | None
    critical_sites: int | None
    current_duration_hours: Decimal
    outstanding_resource_requests: tuple[str, ...]
    required_escalations: tuple[str, ...]


def incident_brief(incident: OperationalIncident, impact: ImpactReport | None,
                   resource_proposals: Sequence[AllocationProposal],
                   *, as_of: datetime) -> IncidentBrief:
    as_of = as_utc(as_of)
    if as_of < incident.opened_at:
        raise DomainError('incident briefing date predates opening')
    if impact is not None and impact.incident_id != incident.incident_id:
        raise DomainError('incident impact belongs to different event')
    warnings = []
    if impact is None or impact.data_confidence != 'verified':
        warnings.append('IMPACT_NUMBERS_NEED_VALIDATION')
    if impact is not None and impact.hospitals_flagged:
        warnings.append('CRITICAL_HEALTH_FACILITY_REVIEW')
    missing = tuple(p.request_id for p in resource_proposals if p.missing_quantity > 0)
    if missing:
        warnings.append('UNFILLED_RESOURCE_REQUESTS')
    if incident.severity == IncidentLevel.CRITICAL:
        warnings.append('CRITICAL_ESCALATION_POLICY_REVIEW')
    duration = Decimal(str((as_of - incident.opened_at).total_seconds() / 3600))
    return IncidentBrief(incident.incident_id, incident.severity.value, incident.state.value,
                         impact.customers_affected if impact else None,
                         impact.critical_sites_affected if impact else None,
                         duration, missing, tuple(warnings))


def incident_portfolio(incidents: Iterable[OperationalIncident]) -> dict[str, object]:
    incidents = unique_by(incidents, lambda x: x.incident_id)
    levels = defaultdict(int)
    states = defaultdict(int)
    for incident in incidents:
        levels[incident.severity.value] += 1
        states[incident.state.value] += 1
    return {'total': len(incidents), 'severity': dict(sorted(levels.items())),
            'states': dict(sorted(states.items())),
            'unclosed': tuple(sorted(i.incident_id for i in incidents
                                     if i.state != CommandState.CLOSED))}
