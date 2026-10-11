"""New water-connection intake, field approvals and independent commissioning.

This domain models proposed connections and does not create a customer,
open a valve, or assess a legally binding connection fee.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, as_utc, decimal_number, identifier, money, unique_by


class ApplicationState(str, Enum):
    RECEIVED = 'received'
    DOCUMENT_CHECK = 'document_check'
    SURVEY_PENDING = 'survey_pending'
    TECHNICAL_REVIEW = 'technical_review'
    QUOTED = 'quoted'
    ACCEPTED = 'accepted'
    WORK_SCHEDULED = 'work_scheduled'
    INSTALLED = 'installed'
    COMMISSIONED = 'commissioned'
    REJECTED = 'rejected'
    CANCELLED = 'cancelled'


@dataclass(frozen=True)
class ConnectionApplication:
    application_id: str
    applicant_ref: str
    parcel_ref: str
    zone_id: str
    received_at: datetime
    requested_meter_size_mm: int
    estimated_peak_lps: Decimal
    application_type: str
    document_refs: tuple[str, ...]
    state: ApplicationState = ApplicationState.RECEIVED
    assigned_surveyor: str = ''
    technical_reviewer: str = ''
    commercial_approver: str = ''
    installer_id: str = ''
    commissioning_verifier: str = ''
    decision_evidence: str = ''
    last_action_at: datetime | None = None

    def __post_init__(self):
        for name in ('application_id', 'applicant_ref', 'parcel_ref', 'zone_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'received_at', as_utc(self.received_at))
        object.__setattr__(self, 'state', ApplicationState(self.state))
        if self.application_type not in {'domestic', 'commercial', 'institutional', 'fire_service'}:
            raise DomainError('unsupported new-connection application type')
        if not 10 <= self.requested_meter_size_mm <= 500:
            raise DomainError('meter diameter outside supported range')
        object.__setattr__(self, 'estimated_peak_lps', decimal_number(self.estimated_peak_lps, field='estimated_peak_lps'))
        if self.estimated_peak_lps <= 0:
            raise DomainError('positive design demand required')
        if len(self.document_refs) != len(set(self.document_refs)):
            raise DomainError('duplicate applicant evidence')
        for reference in self.document_refs:
            identifier(reference, 'document_ref')
        if self.last_action_at is not None:
            object.__setattr__(self, 'last_action_at', as_utc(self.last_action_at))


@dataclass(frozen=True)
class ConnectionEvent:
    event_id: str
    application_id: str
    occurred_at: datetime
    actor_id: str
    action: str
    evidence_ref: str
    assigned_to: str = ''

    def __post_init__(self):
        for name in ('event_id', 'application_id', 'actor_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'occurred_at', as_utc(self.occurred_at))
        if self.action not in {'check_documents', 'assign_survey', 'submit_survey',
                               'approve_technical', 'issue_quote', 'accept_quote',
                               'schedule_installation', 'record_installation',
                               'commission', 'reject', 'cancel'}:
            raise DomainError('unsupported connection review action')
        if self.assigned_to:
            identifier(self.assigned_to, 'assigned_to')


WORKFLOW = {
    ApplicationState.RECEIVED: {'check_documents': ApplicationState.DOCUMENT_CHECK},
    ApplicationState.DOCUMENT_CHECK: {'assign_survey': ApplicationState.SURVEY_PENDING},
    ApplicationState.SURVEY_PENDING: {'submit_survey': ApplicationState.TECHNICAL_REVIEW},
    ApplicationState.TECHNICAL_REVIEW: {'approve_technical': ApplicationState.QUOTED},
    ApplicationState.QUOTED: {'issue_quote': ApplicationState.QUOTED,
                              'accept_quote': ApplicationState.ACCEPTED},
    ApplicationState.ACCEPTED: {'schedule_installation': ApplicationState.WORK_SCHEDULED},
    ApplicationState.WORK_SCHEDULED: {'record_installation': ApplicationState.INSTALLED},
    ApplicationState.INSTALLED: {'commission': ApplicationState.COMMISSIONED},
}


def transition_application(app: ConnectionApplication, event: ConnectionEvent,
                           history: Iterable[ConnectionEvent] = ()) -> ConnectionApplication:
    if event.application_id != app.application_id:
        raise DomainError('application event for different connection')
    if event.occurred_at < (app.last_action_at or app.received_at):
        raise DomainError('out-of-order connection event')
    if any(e.event_id == event.event_id for e in history):
        raise DomainError('duplicate connection review event')
    if app.state in {ApplicationState.COMMISSIONED, ApplicationState.REJECTED, ApplicationState.CANCELLED}:
        raise DomainError('connection application is closed')
    if event.action == 'cancel':
        if event.actor_id != app.applicant_ref:
            raise DomainError('only applicant may request cancellation')
        return replace(app, state=ApplicationState.CANCELLED, last_action_at=event.occurred_at)
    if event.action == 'reject':
        if event.actor_id in {app.applicant_ref, app.assigned_surveyor}:
            raise DomainError('rejection requires independent decision maker')
        return replace(app, state=ApplicationState.REJECTED,
                       decision_evidence=event.evidence_ref, last_action_at=event.occurred_at)
    next_state = WORKFLOW.get(app.state, {}).get(event.action)
    if next_state is None:
        raise DomainError('invalid connection stage progression')
    changes = {'state': next_state, 'last_action_at': event.occurred_at}
    if event.action == 'assign_survey':
        if not event.assigned_to or event.assigned_to == app.applicant_ref:
            raise DomainError('survey requires independent named surveyor')
        changes['assigned_surveyor'] = event.assigned_to
    if event.action == 'submit_survey' and event.actor_id != app.assigned_surveyor:
        raise DomainError('only assigned surveyor may submit site evidence')
    if event.action == 'approve_technical':
        if event.actor_id in {app.applicant_ref, app.assigned_surveyor}:
            raise DomainError('technical reviewer must be independent')
        changes['technical_reviewer'] = event.actor_id
    if event.action == 'issue_quote':
        if event.actor_id in {app.applicant_ref, app.assigned_surveyor, app.technical_reviewer}:
            raise DomainError('commercial approver must be independent')
        changes['commercial_approver'] = event.actor_id
    if event.action == 'accept_quote' and event.actor_id != app.applicant_ref:
        raise DomainError('only applicant may accept quote')
    if event.action == 'schedule_installation':
        if not event.assigned_to:
            raise DomainError('install work requires named technician')
        changes['installer_id'] = event.assigned_to
    if event.action == 'record_installation' and event.actor_id != app.installer_id:
        raise DomainError('installer evidence from unexpected technician')
    if event.action == 'commission':
        if event.actor_id in {app.installer_id, app.applicant_ref, app.technical_reviewer}:
            raise DomainError('commissioning requires separate verifier')
        changes['commissioning_verifier'] = event.actor_id
    return replace(app, **changes)


@dataclass(frozen=True)
class NetworkCapacityRecord:
    record_id: str
    zone_id: str
    reviewed_on: date
    effective_until: date
    engineer_id: str
    verified_peak_capacity_lps: Decimal
    committed_peak_lps: Decimal
    reserve_lps: Decimal
    evidence_ref: str

    def __post_init__(self):
        for name in ('record_id', 'zone_id', 'engineer_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'reviewed_on', as_date(self.reviewed_on))
        object.__setattr__(self, 'effective_until', as_date(self.effective_until))
        if self.effective_until < self.reviewed_on:
            raise DomainError('capacity review expires before approval')
        for name in ('verified_peak_capacity_lps', 'committed_peak_lps', 'reserve_lps'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.committed_peak_lps + self.reserve_lps > self.verified_peak_capacity_lps:
            raise DomainError('capacity record commits more than verified capacity')


@dataclass(frozen=True)
class CapacityDecision:
    application_id: str
    zone_id: str
    available_lps: Decimal | None
    proposed_lps: Decimal
    approved_by_model: bool
    reasons: tuple[str, ...]


def screen_capacity(apps: Iterable[ConnectionApplication],
                    capacities: Iterable[NetworkCapacityRecord],
                    review_date: date) -> tuple[CapacityDecision, ...]:
    """Nonhydraulic screening; no connection is approved by this calculation."""
    review_date = as_date(review_date)
    apps = unique_by(apps, lambda x: x.application_id)
    capacities = unique_by(capacities, lambda x: x.record_id)
    zone_records = defaultdict(list)
    for capacity in capacities:
        if capacity.reviewed_on <= review_date <= capacity.effective_until:
            zone_records[capacity.zone_id].append(capacity)
    by_zone = defaultdict(list)
    for app in apps:
        by_zone[app.zone_id].append(app)
    results = []
    for zone, items in sorted(by_zone.items()):
        usable = zone_records.get(zone, [])
        if len(usable) != 1:
            code = 'MISSING_CAPACITY' if not usable else 'CONFLICTING_CAPACITY_RECORDS'
            results.extend(CapacityDecision(app.application_id, zone, None,
                                            app.estimated_peak_lps, False, (code,)) for app in items)
            continue
        capacity = usable[0]
        available = capacity.verified_peak_capacity_lps - capacity.committed_peak_lps - capacity.reserve_lps
        for app in sorted(items, key=lambda a: (a.received_at, a.application_id)):
            valid_state = app.state in {ApplicationState.TECHNICAL_REVIEW, ApplicationState.QUOTED}
            enough = available >= app.estimated_peak_lps
            reasons = []
            if not valid_state:
                reasons.append('APPLICATION_NOT_READY')
            if not enough:
                reasons.append('INSUFFICIENT_VERIFIED_CAPACITY')
            results.append(CapacityDecision(app.application_id, zone, available,
                                            app.estimated_peak_lps, not reasons, tuple(reasons)))
            if not reasons:
                available -= app.estimated_peak_lps
    return tuple(results)


@dataclass(frozen=True)
class FeeComponent:
    code: str
    amount: Decimal
    taxable: bool = False

    def __post_init__(self):
        identifier(self.code, 'fee_code')
        object.__setattr__(self, 'amount', money(self.amount))


@dataclass(frozen=True)
class FeePreview:
    application_id: str
    currency: str
    subtotal: Decimal
    tax: Decimal
    total: Decimal
    policy_evidence_ref: str
    valid_until: date


def connection_fee_preview(application: ConnectionApplication, items: Sequence[FeeComponent],
                           tax_rate: Decimal, currency: str,
                           policy_evidence_ref: str, valid_until: date) -> FeePreview:
    identifier(currency, 'currency')
    identifier(policy_evidence_ref, 'policy_evidence_ref')
    unique_by(items, lambda x: x.code)
    if not items:
        raise DomainError('connection fee preview needs configured components')
    rate = decimal_number(tax_rate, field='tax_rate')
    if rate > 1:
        raise DomainError('tax rate must be fractional')
    valid_until = as_date(valid_until)
    if valid_until < application.received_at.date():
        raise DomainError('fee preview expires before application receipt')
    subtotal = money(sum((x.amount for x in items), Decimal('0')))
    taxable = money(sum((x.amount for x in items if x.taxable), Decimal('0')))
    tax = money(taxable * rate)
    return FeePreview(application.application_id, currency, subtotal, tax,
                      subtotal + tax, policy_evidence_ref, valid_until)


def connection_pipeline(applications: Iterable[ConnectionApplication]) -> dict[str, object]:
    applications = unique_by(applications, lambda x: x.application_id)
    counts = defaultdict(int)
    by_zone = defaultdict(int)
    for app in applications:
        counts[app.state.value] += 1
        by_zone[app.zone_id] += 1
    return {'total': len(applications), 'by_state': dict(sorted(counts.items())),
            'by_zone': dict(sorted(by_zone.items())),
            'uncommissioned': sum(a.state not in {ApplicationState.COMMISSIONED,
                                                ApplicationState.CANCELLED, ApplicationState.REJECTED}
                                  for a in applications)}
