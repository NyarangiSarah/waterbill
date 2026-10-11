"""Personal-data access, correction, minimization and erasure-request preflight.

This module does not delete personal data or pronounce an organization's legal
obligations. Requests require a separately authenticated, authorized workflow.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Iterable, Mapping, Sequence

from .common import DomainError, as_date, as_utc, identifier, unique_by


class PrivacyRequestType(str, Enum):
    ACCESS = 'access'
    CORRECTION = 'correction'
    ERASURE = 'erasure'
    RESTRICT = 'restrict'
    OBJECTION = 'objection'
    PORTABILITY = 'portability'


class PrivacyState(str, Enum):
    RECEIVED = 'received'
    IDENTITY_PENDING = 'identity_pending'
    VERIFYING_SCOPE = 'verifying_scope'
    REVIEW_REQUIRED = 'review_required'
    RESPONSE_READY = 'response_ready'
    CLOSED = 'closed'
    REJECTED = 'rejected'


@dataclass(frozen=True)
class DataCategory:
    category_id: str
    classification: str
    owner_system: str
    retention_policy_ref: str
    purpose_ref: str
    encryption_required: bool
    subject_lookup_supported: bool

    def __post_init__(self):
        for name in ('category_id', 'owner_system', 'retention_policy_ref', 'purpose_ref'):
            identifier(getattr(self, name), name)
        if self.classification not in {'public', 'internal', 'personal', 'sensitive_personal'}:
            raise DomainError('invalid personal-data category classification')


@dataclass(frozen=True)
class DataHolding:
    holding_id: str
    category_id: str
    subject_token: str
    first_recorded_on: date
    latest_recorded_on: date
    evidence_ref: str
    legal_hold: bool
    source_system: str

    def __post_init__(self):
        for name in ('holding_id', 'category_id', 'subject_token',
                     'evidence_ref', 'source_system'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'first_recorded_on', as_date(self.first_recorded_on))
        object.__setattr__(self, 'latest_recorded_on', as_date(self.latest_recorded_on))
        if self.latest_recorded_on < self.first_recorded_on:
            raise DomainError('personal-data holding chronology invalid')


@dataclass(frozen=True)
class PrivacyRequest:
    request_id: str
    subject_token: str
    request_type: PrivacyRequestType
    received_at: datetime
    channel: str
    due_on: date
    requested_by: str
    evidence_ref: str
    state: PrivacyState = PrivacyState.RECEIVED
    identity_verified_by: str = ''
    reviewer_id: str = ''
    decision_by: str = ''
    last_event_at: datetime | None = None

    def __post_init__(self):
        for name in ('request_id', 'subject_token', 'requested_by', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'request_type', PrivacyRequestType(self.request_type))
        object.__setattr__(self, 'received_at', as_utc(self.received_at))
        object.__setattr__(self, 'due_on', as_date(self.due_on))
        object.__setattr__(self, 'state', PrivacyState(self.state))
        if self.due_on < self.received_at.date():
            raise DomainError('response due before receipt')
        if self.channel not in {'web', 'email', 'in_person', 'postal'}:
            raise DomainError('unsupported subject-request channel')
        if self.last_event_at is not None:
            object.__setattr__(self, 'last_event_at', as_utc(self.last_event_at))


@dataclass(frozen=True)
class PrivacyAction:
    event_id: str
    request_id: str
    occurred_at: datetime
    action: str
    actor_id: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('event_id', 'request_id', 'actor_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'occurred_at', as_utc(self.occurred_at))
        if self.action not in {'request_id_check', 'verify_identity', 'begin_scope',
                               'submit_review', 'prepare_response', 'close', 'reject'}:
            raise DomainError('unsupported privacy case action')


PRIVACY_TRANSITIONS = {
    (PrivacyState.RECEIVED, 'request_id_check'): PrivacyState.IDENTITY_PENDING,
    (PrivacyState.IDENTITY_PENDING, 'verify_identity'): PrivacyState.VERIFYING_SCOPE,
    (PrivacyState.VERIFYING_SCOPE, 'begin_scope'): PrivacyState.REVIEW_REQUIRED,
    (PrivacyState.REVIEW_REQUIRED, 'prepare_response'): PrivacyState.RESPONSE_READY,
    (PrivacyState.RESPONSE_READY, 'close'): PrivacyState.CLOSED,
    (PrivacyState.REVIEW_REQUIRED, 'reject'): PrivacyState.REJECTED,
}


def apply_privacy_action(request: PrivacyRequest, event: PrivacyAction,
                        prior_actions: Iterable[PrivacyAction] = ()) -> PrivacyRequest:
    if event.request_id != request.request_id:
        raise DomainError('privacy action targets unrelated request')
    if any(e.event_id == event.event_id for e in prior_actions):
        raise DomainError('replayed privacy action')
    if event.occurred_at < (request.last_event_at or request.received_at):
        raise DomainError('privacy action chronology regressed')
    state = PRIVACY_TRANSITIONS.get((request.state, event.action))
    if state is None:
        raise DomainError('invalid privacy request transition')
    changes = {'state': state, 'last_event_at': event.occurred_at}
    if event.action == 'verify_identity':
        if event.actor_id == request.requested_by:
            raise DomainError('data-subject identity verification requires staff reviewer')
        changes['identity_verified_by'] = event.actor_id
    if event.action == 'begin_scope':
        if event.actor_id == request.requested_by:
            raise DomainError('subject cannot self-review request scope')
        changes['reviewer_id'] = event.actor_id
    if event.action in {'close', 'reject'}:
        if event.actor_id in {request.requested_by, request.identity_verified_by,
                              request.reviewer_id}:
            raise DomainError('data protection response requires independent authorization')
        changes['decision_by'] = event.actor_id
    return replace(request, **changes)


@dataclass(frozen=True)
class DataScope:
    request_id: str
    matched_categories: tuple[str, ...]
    matching_holdings: int
    excluded_holdings: int
    held_for_legal_reasons: int
    erasure_prevented: bool
    requires_authorized_manual_review: bool
    warnings: tuple[str, ...]


def scope_subject_request(request: PrivacyRequest, holdings: Iterable[DataHolding],
                          categories: Iterable[DataCategory]) -> DataScope:
    holdings = unique_by(holdings, lambda h: h.holding_id)
    categories = unique_by(categories, lambda c: c.category_id)
    by_category = {c.category_id: c for c in categories}
    matched = []
    omitted = 0
    held = 0
    for record in holdings:
        if record.category_id not in by_category:
            raise DomainError('unregistered data-holding category')
        if record.subject_token != request.subject_token:
            omitted += 1
            continue
        matched.append(record)
        held += int(record.legal_hold)
    warnings = []
    if not request.identity_verified_by:
        warnings.append('IDENTITY_NOT_VERIFIED')
    if request.state not in {PrivacyState.REVIEW_REQUIRED, PrivacyState.RESPONSE_READY}:
        warnings.append('REQUEST_SCOPE_REVIEW_NOT_AUTHORIZED')
    if held:
        warnings.append('HOLDING_SUBJECT_TO_LEGAL_RETENTION')
    if any(not by_category[h.category_id].subject_lookup_supported for h in matched):
        warnings.append('MANUAL_SYSTEM_LOOKUP_REQUIRED')
    erasure_prevented = (request.request_type == PrivacyRequestType.ERASURE and held > 0)
    return DataScope(request.request_id,
                     tuple(sorted({h.category_id for h in matched})), len(matched),
                     omitted, held, erasure_prevented, bool(warnings), tuple(warnings))


@dataclass(frozen=True)
class ConsentRecord:
    record_id: str
    subject_token: str
    purpose_ref: str
    channel: str
    granted_at: datetime
    withdrawn_at: datetime | None
    evidence_ref: str

    def __post_init__(self):
        for name in ('record_id', 'subject_token', 'purpose_ref', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'granted_at', as_utc(self.granted_at))
        if self.withdrawn_at:
            object.__setattr__(self, 'withdrawn_at', as_utc(self.withdrawn_at))
            if self.withdrawn_at < self.granted_at:
                raise DomainError('consent withdrawal before grant')
        if self.channel not in {'sms', 'email', 'phone', 'post'}:
            raise DomainError('invalid consent communication channel')


def consent_at(subject_token: str, purpose_ref: str, channel: str,
               records: Iterable[ConsentRecord], as_of: datetime) -> bool:
    as_of = as_utc(as_of)
    records = unique_by(records, lambda r: r.record_id)
    relevant = [r for r in records if r.subject_token == subject_token
                and r.purpose_ref == purpose_ref and r.channel == channel and r.granted_at <= as_of]
    if not relevant:
        return False
    latest = max(relevant, key=lambda r: (r.granted_at, r.record_id))
    return latest.withdrawn_at is None or latest.withdrawn_at > as_of


def pseudonymize_external_reference(reference: str, *, secret_pepper: bytes,
                                   purpose: str) -> str:
    """One-way pseudonym; not anonymization. Pepper must remain outside exports."""
    identifier(reference, 'reference')
    identifier(purpose, 'purpose')
    if not isinstance(secret_pepper, bytes) or len(secret_pepper) < 32:
        raise DomainError('purpose pseudonymization requires strong external secret')
    import hmac
    return hmac.new(secret_pepper, (purpose + '\0' + reference).encode(), hashlib.sha256).hexdigest()


def privacy_request_dashboard(requests: Iterable[PrivacyRequest], as_of: date) -> dict[str, object]:
    as_of = as_date(as_of)
    requests = unique_by(requests, lambda r: r.request_id)
    statuses = defaultdict(int)
    overdue = []
    for request in requests:
        statuses[request.state.value] += 1
        if request.state not in {PrivacyState.CLOSED, PrivacyState.REJECTED} and request.due_on < as_of:
            overdue.append(request.request_id)
    return {'total': len(requests), 'states': dict(sorted(statuses.items())),
            'overdue_request_refs': tuple(sorted(overdue))}
