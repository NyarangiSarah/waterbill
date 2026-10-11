"""Bulk service-notice evidence QA, acknowledgments and duplicate suppression.

Recipients are opaque references. No SMS/email is sent, and the module
cannot grant marketing consent or bypass local communication restrictions.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Iterable, Sequence

from .common import DomainError, as_utc, identifier, unique_by


@dataclass(frozen=True)
class Campaign:
    campaign_id: str
    incident_ref: str
    purpose_ref: str
    created_at: datetime
    expires_at: datetime
    origin_branch: str
    independent_approver: str
    creator_id: str
    urgency: str

    def __post_init__(self):
        for name in ('campaign_id', 'incident_ref', 'purpose_ref', 'origin_branch',
                     'independent_approver', 'creator_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'created_at', as_utc(self.created_at))
        object.__setattr__(self, 'expires_at', as_utc(self.expires_at))
        if self.expires_at <= self.created_at or self.creator_id == self.independent_approver:
            raise DomainError('campaign needs valid window and independent approval')
        if self.urgency not in {'routine', 'high', 'emergency_review'}:
            raise DomainError('invalid campaign urgency')


@dataclass(frozen=True)
class CampaignTarget:
    target_id: str
    campaign_id: str
    recipient_token: str
    channel: str
    consent_evidence_ref: str
    language: str
    contact_status: str

    def __post_init__(self):
        for name in ('target_id', 'campaign_id', 'recipient_token', 'language'):
            identifier(getattr(self, name), name)
        if self.channel not in {'sms', 'email', 'call'}:
            raise DomainError('unsupported recipient channel')
        if self.contact_status not in {'verified', 'unverified', 'withdrawn'}:
            raise DomainError('unsupported recipient contact verification status')
        if self.consent_evidence_ref:
            identifier(self.consent_evidence_ref, 'consent_evidence_ref')


@dataclass(frozen=True)
class DeliveryEvidence:
    delivery_id: str
    target_id: str
    provider_ref: str
    attempted_at: datetime
    delivered_at: datetime | None
    status: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('delivery_id', 'target_id', 'provider_ref', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'attempted_at', as_utc(self.attempted_at))
        if self.delivered_at is not None:
            object.__setattr__(self, 'delivered_at', as_utc(self.delivered_at))
            if self.delivered_at < self.attempted_at:
                raise DomainError('campaign delivery date predates attempt')
        if self.status not in {'queued', 'submitted', 'delivered', 'failed', 'expired'}:
            raise DomainError('unsupported provider delivery status')
        if self.status == 'delivered' and self.delivered_at is None:
            raise DomainError('provider delivered receipt must include time')


@dataclass(frozen=True)
class CampaignReview:
    campaign_id: str
    targets: int
    eligible: int
    duplicate_recipients: tuple[str, ...]
    unverified_contacts: int
    attempted: int
    delivered: int
    failed: int
    undelivered: int
    deliverability_fraction: Decimal | None
    warnings: tuple[str, ...]


def campaign_review(campaign: Campaign, targets: Iterable[CampaignTarget],
                    deliveries: Iterable[DeliveryEvidence],
                    *, as_of: datetime, max_attempts: int = 3) -> CampaignReview:
    as_of = as_utc(as_of)
    if not 1 <= max_attempts <= 10:
        raise DomainError('invalid delivery retry cap')
    targets = unique_by(targets, lambda t: t.target_id)
    deliveries = unique_by(deliveries, lambda d: d.delivery_id)
    if any(t.campaign_id != campaign.campaign_id for t in targets):
        raise DomainError('mixed notice campaigns')
    by_target = {t.target_id: t for t in targets}
    if any(d.target_id not in by_target for d in deliveries):
        raise DomainError('delivery receipt references unknown target')
    identities = defaultdict(list)
    for target in targets:
        identities[(target.recipient_token, target.channel)].append(target.target_id)
    duplicates = tuple(sorted(key[0] for key, ids in identities.items() if len(ids) > 1))
    eligible = {t.target_id for t in targets if t.contact_status == 'verified'
                and (t.consent_evidence_ref or campaign.urgency == 'emergency_review')}
    attempted = set()
    delivered = set()
    failed = set()
    warnings = []
    by_attempt = defaultdict(list)
    for record in deliveries:
        if record.attempted_at > as_of:
            warnings.append('FUTURE_DELIVERY_EVIDENCE')
            continue
        by_attempt[record.target_id].append(record)
    for target_id, attempts in by_attempt.items():
        if len(attempts) > max_attempts:
            warnings.append('EXCESSIVE_RETRY_COUNT')
        if target_id not in eligible:
            warnings.append('DELIVERY_TO_UNVERIFIED_OR_NONCONSENTED_CONTACT')
        attempted.add(target_id)
        if any(d.status == 'delivered' for d in attempts):
            delivered.add(target_id)
        elif all(d.status in {'failed', 'expired'} for d in attempts):
            failed.add(target_id)
    if duplicates:
        warnings.append('DUPLICATE_RECIPIENT_CHANNEL')
    if as_of > campaign.expires_at:
        warnings.append('CAMPAIGN_WINDOW_EXPIRED')
    if len(delivered) > len(eligible):
        warnings.append('DELIVERED_COUNT_EXCEEDS_APPROVED_TARGETS')
    return CampaignReview(campaign.campaign_id, len(targets), len(eligible), duplicates,
                          sum(t.contact_status != 'verified' for t in targets),
                          len(attempted), len(delivered), len(failed),
                          len(eligible - delivered),
                          Decimal(len(delivered & eligible)) / len(eligible) if eligible else None,
                          tuple(sorted(set(warnings))))


def communication_portfolio(reviews: Iterable[CampaignReview]) -> dict[str, object]:
    reviews = unique_by(reviews, lambda r: r.campaign_id)
    return {'campaigns': len(reviews), 'targets': sum(r.targets for r in reviews),
            'verified_targets': sum(r.eligible for r in reviews),
            'delivered': sum(r.delivered for r in reviews),
            'campaigns_with_warnings': tuple(sorted(r.campaign_id for r in reviews if r.warnings))}
