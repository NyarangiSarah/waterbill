"""Operational risk register, control tests and overdue treatment monitoring.

Scores are internal ordinal planning aids, not a replacement for safety or
financial risk approvals. Human risk owners supply likelihood and impact.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, identifier, unique_by


class RiskDomain(str, Enum):
    WATER_QUALITY = 'water_quality'
    SERVICE_CONTINUITY = 'service_continuity'
    CYBERSECURITY = 'cybersecurity'
    FINANCE = 'finance'
    SUPPLY_CHAIN = 'supply_chain'
    STAFF_SAFETY = 'staff_safety'
    ENVIRONMENT = 'environment'


@dataclass(frozen=True)
class Risk:
    risk_id: str
    owner_branch: str
    domain: RiskDomain
    title: str
    identified_on: date
    likelihood: int
    impact: int
    owner_id: str
    evidence_ref: str
    appetite_score: int
    closed_on: date | None = None

    def __post_init__(self):
        for name in ('risk_id', 'owner_branch', 'owner_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'domain', RiskDomain(self.domain))
        object.__setattr__(self, 'identified_on', as_date(self.identified_on))
        if not self.title.strip():
            raise DomainError('risk needs a title')
        if not 1 <= self.likelihood <= 5 or not 1 <= self.impact <= 5:
            raise DomainError('ordinal impact and likelihood must be 1 to 5')
        if not 1 <= self.appetite_score <= 25:
            raise DomainError('risk appetite must be between 1 and 25')
        if self.closed_on is not None:
            object.__setattr__(self, 'closed_on', as_date(self.closed_on))
            if self.closed_on < self.identified_on:
                raise DomainError('risk closed before identification')

    @property
    def inherent_score(self) -> int:
        return self.likelihood * self.impact


@dataclass(frozen=True)
class Control:
    control_id: str
    risk_id: str
    control_owner_id: str
    name: str
    design_effectiveness: int
    implementation_evidence: str
    testing_interval_days: int
    commissioned_on: date

    def __post_init__(self):
        for name in ('control_id', 'risk_id', 'control_owner_id', 'implementation_evidence'):
            identifier(getattr(self, name), name)
        if not self.name.strip():
            raise DomainError('risk control requires a name')
        if not 0 <= self.design_effectiveness <= 5:
            raise DomainError('control design effectiveness must be zero to five')
        if not 1 <= self.testing_interval_days <= 3650:
            raise DomainError('invalid control testing frequency')
        object.__setattr__(self, 'commissioned_on', as_date(self.commissioned_on))


@dataclass(frozen=True)
class ControlTest:
    test_id: str
    control_id: str
    occurred_on: date
    tested_by: str
    outcome: str
    evidence_ref: str
    corrective_action_ref: str = ''

    def __post_init__(self):
        for name in ('test_id', 'control_id', 'tested_by', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'occurred_on', as_date(self.occurred_on))
        if self.outcome not in {'pass', 'partial', 'fail', 'not_testable'}:
            raise DomainError('unsupported control testing outcome')
        if self.outcome != 'pass' and not self.corrective_action_ref:
            raise DomainError('nonpassing control test requires corrective action reference')
        if self.corrective_action_ref:
            identifier(self.corrective_action_ref, 'corrective_action_ref')


@dataclass(frozen=True)
class Treatment:
    treatment_id: str
    risk_id: str
    owner_id: str
    due_on: date
    state: str
    estimated_reduction: int
    evidence_ref: str
    completed_on: date | None = None

    def __post_init__(self):
        for name in ('treatment_id', 'risk_id', 'owner_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'due_on', as_date(self.due_on))
        if self.state not in {'open', 'in_progress', 'verified', 'cancelled'}:
            raise DomainError('unsupported treatment status')
        if not 0 <= self.estimated_reduction <= 25:
            raise DomainError('treatment reduction outside ordinal score range')
        if self.completed_on is not None:
            object.__setattr__(self, 'completed_on', as_date(self.completed_on))
        if self.state == 'verified' and not self.completed_on:
            raise DomainError('verified treatment requires a completion date')


@dataclass(frozen=True)
class RiskAssessment:
    risk_id: str
    inherent_score: int
    effective_controls: tuple[str, ...]
    failed_controls: tuple[str, ...]
    stale_controls: tuple[str, ...]
    estimated_residual_score: int
    above_appetite: bool
    overdue_treatments: tuple[str, ...]
    warnings: tuple[str, ...]


def assess_risk(risk: Risk, controls: Iterable[Control], tests: Iterable[ControlTest],
                treatments: Iterable[Treatment], *, as_of: date) -> RiskAssessment:
    as_of = as_date(as_of)
    controls = unique_by(controls, lambda c: c.control_id)
    tests = unique_by(tests, lambda t: t.test_id)
    treatments = unique_by(treatments, lambda t: t.treatment_id)
    if any(c.risk_id != risk.risk_id for c in controls):
        raise DomainError('control belongs to unrelated risk')
    if any(t.risk_id != risk.risk_id for t in treatments):
        raise DomainError('treatment belongs to unrelated risk')
    by_control = {c.control_id: c for c in controls}
    by_tests = defaultdict(list)
    for test in tests:
        if test.control_id not in by_control:
            raise DomainError('control test references unknown control')
        if test.occurred_on <= as_of:
            by_tests[test.control_id].append(test)
    effective, failed, stale = [], [], []
    reduction = 0
    for control in controls:
        candidates = by_tests[control.control_id]
        if not candidates:
            stale.append(control.control_id)
            continue
        last = max(candidates, key=lambda t: (t.occurred_on, t.test_id))
        if (as_of - last.occurred_on).days > control.testing_interval_days:
            stale.append(control.control_id)
        elif last.outcome == 'pass' and last.tested_by != control.control_owner_id:
            effective.append(control.control_id)
            reduction += control.design_effectiveness
        else:
            failed.append(control.control_id)
    residual = max(1, risk.inherent_score - min(reduction, risk.inherent_score - 1))
    overdue = tuple(sorted(t.treatment_id for t in treatments
                           if t.state in {'open', 'in_progress'} and t.due_on < as_of))
    warnings = []
    if not controls:
        warnings.append('NO_RECORDED_CONTROLS')
    if stale:
        warnings.append('STALE_CONTROL_EVIDENCE')
    if failed:
        warnings.append('CONTROL_TEST_FAILURE')
    if overdue:
        warnings.append('OVERDUE_TREATMENTS')
    if residual > risk.appetite_score:
        warnings.append('RISK_ABOVE_APPROVED_APPETITE')
    return RiskAssessment(risk.risk_id, risk.inherent_score, tuple(sorted(effective)),
                          tuple(sorted(failed)), tuple(sorted(stale)), residual,
                          residual > risk.appetite_score, overdue, tuple(warnings))


def risk_portfolio(risks: Iterable[Risk], assessments: Iterable[RiskAssessment]) -> dict[str, object]:
    risks = unique_by(risks, lambda r: r.risk_id)
    assessments = unique_by(assessments, lambda r: r.risk_id)
    lookup = {r.risk_id: r for r in risks}
    by_domain = defaultdict(lambda: {'registered': 0, 'above_appetite': 0})
    for risk in risks:
        by_domain[risk.domain.value]['registered'] += 1
    for assessment in assessments:
        if assessment.risk_id not in lookup:
            raise DomainError('risk assessment references unknown risk')
        by_domain[lookup[assessment.risk_id].domain.value]['above_appetite'] += int(assessment.above_appetite)
    return {'risks': len(risks), 'assessed': len(assessments),
            'domains': dict(sorted(by_domain.items())),
            'unassessed': tuple(sorted(set(lookup) - {a.risk_id for a in assessments}))}
