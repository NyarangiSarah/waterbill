"""Post-delivery tracking of water project outcomes against approved baselines.

Financial, social and volumetric benefits are never inferred from spending or
construction completion; independently verified outcome evidence is required.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, decimal_number, identifier, unique_by


class BenefitDirection(str, Enum):
    INCREASE = 'increase'
    DECREASE = 'decrease'
    RANGE = 'range'


@dataclass(frozen=True)
class ExpectedBenefit:
    benefit_id: str
    project_id: str
    outcome_code: str
    unit: str
    baseline_value: Decimal
    target_value: Decimal
    approval_date: date
    target_date: date
    evidence_ref: str
    owner_id: str
    direction: BenefitDirection
    tolerance: Decimal = Decimal('0')

    def __post_init__(self):
        for name in ('benefit_id', 'project_id', 'outcome_code', 'unit',
                     'evidence_ref', 'owner_id'):
            identifier(getattr(self, name), name)
        for name in ('approval_date', 'target_date'):
            object.__setattr__(self, name, as_date(getattr(self, name)))
        if self.target_date < self.approval_date:
            raise DomainError('benefit target date precedes approved baseline')
        for name in ('baseline_value', 'target_value', 'tolerance'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name, negative=True))
        if self.tolerance < 0:
            raise DomainError('benefit tolerance cannot be negative')
        object.__setattr__(self, 'direction', BenefitDirection(self.direction))


@dataclass(frozen=True)
class OutcomeMeasurement:
    observation_id: str
    benefit_id: str
    observed_on: date
    value: Decimal
    source_ref: str
    collected_by: str
    independently_reviewed_by: str
    quality: str

    def __post_init__(self):
        for name in ('observation_id', 'benefit_id', 'source_ref',
                     'collected_by', 'independently_reviewed_by'):
            identifier(getattr(self, name), name)
        if self.collected_by == self.independently_reviewed_by:
            raise DomainError('benefit outcome observation requires separate reviewer')
        object.__setattr__(self, 'observed_on', as_date(self.observed_on))
        object.__setattr__(self, 'value', decimal_number(self.value, field='value', negative=True))
        if self.quality not in {'verified', 'provisional', 'invalid'}:
            raise DomainError('unsupported outcome observation quality')


@dataclass(frozen=True)
class AttributionEvidence:
    evidence_id: str
    benefit_id: str
    observed_on: date
    factor: str
    influence: str
    evidence_ref: str
    reviewed_by: str

    def __post_init__(self):
        for name in ('evidence_id', 'benefit_id', 'factor', 'evidence_ref', 'reviewed_by'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'observed_on', as_date(self.observed_on))
        if self.influence not in {'positive', 'negative', 'uncertain'}:
            raise DomainError('unsupported benefit attribution influence')


@dataclass(frozen=True)
class BenefitAssessment:
    benefit_id: str
    project_id: str
    as_of: date
    baseline: Decimal
    target: Decimal
    verified_actual: Decimal | None
    measured_change: Decimal | None
    target_met: bool | None
    percent_progress: Decimal | None
    attribution_review_count: int
    findings: tuple[str, ...]


def assess_benefit(benefit: ExpectedBenefit,
                   observations: Iterable[OutcomeMeasurement],
                   attribution: Iterable[AttributionEvidence],
                   *, as_of: date) -> BenefitAssessment:
    as_of = as_date(as_of)
    observations = unique_by(observations, lambda o: o.observation_id)
    attribution = unique_by(attribution, lambda a: a.evidence_id)
    if any(o.benefit_id != benefit.benefit_id for o in observations):
        raise DomainError('outcome observation references another benefit')
    if any(a.benefit_id != benefit.benefit_id for a in attribution):
        raise DomainError('attribution refers to different benefit')
    valid = [o for o in observations if o.quality == 'verified' and
             benefit.approval_date <= o.observed_on <= as_of]
    recent = max(valid, key=lambda o: (o.observed_on, o.observation_id)) if valid else None
    actual = recent.value if recent else None
    findings = []
    if actual is None:
        findings.append('NO_INDEPENDENTLY_VERIFIED_OUTCOME')
    if any(o.quality != 'verified' for o in observations):
        findings.append('PROVISIONAL_OR_INVALID_OUTCOME_EVIDENCE_EXCLUDED')
    if not attribution:
        findings.append('NO_REVIEWED_ATTRIBUTION_FACTORS')
    if as_of > benefit.target_date and not recent:
        findings.append('POST_TARGET_DATE_WITHOUT_OUTCOME_VERIFICATION')
    changed = actual - benefit.baseline_value if actual is not None else None
    if actual is None:
        met = None
    elif benefit.direction == BenefitDirection.INCREASE:
        met = actual >= benefit.target_value - benefit.tolerance
    elif benefit.direction == BenefitDirection.DECREASE:
        met = actual <= benefit.target_value + benefit.tolerance
    else:
        met = abs(actual - benefit.target_value) <= benefit.tolerance
    span = benefit.target_value - benefit.baseline_value
    progress = changed * 100 / span if changed is not None and span != 0 else None
    if progress is None and changed is not None:
        findings.append('ZERO_BASELINE_TARGET_SPAN')
    return BenefitAssessment(benefit.benefit_id, benefit.project_id, as_of,
                             benefit.baseline_value, benefit.target_value, actual,
                             changed, met, progress,
                             sum(a.observed_on <= as_of for a in attribution), tuple(findings))


@dataclass(frozen=True)
class BenefitReviewWindow:
    project_id: str
    expected_benefits: int
    verified_benefits: int
    targets_met: int
    targets_not_met: int
    targets_unknown: int
    overdue_outcome_reviews: tuple[str, ...]
    warning_codes: tuple[str, ...]


def project_benefit_review(project_id: str, expected: Iterable[ExpectedBenefit],
                           assessments: Iterable[BenefitAssessment],
                           *, as_of: date) -> BenefitReviewWindow:
    identifier(project_id, 'project_id')
    as_of = as_date(as_of)
    expected = unique_by(expected, lambda e: e.benefit_id)
    assessments = unique_by(assessments, lambda a: a.benefit_id)
    if any(e.project_id != project_id for e in expected):
        raise DomainError('expected benefit belongs to another project')
    lookup = {a.benefit_id: a for a in assessments}
    if set(lookup) - {e.benefit_id for e in expected}:
        raise DomainError('benefit review references unapproved benefit')
    unknown = [e.benefit_id for e in expected if e.benefit_id not in lookup
               or lookup[e.benefit_id].target_met is None]
    overdue = tuple(sorted(e.benefit_id for e in expected if e.target_date < as_of
                           and e.benefit_id in unknown))
    codes = set(code for a in assessments for code in a.findings)
    if overdue:
        codes.add('OVERDUE_BENEFIT_VERIFICATION')
    return BenefitReviewWindow(project_id, len(expected),
                               sum(a.verified_actual is not None for a in assessments),
                               sum(a.target_met is True for a in assessments),
                               sum(a.target_met is False for a in assessments),
                               len(unknown), overdue, tuple(sorted(codes)))


def benefits_portfolio(reviews: Iterable[BenefitReviewWindow]) -> dict[str, object]:
    reviews = unique_by(reviews, lambda r: r.project_id)
    return {'projects': len(reviews),
            'expected_benefits': sum(r.expected_benefits for r in reviews),
            'verified_benefits': sum(r.verified_benefits for r in reviews),
            'targets_met': sum(r.targets_met for r in reviews),
            'unverified_outcomes': sum(r.targets_unknown for r in reviews),
            'projects_with_overdue_evidence': tuple(sorted(r.project_id for r in reviews
                                                          if r.overdue_outcome_reviews))}
