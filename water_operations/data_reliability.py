"""Source-quality monitoring, completeness and recurring-data defect triage.

Unknown and invalid values are never silently imputed into regulatory,
accounting or billing reports. Repairs are proposed for human review.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_utc, decimal_number, identifier, unique_by


@dataclass(frozen=True)
class DataFeed:
    feed_id: str
    system_ref: str
    branch_id: str
    frequency_minutes: int
    grace_minutes: int
    data_owner_id: str
    expected_schema_version: int
    critical: bool

    def __post_init__(self):
        for name in ('feed_id', 'system_ref', 'branch_id', 'data_owner_id'):
            identifier(getattr(self, name), name)
        if not 1 <= self.frequency_minutes <= 1440:
            raise DomainError('feed frequency outside supported bounds')
        if not 0 <= self.grace_minutes <= 1440:
            raise DomainError('feed lateness grace outside supported bounds')
        if not 1 <= self.expected_schema_version <= 100000:
            raise DomainError('data-feed schema version must be positive')


@dataclass(frozen=True)
class FeedDelivery:
    delivery_id: str
    feed_id: str
    expected_at: datetime
    received_at: datetime | None
    schema_version: int
    records: int
    invalid_records: int
    batch_digest: str

    def __post_init__(self):
        identifier(self.delivery_id, 'delivery_id')
        identifier(self.feed_id, 'feed_id')
        object.__setattr__(self, 'expected_at', as_utc(self.expected_at))
        if self.received_at is not None:
            object.__setattr__(self, 'received_at', as_utc(self.received_at))
        if not 1 <= self.schema_version <= 100000:
            raise DomainError('invalid data-delivery schema version')
        if not 0 <= self.invalid_records <= self.records <= 1_000_000_000:
            raise DomainError('invalid batch record counts')
        if len(self.batch_digest) != 64 or any(c not in '0123456789abcdef' for c in self.batch_digest):
            raise DomainError('batch digest must be lowercase SHA-256')


@dataclass(frozen=True)
class FeedAssessment:
    feed_id: str
    expected_deliveries: int
    received_deliveries: int
    ontime_deliveries: int
    schema_mismatch: int
    invalid_records: int
    records: int
    timeliness_fraction: Decimal | None
    record_validity_fraction: Decimal | None
    findings: tuple[str, ...]


def assess_data_feed(feed: DataFeed, deliveries: Iterable[FeedDelivery],
                     *, start: datetime, end: datetime,
                     as_of: datetime) -> FeedAssessment:
    start = as_utc(start)
    end = as_utc(end)
    as_of = as_utc(as_of)
    if end <= start or end > as_of or end - start > timedelta(days=365):
        raise DomainError('invalid feed review interval')
    deliveries = unique_by(deliveries, lambda d: d.delivery_id)
    if any(d.feed_id != feed.feed_id for d in deliveries):
        raise DomainError('mixed data-feed deliveries')
    slot_minutes = feed.frequency_minutes
    expected = int((end - start).total_seconds() // (slot_minutes * 60))
    slots = defaultdict(list)
    findings = []
    for d in deliveries:
        if d.expected_at < start or d.expected_at >= end:
            continue
        slot = int((d.expected_at - start).total_seconds() // (slot_minutes * 60))
        slots[slot].append(d)
    received = 0
    ontime = 0
    bad_versions = 0
    invalid = 0
    records = 0
    for slot in range(expected):
        group = slots.get(slot, [])
        if len(group) > 1:
            findings.append('DUPLICATE_DELIVERY_SLOT')
            continue
        if not group:
            findings.append('MISSING_BATCH_DELIVERY')
            continue
        item = group[0]
        if item.received_at is None:
            findings.append('BATCH_NOT_RECEIVED')
            continue
        received += 1
        if item.received_at <= item.expected_at + timedelta(minutes=feed.grace_minutes):
            ontime += 1
        else:
            findings.append('LATE_BATCH_DELIVERY')
        if item.schema_version != feed.expected_schema_version:
            bad_versions += 1
            findings.append('SCHEMA_DRIFT')
        invalid += item.invalid_records
        records += item.records
    if not expected:
        findings.append('WINDOW_TOO_SHORT_FOR_EXPECTED_INTERVAL')
    return FeedAssessment(feed.feed_id, expected, received, ontime,
                          bad_versions, invalid, records,
                          Decimal(ontime) / expected if expected else None,
                          Decimal(records - invalid) / records if records else None,
                          tuple(sorted(set(findings))))


@dataclass(frozen=True)
class CorrectionProposal:
    proposal_id: str
    feed_id: str
    affected_delivery_ids: tuple[str, ...]
    correction_kind: str
    proposed_by: str
    independently_reviewed_by: str
    evidence_ref: str
    affects_financial_records: bool

    def __post_init__(self):
        for name in ('proposal_id', 'feed_id', 'proposed_by',
                     'independently_reviewed_by', 'evidence_ref'):
            identifier(getattr(self, name), name)
        if self.proposed_by == self.independently_reviewed_by:
            raise DomainError('data correction requires separate reviewer')
        if self.correction_kind not in {'retransmit', 'quarantine', 'fix_mapping',
                                       'request_recalibration', 'annotate'}:
            raise DomainError('unsupported data correction kind')
        if not self.affected_delivery_ids or len(set(self.affected_delivery_ids)) != len(self.affected_delivery_ids):
            raise DomainError('data correction requires unique delivery references')


def review_corrections(proposals: Iterable[CorrectionProposal],
                      deliveries: Iterable[FeedDelivery]) -> tuple[tuple[str, str], ...]:
    proposals = unique_by(proposals, lambda x: x.proposal_id)
    deliveries = unique_by(deliveries, lambda x: x.delivery_id)
    known = {x.delivery_id: x for x in deliveries}
    findings = []
    for proposal in proposals:
        for delivery_id in proposal.affected_delivery_ids:
            if delivery_id not in known:
                findings.append((proposal.proposal_id, 'UNKNOWN_DELIVERY'))
            elif known[delivery_id].feed_id != proposal.feed_id:
                findings.append((proposal.proposal_id, 'MISMATCHED_FEED'))
        if proposal.affects_financial_records:
            findings.append((proposal.proposal_id, 'FINANCIAL_CORRECTION_REQUIRES_SEPARATE_AUTHORITY'))
    return tuple(sorted(set(findings)))


def data_quality_portfolio(assessments: Iterable[FeedAssessment]) -> dict[str, object]:
    assessments = unique_by(assessments, lambda a: a.feed_id)
    return {'feeds': len(assessments),
            'expected_batches': sum(x.expected_deliveries for x in assessments),
            'received_batches': sum(x.received_deliveries for x in assessments),
            'invalid_records': sum(x.invalid_records for x in assessments),
            'feeds_requiring_review': tuple(sorted(a.feed_id for a in assessments if a.findings))}
