"""Supplier evaluation based on verified delivery, quality and response evidence.

Score weighting must be approved by procurement governance. A score is not a
debarment decision or a substitute for contract dispute procedures.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable, Sequence

from .common import DomainError, as_date, decimal_number, identifier, unique_by


@dataclass(frozen=True)
class Supplier:
    supplier_id: str
    category: str
    registered_on: date
    conflict_review: str
    qualification_expires: date
    branch_scope: str

    def __post_init__(self):
        for name in ('supplier_id', 'category', 'branch_scope'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'registered_on', as_date(self.registered_on))
        object.__setattr__(self, 'qualification_expires', as_date(self.qualification_expires))
        if self.conflict_review not in {'clear', 'declared', 'pending'}:
            raise DomainError('supplier conflict review state invalid')


@dataclass(frozen=True)
class DeliveryRecord:
    delivery_id: str
    supplier_id: str
    promised_on: date
    received_on: date
    accepted_units: Decimal
    rejected_units: Decimal
    order_units: Decimal
    inspection_evidence: str
    approved_by: str

    def __post_init__(self):
        for name in ('delivery_id', 'supplier_id', 'inspection_evidence', 'approved_by'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'promised_on', as_date(self.promised_on))
        object.__setattr__(self, 'received_on', as_date(self.received_on))
        for name in ('accepted_units', 'rejected_units', 'order_units'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.order_units <= 0 or self.accepted_units + self.rejected_units > self.order_units:
            raise DomainError('delivery quantities incompatible with order')


@dataclass(frozen=True)
class SupplierIssue:
    issue_id: str
    supplier_id: str
    opened_on: date
    resolved_on: date | None
    severity: str
    evidence_ref: str
    owner_id: str
    verification_ref: str = ''

    def __post_init__(self):
        for name in ('issue_id', 'supplier_id', 'evidence_ref', 'owner_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'opened_on', as_date(self.opened_on))
        if self.resolved_on:
            object.__setattr__(self, 'resolved_on', as_date(self.resolved_on))
            if self.resolved_on < self.opened_on or not self.verification_ref:
                raise DomainError('resolved issue must have valid date and evidence')
        if self.severity not in {'minor', 'major', 'critical'}:
            raise DomainError('unsupported supplier issue severity')


@dataclass(frozen=True)
class ScoringPolicy:
    policy_id: str
    effective_on: date
    delivery_weight: Decimal
    quality_weight: Decimal
    issue_weight: Decimal
    minimum_deliveries: int

    def __post_init__(self):
        identifier(self.policy_id, 'policy_id')
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        weights = []
        for name in ('delivery_weight', 'quality_weight', 'issue_weight'):
            value = decimal_number(getattr(self, name), field=name)
            object.__setattr__(self, name, value)
            weights.append(value)
        if sum(weights) != 1:
            raise DomainError('supplier score policy weights must sum to one')
        if not 1 <= self.minimum_deliveries <= 10000:
            raise DomainError('invalid supplier scoring sample requirement')


@dataclass(frozen=True)
class SupplierScore:
    supplier_id: str
    delivery_count: int
    on_time_rate: Decimal | None
    accepted_rate: Decimal | None
    unresolved_issues: int
    weighted_score: Decimal | None
    confidence: str
    findings: tuple[str, ...]


def score_supplier(supplier: Supplier, deliveries: Iterable[DeliveryRecord],
                   issues: Iterable[SupplierIssue], policy: ScoringPolicy,
                   *, as_of: date) -> SupplierScore:
    as_of = as_date(as_of)
    deliveries = unique_by(deliveries, lambda d: d.delivery_id)
    issues = unique_by(issues, lambda i: i.issue_id)
    if any(d.supplier_id != supplier.supplier_id for d in deliveries):
        raise DomainError('supplier delivery history mismatch')
    if any(i.supplier_id != supplier.supplier_id for i in issues):
        raise DomainError('supplier issue history mismatch')
    if policy.effective_on > as_of:
        raise DomainError('supplier policy not yet effective')
    relevant = [d for d in deliveries if d.received_on <= as_of]
    n = len(relevant)
    ontime = Decimal(sum(d.received_on <= d.promised_on for d in relevant)) / n if n else None
    accepted = sum((d.accepted_units for d in relevant), Decimal('0'))
    attempted = sum((d.accepted_units + d.rejected_units for d in relevant), Decimal('0'))
    quality = accepted / attempted if attempted else None
    open_issues = [i for i in issues if i.opened_on <= as_of
                   and (i.resolved_on is None or i.resolved_on > as_of)]
    findings = []
    if supplier.qualification_expires < as_of:
        findings.append('QUALIFICATION_EXPIRED')
    if supplier.conflict_review != 'clear':
        findings.append('CONFLICT_REVIEW_REQUIRED')
    if n < policy.minimum_deliveries:
        findings.append('INSUFFICIENT_EVIDENCE')
    if quality is None or ontime is None:
        findings.append('NO_VERIFIED_DELIVERY_METRICS')
    if findings:
        score = None
        confidence = 'insufficient'
    else:
        issue_score = max(Decimal('0'), Decimal('1') - Decimal(len(open_issues)) / Decimal(max(1, n)))
        score = ((ontime * policy.delivery_weight + quality * policy.quality_weight +
                  issue_score * policy.issue_weight) * Decimal('100')).quantize(Decimal('.01'))
        confidence = 'sampled'
    return SupplierScore(supplier.supplier_id, n, ontime, quality,
                         len(open_issues), score, confidence, tuple(findings))


def compare_suppliers(scores: Iterable[SupplierScore], suppliers: Iterable[Supplier]) -> dict[str, object]:
    scores = unique_by(scores, lambda s: s.supplier_id)
    suppliers = unique_by(suppliers, lambda s: s.supplier_id)
    known = {s.supplier_id: s for s in suppliers}
    if any(s.supplier_id not in known for s in scores):
        raise DomainError('supplier score references unknown supplier')
    by_category = defaultdict(list)
    for score in scores:
        by_category[known[score.supplier_id].category].append(score)
    comparison = {}
    for category, group in by_category.items():
        ranked = sorted((x for x in group if x.weighted_score is not None),
                        key=lambda s: (-s.weighted_score, s.supplier_id))
        comparison[category] = {'scored_suppliers': len(ranked),
                                'excluded_for_review': tuple(sorted(x.supplier_id for x in group
                                                                  if x.weighted_score is None)),
                                'advisory_score_order': tuple(x.supplier_id for x in ranked)}
    return dict(sorted(comparison.items()))
