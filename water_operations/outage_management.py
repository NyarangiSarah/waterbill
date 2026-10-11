"""Water service outage planning, impact windows and restoration verification.

An outage plan is documentation for an authorized operations crew, not an
instruction to close valves. Network topology alone cannot establish pressure
or water quality. The package records those unresolved safety checks visibly.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from hashlib import sha256
from typing import Iterable, Mapping, Sequence

from .common import DomainError, as_utc, bounded_int, identifier, unique_by
from .network_graph import Network, NetworkSnapshot, Impact, unsupplied_impact


class OutageState(str, Enum):
    DRAFT = 'draft'
    APPROVED = 'approved'
    ANNOUNCED = 'announced'
    ACTIVE = 'active'
    PRESSURE_CHECK = 'pressure_check'
    QUALITY_CHECK = 'quality_check'
    RESTORED = 'restored'
    CANCELLED = 'cancelled'


TRANSITIONS = {
    OutageState.DRAFT: {OutageState.APPROVED, OutageState.CANCELLED},
    OutageState.APPROVED: {OutageState.ANNOUNCED, OutageState.CANCELLED},
    OutageState.ANNOUNCED: {OutageState.ACTIVE, OutageState.CANCELLED},
    OutageState.ACTIVE: {OutageState.PRESSURE_CHECK},
    OutageState.PRESSURE_CHECK: {OutageState.QUALITY_CHECK, OutageState.ACTIVE},
    OutageState.QUALITY_CHECK: {OutageState.RESTORED, OutageState.ACTIVE},
    OutageState.RESTORED: set(),
    OutageState.CANCELLED: set(),
}


@dataclass(frozen=True)
class OutageEvidence:
    event_id: str
    actor_id: str
    timestamp: datetime
    kind: str
    reference: str
    verified: bool = False

    def __post_init__(self):
        identifier(self.event_id, 'event_id')
        identifier(self.actor_id, 'actor_id')
        identifier(self.reference, 'reference')
        object.__setattr__(self, 'timestamp', as_utc(self.timestamp))
        if self.kind not in {'permit', 'notification', 'flow_isolated', 'crew_arrival',
                             'pressure_test', 'water_quality_clearance',
                             'restoration_confirmed', 'public_notice', 'incident_report'}:
            raise DomainError('unsupported outage evidence kind')


@dataclass(frozen=True)
class OutageTransition:
    transition_id: str
    at: datetime
    actor_id: str
    prior: OutageState
    next: OutageState
    reason: str

    def __post_init__(self):
        identifier(self.transition_id, 'transition_id')
        identifier(self.actor_id, 'actor_id')
        object.__setattr__(self, 'at', as_utc(self.at))
        if not self.reason.strip():
            raise DomainError('outage transition requires reason')


@dataclass(frozen=True)
class Outage:
    outage_id: str
    description: str
    zone_id: str
    created_by: str
    planned_start: datetime
    planned_end: datetime
    affected_link_ids: tuple[str, ...]
    emergency: bool = False
    state: OutageState = OutageState.DRAFT
    reviewer_id: str = ''
    transitions: tuple[OutageTransition, ...] = ()
    evidence: tuple[OutageEvidence, ...] = ()

    def __post_init__(self):
        for name in ('outage_id', 'zone_id', 'created_by'):
            identifier(getattr(self, name), name)
        if not self.description.strip():
            raise DomainError('outage needs a description')
        object.__setattr__(self, 'planned_start', as_utc(self.planned_start))
        object.__setattr__(self, 'planned_end', as_utc(self.planned_end))
        if self.planned_end <= self.planned_start:
            raise DomainError('outage end must be after start')
        if self.planned_end - self.planned_start > timedelta(days=31):
            raise DomainError('single outage cannot span more than 31 days')
        unique_by(self.affected_link_ids, lambda value: value)
        for link_id in self.affected_link_ids:
            identifier(link_id, 'affected_link_id')
        if not self.affected_link_ids:
            raise DomainError('outage must identify affected links')
        if self.reviewer_id:
            identifier(self.reviewer_id, 'reviewer_id')
        unique_by(self.transitions, lambda event: event.transition_id)
        unique_by(self.evidence, lambda evidence: evidence.event_id)


@dataclass(frozen=True)
class WindowCollision:
    first_outage_id: str
    second_outage_id: str
    overlap_from: datetime
    overlap_through: datetime
    common_zones: tuple[str, ...]
    common_links: tuple[str, ...]
    severity: str


@dataclass(frozen=True)
class PublicNotice:
    notice_id: str
    outage_id: str
    zone_id: str
    scheduled_at: datetime
    expected_start: datetime
    expected_end: datetime
    message: str
    audience: str
    requires_translation: bool


@dataclass(frozen=True)
class OutageAudit:
    outage_id: str
    approvals_complete: bool
    announced: bool
    pressure_cleared: bool
    water_quality_cleared: bool
    restoration_confirmed: bool
    open_findings: tuple[str, ...]


def evidence_of_kind(outage: Outage, kind: str) -> tuple[OutageEvidence, ...]:
    return tuple(e for e in outage.evidence if e.kind == kind)


def latest_verified(outage: Outage, kind: str) -> OutageEvidence | None:
    evidence = [e for e in outage.evidence if e.kind == kind and e.verified]
    return max(evidence, key=lambda x: (x.timestamp, x.event_id)) if evidence else None


def add_evidence(outage: Outage, record: OutageEvidence) -> Outage:
    if any(e.event_id == record.event_id for e in outage.evidence):
        raise DomainError('duplicate outage evidence event')
    if outage.state in {OutageState.CANCELLED, OutageState.RESTORED}:
        raise DomainError('completed outage is immutable')
    if record.timestamp < outage.planned_start - timedelta(days=31):
        raise DomainError('evidence predates acceptable outage window')
    return replace(outage, evidence=outage.evidence + (record,))


def advance(outage: Outage, *, transition_id: str, actor_id: str,
            at: datetime, next_state: OutageState, reason: str,
            reviewer_id: str = '') -> Outage:
    identifier(transition_id, 'transition_id')
    identifier(actor_id, 'actor_id')
    at = as_utc(at)
    if transition_id in {event.transition_id for event in outage.transitions}:
        raise DomainError('duplicate outage transition')
    if not isinstance(next_state, OutageState):
        try:
            next_state = OutageState(next_state)
        except (ValueError, TypeError) as exc:
            raise DomainError('invalid outage state') from exc
    if next_state not in TRANSITIONS[outage.state]:
        raise DomainError(f'cannot advance outage from {outage.state} to {next_state}')
    if outage.transitions and at < outage.transitions[-1].at:
        raise DomainError('out-of-order outage transition')
    if not isinstance(reason, str) or len(reason.strip()) < 6:
        raise DomainError('outage transition reason too short')
    effective_reviewer = outage.reviewer_id
    if next_state == OutageState.APPROVED:
        if not reviewer_id:
            raise DomainError('independent reviewer ID is required')
        identifier(reviewer_id, 'reviewer_id')
        if reviewer_id == outage.created_by or reviewer_id == actor_id and actor_id == outage.created_by:
            raise DomainError('outage creator cannot approve own outage')
        if actor_id != reviewer_id:
            raise DomainError('approval reviewer must be actual actor')
        effective_reviewer = reviewer_id
        if not latest_verified(outage, 'permit') and not outage.emergency:
            raise DomainError('planned outage approval requires verified permit')
    if next_state == OutageState.ANNOUNCED and not latest_verified(outage, 'public_notice'):
        raise DomainError('public notice evidence required before announcement')
    if next_state == OutageState.ACTIVE and outage.state == OutageState.ANNOUNCED:
        if at < outage.planned_start - timedelta(hours=24) and not outage.emergency:
            raise DomainError('planned outage cannot start more than 24h early')
    if next_state == OutageState.PRESSURE_CHECK and not latest_verified(outage, 'flow_isolated'):
        raise DomainError('flow isolation evidence required')
    if next_state == OutageState.QUALITY_CHECK and not latest_verified(outage, 'pressure_test'):
        raise DomainError('verified pressure test required')
    if next_state == OutageState.RESTORED:
        if not latest_verified(outage, 'water_quality_clearance'):
            raise DomainError('independent water-quality clearance required')
        if not latest_verified(outage, 'restoration_confirmed'):
            raise DomainError('restoration confirmation required')
        if any(e.actor_id == outage.created_by for e in evidence_of_kind(outage, 'water_quality_clearance')
               if e.verified):
            raise DomainError('outage creator cannot attest quality clearance')
    event = OutageTransition(transition_id, at, actor_id, outage.state, next_state, reason)
    return replace(outage, state=next_state, reviewer_id=effective_reviewer,
                   transitions=outage.transitions + (event,))


def impact_of_outage(network: Network, outage: Outage,
                     snapshot: NetworkSnapshot = NetworkSnapshot()) -> Impact:
    known = {link.link_id for link in network.links}
    if set(outage.affected_link_ids) - known:
        raise DomainError('outage includes network link not registered')
    after = replace(snapshot, failed_links=snapshot.failed_links | set(outage.affected_link_ids))
    return unsupplied_impact(network, after)


def find_outage_collisions(outages: Sequence[Outage], *,
                           include_cancelled: bool = False) -> tuple[WindowCollision, ...]:
    unique = unique_by(outages, lambda x: x.outage_id)
    ordered = sorted(unique, key=lambda item: (item.planned_start, item.outage_id))
    conflicts = []
    for idx, first in enumerate(ordered):
        if first.state == OutageState.CANCELLED and not include_cancelled:
            continue
        for second in ordered[idx + 1:]:
            if second.planned_start >= first.planned_end:
                break
            if second.state == OutageState.CANCELLED and not include_cancelled:
                continue
            overlap_start = max(first.planned_start, second.planned_start)
            overlap_end = min(first.planned_end, second.planned_end)
            links = tuple(sorted(set(first.affected_link_ids) & set(second.affected_link_ids)))
            zones = tuple(sorted({first.zone_id} & {second.zone_id})) if first.zone_id == second.zone_id else ()
            if links or zones:
                conflicts.append(WindowCollision(first.outage_id, second.outage_id,
                                                 overlap_start, overlap_end, zones,
                                                 links, 'critical' if links else 'warning'))
    return tuple(conflicts)


def build_notice(outage: Outage, *, lead_hours: int, audience: str,
                 language: str = 'en', buffer_hours: int = 0) -> PublicNotice:
    bounded_int(lead_hours, field='lead_hours', low=1, high=168)
    bounded_int(buffer_hours, field='buffer_hours', low=0, high=72)
    identifier(audience, 'audience')
    identifier(language, 'language')
    if outage.state not in {OutageState.APPROVED, OutageState.ANNOUNCED}:
        raise DomainError('only approved outages can be advertised')
    scheduled = outage.planned_start - timedelta(hours=lead_hours)
    display_end = outage.planned_end + timedelta(hours=buffer_hours)
    message = (f'Planned water interruption in zone {outage.zone_id} from '
               f'{outage.planned_start.isoformat()} to {display_end.isoformat()}. '
               'Supply restoration is subject to safety and water-quality verification.')
    digest = sha256(f'{outage.outage_id}|{audience}|{language}|{scheduled.isoformat()}'.encode()).hexdigest()[:20]
    return PublicNotice(f'N-{digest}', outage.outage_id, outage.zone_id,
                        scheduled, outage.planned_start, display_end,
                        message, audience, language != 'en')


def outage_audit(outage: Outage) -> OutageAudit:
    findings = []
    announced = bool(latest_verified(outage, 'public_notice'))
    permit = bool(latest_verified(outage, 'permit')) or outage.emergency
    pressure = bool(latest_verified(outage, 'pressure_test'))
    quality = bool(latest_verified(outage, 'water_quality_clearance'))
    restored = bool(latest_verified(outage, 'restoration_confirmed'))
    if not permit:
        findings.append('MISSING_PERMIT')
    if not outage.reviewer_id:
        findings.append('MISSING_INDEPENDENT_APPROVAL')
    if not announced:
        findings.append('NO_VERIFIED_PUBLIC_NOTICE')
    if outage.state in {OutageState.QUALITY_CHECK, OutageState.RESTORED} and not pressure:
        findings.append('PRESSURE_TEST_NOT_VERIFIED')
    if outage.state == OutageState.RESTORED:
        if not quality:
            findings.append('QUALITY_CLEARANCE_NOT_VERIFIED')
        if not restored:
            findings.append('RESTORATION_CONFIRMATION_MISSING')
    return OutageAudit(outage.outage_id, bool(permit and outage.reviewer_id),
                       announced, pressure, quality, restored, tuple(findings))


def restoration_kpis(outages: Iterable[Outage], period_start: datetime,
                     period_end: datetime) -> dict:
    period_start, period_end = as_utc(period_start), as_utc(period_end)
    if period_end <= period_start:
        raise DomainError('inverted outage report period')
    selected = [event for event in unique_by(outages, lambda x: x.outage_id)
                if event.planned_start < period_end and event.planned_end > period_start]
    total = sum((event.planned_end - event.planned_start for event in selected), timedelta())
    restored = [event for event in selected if event.state == OutageState.RESTORED]
    exceptions = {event.outage_id: outage_audit(event).open_findings for event in selected
                  if outage_audit(event).open_findings}
    return {'outages': len(selected), 'restored': len(restored),
            'unresolved': len(selected) - len(restored),
            'planned_outage_hours': Decimal(total.total_seconds()) / Decimal('3600'),
            'emergencies': sum(event.emergency for event in selected),
            'audit_findings': exceptions}
