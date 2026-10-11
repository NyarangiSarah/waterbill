"""Offline field-record manifests, merge conflicts and bounded replay safety.

This package detects conflicting field submissions without touching the
production database. Upload authorization must occur in the host application.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Iterable, Mapping, Sequence

from .common import DomainError, as_utc, identifier, unique_by


@dataclass(frozen=True)
class FieldDevice:
    device_id: str
    assigned_operator: str
    branch_id: str
    registered_at: datetime
    authorization_expires_at: datetime
    registration_evidence: str
    revoked_at: datetime | None = None

    def __post_init__(self):
        for name in ('device_id', 'assigned_operator', 'branch_id', 'registration_evidence'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'registered_at', as_utc(self.registered_at))
        object.__setattr__(self, 'authorization_expires_at', as_utc(self.authorization_expires_at))
        if self.authorization_expires_at <= self.registered_at:
            raise DomainError('field device registration must expire after issue')
        if self.revoked_at:
            object.__setattr__(self, 'revoked_at', as_utc(self.revoked_at))
            if self.revoked_at < self.registered_at:
                raise DomainError('field device revoked before enrollment')


@dataclass(frozen=True)
class OfflineRecord:
    record_id: str
    device_id: str
    branch_id: str
    resource_type: str
    resource_id: str
    captured_at: datetime
    local_sequence: int
    previous_digest: str
    payload_digest: str
    custody_evidence: str

    def __post_init__(self):
        for name in ('record_id', 'device_id', 'branch_id', 'resource_type',
                     'resource_id', 'custody_evidence'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'captured_at', as_utc(self.captured_at))
        if not isinstance(self.local_sequence, int) or self.local_sequence <= 0:
            raise DomainError('offline sequence must be a positive integer')
        for name in ('previous_digest', 'payload_digest'):
            value = getattr(self, name)
            if len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
                raise DomainError('offline digest must be lowercase SHA-256')


@dataclass(frozen=True)
class SyncBatch:
    batch_id: str
    device_id: str
    created_at: datetime
    first_sequence: int
    last_sequence: int
    record_ids: tuple[str, ...]
    manifest_digest: str
    operator_ref: str

    def __post_init__(self):
        for name in ('batch_id', 'device_id', 'operator_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'created_at', as_utc(self.created_at))
        if not 1 <= self.first_sequence <= self.last_sequence:
            raise DomainError('offline batch sequence bounds invalid')
        if not self.record_ids or len(set(self.record_ids)) != len(self.record_ids):
            raise DomainError('offline manifest needs unique record identifiers')
        if len(self.manifest_digest) != 64:
            raise DomainError('offline manifest digest must be SHA-256')


def offline_manifest_hash(records: Sequence[OfflineRecord]) -> str:
    """Hash public metadata without putting private field values in a report."""
    normalized = [(r.record_id, r.device_id, r.local_sequence,
                   r.resource_type, r.resource_id, r.payload_digest)
                  for r in sorted(records, key=lambda r: r.local_sequence)]
    return hashlib.sha256(json.dumps(normalized, separators=(',', ':')).encode('utf-8')).hexdigest()


@dataclass(frozen=True)
class SyncFinding:
    code: str
    record_id: str
    explanation: str


@dataclass(frozen=True)
class SyncAssessment:
    batch_id: str
    accepted: bool
    record_count: int
    sequence_gaps: tuple[int, ...]
    conflicting_resources: tuple[str, ...]
    findings: tuple[SyncFinding, ...]
    authorized_operator: str
    manual_merge_required: bool


def validate_offline_batch(device: FieldDevice, batch: SyncBatch,
                           records: Iterable[OfflineRecord],
                           previously_accepted: Iterable[OfflineRecord],
                           *, as_of: datetime,
                           max_record_age_days: int = 90) -> SyncAssessment:
    as_of = as_utc(as_of)
    if not 1 <= max_record_age_days <= 365:
        raise DomainError('offline record age outside supported range')
    records = unique_by(records, lambda r: r.record_id)
    previous = unique_by(previously_accepted, lambda r: r.record_id)
    findings = []
    if batch.device_id != device.device_id:
        raise DomainError('field device and synchronization batch mismatch')
    if batch.operator_ref != device.assigned_operator:
        findings.append(SyncFinding('WRONG_OPERATOR_IDENTITY', batch.batch_id,
                                    'batch operator not assigned to registered device'))
    if not device.registered_at <= as_of <= device.authorization_expires_at:
        findings.append(SyncFinding('DEVICE_REGISTRATION_EXPIRED', batch.batch_id,
                                    'device registration not valid at upload time'))
    if device.revoked_at and device.revoked_at <= as_of:
        findings.append(SyncFinding('DEVICE_REVOKED', batch.batch_id,
                                    'registered device has been revoked'))
    if batch.created_at > as_of:
        findings.append(SyncFinding('FUTURE_DATED_BATCH', batch.batch_id,
                                    'batch created after review time'))
    if set(batch.record_ids) != {r.record_id for r in records}:
        findings.append(SyncFinding('MANIFEST_RECORD_MISMATCH', batch.batch_id,
                                    'batch identifiers do not equal supplied records'))
    if offline_manifest_hash(records) != batch.manifest_digest:
        findings.append(SyncFinding('MANIFEST_DIGEST_MISMATCH', batch.batch_id,
                                    'manifest digest differs from submitted record metadata'))
    previously_by_id = {r.record_id: r for r in previous}
    previously_by_key = {(r.branch_id, r.resource_type, r.resource_id): r for r in previous}
    versions = defaultdict(set)
    for record in records:
        if record.device_id != device.device_id or record.branch_id != device.branch_id:
            findings.append(SyncFinding('DEVICE_OR_BRANCH_SCOPE_MISMATCH', record.record_id,
                                        'field evidence does not belong to device branch'))
        if record.captured_at < as_of - timedelta(days=max_record_age_days):
            findings.append(SyncFinding('STALE_OFFLINE_RECORD', record.record_id,
                                        'record exceeds configured sync age'))
        if record.captured_at > as_of:
            findings.append(SyncFinding('FUTURE_OFFLINE_RECORD', record.record_id,
                                        'record timestamp after sync review'))
        if record.record_id in previously_by_id:
            earlier = previously_by_id[record.record_id]
            if earlier.payload_digest != record.payload_digest:
                findings.append(SyncFinding('REPLAY_WITH_CHANGED_PAYLOAD', record.record_id,
                                            'same record identifier carries different bytes'))
            else:
                findings.append(SyncFinding('ALREADY_ACCEPTED_RECORD_REPLAY', record.record_id,
                                            'same record was previously accepted'))
        key = (record.branch_id, record.resource_type, record.resource_id)
        versions[key].add(record.payload_digest)
        if key in previously_by_key and previously_by_key[key].payload_digest != record.payload_digest:
            findings.append(SyncFinding('RESOURCE_VERSION_CONFLICT', record.record_id,
                                        'new evidence conflicts with prior accepted version'))
    sequences = {r.local_sequence for r in records}
    if any(not batch.first_sequence <= r.local_sequence <= batch.last_sequence for r in records):
        findings.append(SyncFinding('SEQUENCE_OUTSIDE_MANIFEST', batch.batch_id,
                                    'submitted field sequence outside declared manifest bounds'))
    previous_sequences = {(r.device_id, r.local_sequence) for r in previous}
    if any((r.device_id, r.local_sequence) in previous_sequences for r in records):
        findings.append(SyncFinding('REPLAYED_LOCAL_SEQUENCE', batch.batch_id,
                                    'device sequence has already been accepted'))
    ordered = sorted(records, key=lambda r: r.local_sequence)
    for earlier, later in zip(ordered, ordered[1:]):
        if later.local_sequence == earlier.local_sequence + 1 and later.previous_digest != earlier.payload_digest:
            findings.append(SyncFinding('BROKEN_OFFLINE_CHAIN', later.record_id,
                                        'adjacent field records have conflicting predecessor digests'))
    missing = tuple(x for x in range(batch.first_sequence, batch.last_sequence + 1) if x not in sequences)
    if missing:
        findings.append(SyncFinding('GAP_IN_OFFLINE_SEQUENCE', batch.batch_id,
                                    'client event sequence has absent records'))
    if len(sequences) != len(records):
        findings.append(SyncFinding('DUPLICATE_LOCAL_SEQUENCE', batch.batch_id,
                                    'same local sequence used more than once'))
    conflicts = tuple(sorted(':'.join(k) for k, values in versions.items() if len(values) > 1))
    if conflicts:
        findings.append(SyncFinding('INTERNAL_RESOURCE_CONFLICT', batch.batch_id,
                                    'batch has competing resource versions'))
    return SyncAssessment(batch.batch_id, not findings, len(records), missing,
                          conflicts, tuple(findings), device.assigned_operator,
                          bool(findings))


def synchronization_portfolio(assessments: Iterable[SyncAssessment]) -> dict[str, object]:
    assessments = unique_by(assessments, lambda a: a.batch_id)
    issues = defaultdict(int)
    for assessment in assessments:
        for finding in assessment.findings:
            issues[finding.code] += 1
    return {'batches': len(assessments), 'accepted': sum(a.accepted for a in assessments),
            'review_required': sum(a.manual_merge_required for a in assessments),
            'records_reviewed': sum(a.record_count for a in assessments),
            'finding_counts': dict(sorted(issues.items()))}
