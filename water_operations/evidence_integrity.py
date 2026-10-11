"""Evidence manifest review, hash-linked event chronology and disclosure exports.

A self-consistent hash chain does not prove authorship or prevent a privileged
operator from replacing an entire chain. Production uses external signing and
immutable retention; this library only checks and prepares offline evidence.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import Enum
from typing import Iterable, Mapping, Sequence

from .common import DomainError, as_date, as_utc, identifier, unique_by


class EvidenceClassification(str, Enum):
    PUBLIC = 'public'
    INTERNAL = 'internal'
    CONFIDENTIAL = 'confidential'
    PERSONAL = 'personal'
    RESTRICTED = 'restricted'


@dataclass(frozen=True)
class EvidenceObject:
    evidence_id: str
    owner_scope: str
    kind: str
    sha256_hex: str
    size_bytes: int
    created_at: datetime
    classification: EvidenceClassification
    created_by: str
    retention_policy_ref: str
    legal_hold: bool = False

    def __post_init__(self):
        for field in ('evidence_id', 'owner_scope', 'kind', 'created_by', 'retention_policy_ref'):
            identifier(getattr(self, field), field)
        object.__setattr__(self, 'created_at', as_utc(self.created_at))
        object.__setattr__(self, 'classification', EvidenceClassification(self.classification))
        if len(self.sha256_hex) != 64 or any(c not in '0123456789abcdef' for c in self.sha256_hex):
            raise DomainError('evidence digest must be lowercase SHA-256 hex')
        if not isinstance(self.size_bytes, int) or isinstance(self.size_bytes, bool):
            raise DomainError('size bytes must be integer')
        if not 0 <= self.size_bytes <= 1_000_000_000_000:
            raise DomainError('evidence size outside accepted bound')


@dataclass(frozen=True)
class EvidenceLink:
    link_id: str
    source_id: str
    target_id: str
    relationship: str
    asserted_by: str
    asserted_at: datetime
    evidence_ref: str

    def __post_init__(self):
        for name in ('link_id', 'source_id', 'target_id', 'asserted_by', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'asserted_at', as_utc(self.asserted_at))
        if self.source_id == self.target_id:
            raise DomainError('evidence cannot link to itself')
        if self.relationship not in {'supports', 'derived_from', 'supersedes', 'contradicts',
                                     'attached_to', 'verifies'}:
            raise DomainError('unsupported evidence relationship')


@dataclass(frozen=True)
class EvidenceReview:
    record_id: str
    valid_links: tuple[str, ...]
    invalid_links: tuple[str, ...]
    missing_items: tuple[str, ...]
    cycles: tuple[tuple[str, ...], ...]
    findings: tuple[str, ...]


def review_evidence_graph(objects: Iterable[EvidenceObject],
                          links: Iterable[EvidenceLink],
                          as_of: datetime) -> EvidenceReview:
    as_of = as_utc(as_of)
    objects = unique_by(objects, lambda x: x.evidence_id)
    links = unique_by(links, lambda x: x.link_id)
    lookup = {x.evidence_id: x for x in objects}
    valid, invalid, missing = [], [], set()
    graph = defaultdict(set)
    findings = []
    for link in links:
        if link.asserted_at > as_of:
            invalid.append(link.link_id)
            findings.append('FUTURE_LINK_ASSERTION')
            continue
        if link.source_id not in lookup or link.target_id not in lookup:
            missing.update(x for x in (link.source_id, link.target_id) if x not in lookup)
            invalid.append(link.link_id)
            continue
        if lookup[link.source_id].created_at > link.asserted_at or lookup[link.target_id].created_at > link.asserted_at:
            invalid.append(link.link_id)
            findings.append('LINK_PREDATES_EVIDENCE')
            continue
        valid.append(link.link_id)
        if link.relationship in {'derived_from', 'supersedes'}:
            graph[link.source_id].add(link.target_id)
    cycles = set()
    visiting = []
    visited = set()
    def dfs(node):
        if node in visiting:
            cycle = visiting[visiting.index(node):] + [node]
            cycles.add(tuple(cycle))
            return
        if node in visited:
            return
        visiting.append(node)
        for parent in sorted(graph.get(node, ())):
            dfs(parent)
        visiting.pop()
        visited.add(node)
    for node in sorted(lookup):
        dfs(node)
    if cycles:
        findings.append('CYCLIC_EVIDENCE_DERIVATION')
    if missing:
        findings.append('MISSING_EVIDENCE_OBJECT')
    return EvidenceReview('GRAPH', tuple(sorted(valid)), tuple(sorted(invalid)),
                          tuple(sorted(missing)), tuple(sorted(cycles)), tuple(sorted(set(findings))))


@dataclass(frozen=True)
class AuditAction:
    sequence: int
    event_id: str
    actor_id: str
    event_type: str
    occurred_at: datetime
    object_ref: str
    evidence_digest: str
    previous_digest: str
    digest: str

    def __post_init__(self):
        if not isinstance(self.sequence, int) or self.sequence < 1:
            raise DomainError('audit sequence must be positive integer')
        for name in ('event_id', 'actor_id', 'event_type', 'object_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'occurred_at', as_utc(self.occurred_at))
        for name in ('evidence_digest', 'previous_digest', 'digest'):
            value = getattr(self, name)
            if len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
                raise DomainError('invalid audit hash field')


def _audit_payload(sequence: int, event_id: str, actor_id: str, event_type: str,
                   occurred_at: datetime, object_ref: str, evidence_digest: str,
                   previous_digest: str) -> bytes:
    fields = {'sequence': sequence, 'event_id': event_id, 'actor': actor_id,
              'event_type': event_type, 'occurred_at': as_utc(occurred_at).isoformat(),
              'object_ref': object_ref, 'evidence_digest': evidence_digest,
              'previous_digest': previous_digest}
    return json.dumps(fields, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':')).encode('utf-8')


def append_audit_event(previous: AuditAction | None, *, event_id: str,
                       actor_id: str, event_type: str, occurred_at: datetime,
                       object_ref: str, evidence_digest: str) -> AuditAction:
    identifier(event_id, 'event_id')
    identifier(actor_id, 'actor_id')
    identifier(event_type, 'event_type')
    identifier(object_ref, 'object_ref')
    occurred_at = as_utc(occurred_at)
    if previous is not None and occurred_at < previous.occurred_at:
        raise DomainError('append-only audit chronology regressed')
    if len(evidence_digest) != 64 or any(ch not in '0123456789abcdef' for ch in evidence_digest):
        raise DomainError('invalid supporting evidence SHA-256')
    seq = previous.sequence + 1 if previous else 1
    parent = previous.digest if previous else '0' * 64
    digest = hashlib.sha256(_audit_payload(seq, event_id, actor_id, event_type,
                                         occurred_at, object_ref, evidence_digest, parent)).hexdigest()
    return AuditAction(seq, event_id, actor_id, event_type, occurred_at,
                       object_ref, evidence_digest, parent, digest)


@dataclass(frozen=True)
class ChainCheck:
    valid: bool
    verified_events: int
    first_mismatch: int | None
    warnings: tuple[str, ...]


def verify_audit_chain(actions: Sequence[AuditAction],
                       checkpoint_digest: str | None = None) -> ChainCheck:
    previous = None
    seen_ids = set()
    for row in actions:
        if row.event_id in seen_ids:
            return ChainCheck(False, row.sequence - 1, row.sequence, ('DUPLICATE_EVENT',))
        seen_ids.add(row.event_id)
        expected = append_audit_event(previous, event_id=row.event_id,
                                      actor_id=row.actor_id, event_type=row.event_type,
                                      occurred_at=row.occurred_at, object_ref=row.object_ref,
                                      evidence_digest=row.evidence_digest)
        if row != expected:
            return ChainCheck(False, row.sequence - 1, row.sequence, ('CHAIN_MISMATCH',))
        previous = row
    if checkpoint_digest is not None:
        if len(checkpoint_digest) != 64:
            raise DomainError('invalid external checkpoint digest')
        if not actions or not hmac.compare_digest(actions[-1].digest, checkpoint_digest):
            return ChainCheck(False, len(actions), len(actions) or None, ('CHECKPOINT_MISMATCH',))
    return ChainCheck(True, len(actions), None,
                      () if checkpoint_digest else ('NO_EXTERNAL_CHECKPOINT',))


@dataclass(frozen=True)
class RetentionPolicy:
    policy_ref: str
    classification: EvidenceClassification
    retain_days: int
    dispose_requires_approval: bool = True

    def __post_init__(self):
        identifier(self.policy_ref, 'policy_ref')
        object.__setattr__(self, 'classification', EvidenceClassification(self.classification))
        if not 1 <= self.retain_days <= 365 * 100:
            raise DomainError('invalid retention period')


@dataclass(frozen=True)
class DisposalCandidate:
    evidence_id: str
    retain_until: datetime
    can_propose_disposal: bool
    explanation: str


def retention_review(objects: Iterable[EvidenceObject], policies: Iterable[RetentionPolicy],
                     as_of: datetime) -> tuple[DisposalCandidate, ...]:
    as_of = as_utc(as_of)
    objects = unique_by(objects, lambda o: o.evidence_id)
    policies = unique_by(policies, lambda p: p.policy_ref)
    policy_by_ref = {p.policy_ref: p for p in policies}
    result = []
    for obj in objects:
        if obj.retention_policy_ref not in policy_by_ref:
            raise DomainError('missing evidence retention policy')
        policy = policy_by_ref[obj.retention_policy_ref]
        if policy.classification != obj.classification:
            raise DomainError('retention policy does not match evidence classification')
        deadline = obj.created_at + timedelta(days=policy.retain_days)
        eligible = as_of > deadline and not obj.legal_hold
        reason = ('LEGAL_HOLD' if obj.legal_hold else
                  'RETENTION_PERIOD_ACTIVE' if as_of <= deadline else
                  'REVIEW_REQUIRED_BEFORE_DISPOSAL')
        result.append(DisposalCandidate(obj.evidence_id, deadline, eligible, reason))
    return tuple(sorted(result, key=lambda r: (r.retain_until, r.evidence_id)))


@dataclass(frozen=True)
class DisclosureRequest:
    request_id: str
    recipient_id: str
    purpose: str
    requested_at: datetime
    requested_evidence_ids: tuple[str, ...]
    approved_by: str
    second_approver: str
    maximum_classification: EvidenceClassification

    def __post_init__(self):
        for name in ('request_id', 'recipient_id', 'approved_by', 'second_approver'):
            identifier(getattr(self, name), name)
        if self.approved_by == self.second_approver:
            raise DomainError('independent disclosure authorizations required')
        if not self.purpose.strip():
            raise DomainError('disclosure purpose required')
        object.__setattr__(self, 'requested_at', as_utc(self.requested_at))
        object.__setattr__(self, 'maximum_classification', EvidenceClassification(self.maximum_classification))
        if not self.requested_evidence_ids:
            raise DomainError('disclosure request contains no evidence')
        if len(set(self.requested_evidence_ids)) != len(self.requested_evidence_ids):
            raise DomainError('duplicate evidence references in disclosure request')


def disclosure_manifest(request: DisclosureRequest,
                        objects: Iterable[EvidenceObject]) -> dict[str, object]:
    objects = unique_by(objects, lambda e: e.evidence_id)
    by_id = {e.evidence_id: e for e in objects}
    rank = {x: i for i, x in enumerate(EvidenceClassification)}
    allowed, denied = [], []
    for evidence_id in request.requested_evidence_ids:
        obj = by_id.get(evidence_id)
        if obj is None:
            denied.append((evidence_id, 'NOT_FOUND'))
            continue
        if rank[obj.classification] > rank[request.maximum_classification]:
            denied.append((evidence_id, 'CLASSIFICATION_RESTRICTED'))
            continue
        if obj.created_at > request.requested_at:
            denied.append((evidence_id, 'EVIDENCE_NOT_YET_CREATED'))
            continue
        allowed.append((evidence_id, obj.sha256_hex, obj.size_bytes))
    return {'request_id': request.request_id, 'recipient_ref': request.recipient_id,
            'approved_count': len(allowed), 'denied_count': len(denied),
            'evidence_digests': tuple(allowed), 'exclusions': tuple(denied),
            'does_not_transfer_file_bytes': True}


def sha256_blob(blob: bytes, *, max_bytes: int = 32_000_000) -> str:
    if not isinstance(blob, bytes) or len(blob) > max_bytes:
        raise DomainError('evidence digest input must be bounded bytes')
    return hashlib.sha256(blob).hexdigest()


def verify_object_bytes(obj: EvidenceObject, blob: bytes) -> bool:
    if len(blob) != obj.size_bytes:
        return False
    return hmac.compare_digest(sha256_blob(blob), obj.sha256_hex)
