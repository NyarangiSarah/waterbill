"""Contractor deliverables, insurance, acceptance and retention reconciliation.

Review outputs cannot approve invoices or transfer funds. Acceptance needs
verified field evidence and separation between contractor and owner assessor.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, decimal_number, identifier, money, unique_by


@dataclass(frozen=True)
class Contractor:
    contractor_id: str
    name: str
    supplier_ref: str
    insurance_expires: date
    safety_cert_expires: date
    conflict_status: str

    def __post_init__(self):
        identifier(self.contractor_id, 'contractor_id')
        identifier(self.supplier_ref, 'supplier_ref')
        if not self.name.strip():
            raise DomainError('contractor legal name required')
        object.__setattr__(self, 'insurance_expires', as_date(self.insurance_expires))
        object.__setattr__(self, 'safety_cert_expires', as_date(self.safety_cert_expires))
        if self.conflict_status not in {'clear', 'declared', 'unreviewed'}:
            raise DomainError('invalid supplier conflict declaration')


@dataclass(frozen=True)
class Contract:
    contract_id: str
    contractor_id: str
    project_id: str
    currency: str
    effective_on: date
    valid_until: date
    awarded_amount: Decimal
    retention_percent: Decimal
    scope_evidence_ref: str
    owner_approver_id: str
    contractor_signatory: str

    def __post_init__(self):
        for name in ('contract_id', 'contractor_id', 'project_id', 'currency',
                     'scope_evidence_ref', 'owner_approver_id', 'contractor_signatory'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        object.__setattr__(self, 'valid_until', as_date(self.valid_until))
        if self.valid_until <= self.effective_on:
            raise DomainError('contract end must follow effective date')
        object.__setattr__(self, 'awarded_amount', money(self.awarded_amount))
        retention = decimal_number(self.retention_percent, field='retention_percent')
        if retention > 100:
            raise DomainError('contract retention percentage exceeds 100')
        object.__setattr__(self, 'retention_percent', retention)
        if self.owner_approver_id == self.contractor_signatory:
            raise DomainError('contract signing needs separate parties')


@dataclass(frozen=True)
class Deliverable:
    deliverable_id: str
    contract_id: str
    title: str
    due_on: date
    value: Decimal
    inspection_required: bool
    safety_critical: bool = False

    def __post_init__(self):
        identifier(self.deliverable_id, 'deliverable_id')
        identifier(self.contract_id, 'contract_id')
        if not self.title.strip():
            raise DomainError('deliverable title required')
        object.__setattr__(self, 'due_on', as_date(self.due_on))
        object.__setattr__(self, 'value', money(self.value))


@dataclass(frozen=True)
class ContractorSubmission:
    submission_id: str
    deliverable_id: str
    submitted_on: date
    submitted_by: str
    evidence_ref: str
    claimed_completion_percent: Decimal

    def __post_init__(self):
        for name in ('submission_id', 'deliverable_id', 'submitted_by', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'submitted_on', as_date(self.submitted_on))
        pct = decimal_number(self.claimed_completion_percent, field='completion')
        if pct > 100:
            raise DomainError('contractor completion above 100 percent')
        object.__setattr__(self, 'claimed_completion_percent', pct)


@dataclass(frozen=True)
class OwnerAcceptance:
    acceptance_id: str
    submission_id: str
    inspected_on: date
    inspector_id: str
    authorizer_id: str
    accepted_percent: Decimal
    evidence_ref: str
    defects: tuple[str, ...] = ()

    def __post_init__(self):
        for name in ('acceptance_id', 'submission_id', 'inspector_id',
                     'authorizer_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        if self.inspector_id == self.authorizer_id:
            raise DomainError('contract owner acceptance must be independent')
        object.__setattr__(self, 'inspected_on', as_date(self.inspected_on))
        accepted = decimal_number(self.accepted_percent, field='accepted_percent')
        if accepted > 100:
            raise DomainError('accepted completion above 100 percent')
        object.__setattr__(self, 'accepted_percent', accepted)
        if self.defects and self.accepted_percent == 100:
            raise DomainError('full acceptance with unresolved defects')
        for defect in self.defects:
            identifier(defect, 'defect_id')


@dataclass(frozen=True)
class ContractVariation:
    variation_id: str
    contract_id: str
    requested_on: date
    amount_change: Decimal
    reason_ref: str
    owner_approval: str
    financial_approval: str
    approved_on: date | None = None

    def __post_init__(self):
        for name in ('variation_id', 'contract_id', 'reason_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'requested_on', as_date(self.requested_on))
        object.__setattr__(self, 'amount_change', money(self.amount_change, negative=True))
        if self.approved_on is not None:
            object.__setattr__(self, 'approved_on', as_date(self.approved_on))
            if self.approved_on < self.requested_on:
                raise DomainError('variation approved before request')
            if not self.owner_approval or not self.financial_approval:
                raise DomainError('approved variation needs financial and owner review')
            if self.owner_approval == self.financial_approval:
                raise DomainError('independent contract variation approvals required')


@dataclass(frozen=True)
class DeliverableDecision:
    deliverable_id: str
    accepted_percent: Decimal
    accepted_value: Decimal
    pending_value: Decimal
    findings: tuple[str, ...]


def review_deliverables(deliverables: Iterable[Deliverable],
                        submissions: Iterable[ContractorSubmission],
                        acceptances: Iterable[OwnerAcceptance],
                        *, as_of: date) -> tuple[DeliverableDecision, ...]:
    as_of = as_date(as_of)
    deliverables = unique_by(deliverables, lambda r: r.deliverable_id)
    submissions = unique_by(submissions, lambda r: r.submission_id)
    acceptances = unique_by(acceptances, lambda r: r.acceptance_id)
    subs_by_id = {s.submission_id: s for s in submissions}
    known = {d.deliverable_id: d for d in deliverables}
    by_deliverable = defaultdict(list)
    for acceptance in acceptances:
        if acceptance.submission_id not in subs_by_id:
            raise DomainError('owner acceptance references missing contractor submission')
        submission = subs_by_id[acceptance.submission_id]
        if submission.deliverable_id not in known:
            raise DomainError('contractor submission references unknown deliverable')
        if acceptance.inspected_on < submission.submitted_on:
            raise DomainError('contractor deliverable accepted before submission')
        if acceptance.accepted_percent > submission.claimed_completion_percent:
            raise DomainError('accepted progress exceeds contractor claim')
        if acceptance.inspected_on <= as_of:
            by_deliverable[submission.deliverable_id].append(acceptance)
    output = []
    for d in deliverables:
        accepted = by_deliverable[d.deliverable_id]
        accepted.sort(key=lambda a: (a.inspected_on, a.acceptance_id))
        pct = accepted[-1].accepted_percent if accepted else Decimal('0')
        for prev, later in zip(accepted, accepted[1:]):
            if later.accepted_percent < prev.accepted_percent:
                raise DomainError('cumulative deliverable acceptance regressed')
        findings = []
        if not accepted and d.due_on < as_of:
            findings.append('OVERDUE_WITHOUT_INSPECTED_ACCEPTANCE')
        if d.safety_critical and pct == 100 and any(a.defects for a in accepted):
            findings.append('SAFETY_CRITICAL_DEFECT_REQUIRES_REVIEW')
        value = money(d.value * pct / Decimal('100'))
        output.append(DeliverableDecision(d.deliverable_id, pct, value,
                                          d.value - value, tuple(findings)))
    return tuple(output)


@dataclass(frozen=True)
class ContractFinancialReview:
    contract_id: str
    awarded_amount: Decimal
    approved_variations: Decimal
    accepted_value: Decimal
    retention: Decimal
    payable_cap: Decimal
    unapproved_variations: int
    findings: tuple[str, ...]


def contract_financial_review(contract: Contract, contractor: Contractor,
                              deliverables: Sequence[Deliverable],
                              decisions: Sequence[DeliverableDecision],
                              variations: Sequence[ContractVariation],
                              *, as_of: date) -> ContractFinancialReview:
    as_of = as_date(as_of)
    if contractor.contractor_id != contract.contractor_id:
        raise DomainError('contractor ID mismatch')
    if any(d.contract_id != contract.contract_id for d in deliverables):
        raise DomainError('deliverables outside target contract')
    if any(v.contract_id != contract.contract_id for v in variations):
        raise DomainError('variations outside target contract')
    decisions = unique_by(decisions, lambda r: r.deliverable_id)
    by_id = {d.deliverable_id: d for d in deliverables}
    if set(d.deliverable_id for d in decisions) != set(by_id):
        raise DomainError('missing deliverable acceptance review')
    total_variations = sum((v.amount_change for v in variations
                            if v.approved_on and v.approved_on <= as_of), Decimal('0'))
    max_amount = contract.awarded_amount + total_variations
    if max_amount < 0:
        raise DomainError('approved contract value cannot be negative')
    accepted = sum((r.accepted_value for r in decisions), Decimal('0'))
    holdback = money(accepted * contract.retention_percent / Decimal('100'))
    findings = []
    if accepted > max_amount:
        findings.append('ACCEPTED_VALUE_EXCEEDS_APPROVED_CONTRACT')
    if contractor.insurance_expires < as_of:
        findings.append('CONTRACTOR_INSURANCE_EXPIRED')
    if contractor.safety_cert_expires < as_of:
        findings.append('CONTRACTOR_SAFETY_CERT_EXPIRED')
    if contractor.conflict_status != 'clear':
        findings.append('UNRESOLVED_CONFLICT_REVIEW')
    if not contract.effective_on <= as_of <= contract.valid_until:
        findings.append('CONTRACT_OUTSIDE_EFFECTIVE_PERIOD')
    return ContractFinancialReview(contract.contract_id, contract.awarded_amount, total_variations,
                                   money(accepted), holdback, money(max(0, min(accepted - holdback, max_amount))),
                                   sum(v.approved_on is None for v in variations), tuple(findings))
