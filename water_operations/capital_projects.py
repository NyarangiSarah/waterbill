"""Water infrastructure capital-project oversight and earned-value analysis.

All project baselines and expenditure records are external evidence. Forecasts
are advisory and must not be treated as authorized procurement or contract
variations. Scope and budget changes require separate approval evidence.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, decimal_number, identifier, money, unique_by


class ProjectPhase(str, Enum):
    PROPOSED = 'proposed'
    FEASIBILITY = 'feasibility'
    DESIGNED = 'designed'
    PROCURED = 'procured'
    DELIVERY = 'delivery'
    COMMISSIONED = 'commissioned'
    CANCELLED = 'cancelled'


@dataclass(frozen=True)
class CapitalProject:
    project_id: str
    title: str
    sponsor_id: str
    budget_owner: str
    currency: str
    branch_id: str
    started_on: date
    planned_end: date
    approved_budget: Decimal
    contingency: Decimal
    phase: ProjectPhase = ProjectPhase.PROPOSED
    baseline_ref: str = ''

    def __post_init__(self):
        for name in ('project_id', 'sponsor_id', 'budget_owner', 'currency', 'branch_id'):
            identifier(getattr(self, name), name)
        if not self.title.strip() or len(self.title) > 500:
            raise DomainError('project title required')
        object.__setattr__(self, 'started_on', as_date(self.started_on))
        object.__setattr__(self, 'planned_end', as_date(self.planned_end))
        if self.planned_end <= self.started_on:
            raise DomainError('project must have positive planned duration')
        for name in ('approved_budget', 'contingency'):
            object.__setattr__(self, name, money(getattr(self, name)))
        if self.contingency > self.approved_budget:
            raise DomainError('contingency cannot exceed total approved budget')
        object.__setattr__(self, 'phase', ProjectPhase(self.phase))
        if self.baseline_ref:
            identifier(self.baseline_ref, 'baseline_ref')


@dataclass(frozen=True)
class Milestone:
    milestone_id: str
    project_id: str
    description: str
    baseline_start: date
    baseline_end: date
    budgeted_cost: Decimal
    weight: Decimal
    dependency_ids: tuple[str, ...] = ()
    critical: bool = False

    def __post_init__(self):
        identifier(self.milestone_id, 'milestone_id')
        identifier(self.project_id, 'project_id')
        if not self.description.strip():
            raise DomainError('milestone description required')
        object.__setattr__(self, 'baseline_start', as_date(self.baseline_start))
        object.__setattr__(self, 'baseline_end', as_date(self.baseline_end))
        if self.baseline_start > self.baseline_end:
            raise DomainError('milestone ends before it begins')
        object.__setattr__(self, 'budgeted_cost', money(self.budgeted_cost))
        object.__setattr__(self, 'weight', decimal_number(self.weight, field='weight'))
        if self.weight > Decimal('1'):
            raise DomainError('milestone weight above one')
        if self.milestone_id in self.dependency_ids:
            raise DomainError('self-dependent milestone')
        if len(set(self.dependency_ids)) != len(self.dependency_ids):
            raise DomainError('duplicate milestone dependencies')


@dataclass(frozen=True)
class MilestoneProgress:
    progress_id: str
    milestone_id: str
    reported_on: date
    percent_complete: Decimal
    reporter_id: str
    independently_verified_by: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('progress_id', 'milestone_id', 'reporter_id',
                     'independently_verified_by', 'evidence_ref'):
            identifier(getattr(self, name), name)
        if self.reporter_id == self.independently_verified_by:
            raise DomainError('independent progress verification required')
        object.__setattr__(self, 'reported_on', as_date(self.reported_on))
        value = decimal_number(self.percent_complete, field='percent_complete')
        if value > 100:
            raise DomainError('completion above 100 percent')
        object.__setattr__(self, 'percent_complete', value)


@dataclass(frozen=True)
class ProjectExpense:
    expense_id: str
    project_id: str
    milestone_id: str
    incurred_on: date
    amount: Decimal
    category: str
    evidence_ref: str
    posted: bool

    def __post_init__(self):
        for name in ('expense_id', 'project_id', 'milestone_id', 'category', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'incurred_on', as_date(self.incurred_on))
        object.__setattr__(self, 'amount', money(self.amount))
        if not isinstance(self.posted, bool):
            raise DomainError('expense posted flag must be a boolean')


@dataclass(frozen=True)
class ChangeRequest:
    change_id: str
    project_id: str
    requested_on: date
    amount_delta: Decimal
    days_delta: int
    reason_ref: str
    sponsor_approval_id: str = ''
    financial_approval_id: str = ''
    approved_on: date | None = None

    def __post_init__(self):
        for name in ('change_id', 'project_id', 'reason_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'requested_on', as_date(self.requested_on))
        object.__setattr__(self, 'amount_delta', money(self.amount_delta, negative=True))
        if not -3650 <= self.days_delta <= 3650:
            raise DomainError('unreasonable requested schedule variation')
        if self.approved_on is not None:
            object.__setattr__(self, 'approved_on', as_date(self.approved_on))
            if self.approved_on < self.requested_on:
                raise DomainError('change approved before request')
            if not (self.sponsor_approval_id and self.financial_approval_id):
                raise DomainError('approved variation requires both approvers')
            if self.sponsor_approval_id == self.financial_approval_id:
                raise DomainError('sponsor and financial authorizations cannot coincide')


@dataclass(frozen=True)
class EarnedValueReport:
    project_id: str
    as_of: date
    budget_at_completion: Decimal
    planned_value: Decimal
    earned_value: Decimal
    actual_cost: Decimal
    cost_variance: Decimal
    schedule_variance: Decimal
    cost_performance_index: Decimal | None
    schedule_performance_index: Decimal | None
    estimate_at_completion: Decimal | None
    warnings: tuple[str, ...]


def _check_dependencies(milestones: Sequence[Milestone]):
    by_id = {m.milestone_id: m for m in milestones}
    for m in milestones:
        for parent_id in m.dependency_ids:
            if parent_id not in by_id:
                raise DomainError('milestone depends on missing baseline record')
            if by_id[parent_id].baseline_end > m.baseline_start:
                raise DomainError('planned dependency completion after successor starts')
    visiting, visited = set(), set()
    def visit(node):
        if node in visiting:
            raise DomainError('cyclic capital-project baseline')
        if node in visited:
            return
        visiting.add(node)
        for parent in by_id[node].dependency_ids:
            visit(parent)
        visiting.remove(node)
        visited.add(node)
    for m in milestones:
        visit(m.milestone_id)


def earned_value_report(project: CapitalProject, milestones: Iterable[Milestone],
                        progress: Iterable[MilestoneProgress], expenses: Iterable[ProjectExpense],
                        changes: Iterable[ChangeRequest], as_of: date) -> EarnedValueReport:
    as_of = as_date(as_of)
    if as_of < project.started_on:
        raise DomainError('analysis date predates project')
    milestones = unique_by(milestones, lambda m: m.milestone_id)
    progress = unique_by(progress, lambda p: p.progress_id)
    expenses = unique_by(expenses, lambda e: e.expense_id)
    changes = unique_by(changes, lambda c: c.change_id)
    if any(x.project_id != project.project_id for x in (*milestones, *expenses, *changes)):
        raise DomainError('mixed capital-project records')
    _check_dependencies(milestones)
    by_id = {m.milestone_id: m for m in milestones}
    if any(p.milestone_id not in by_id for p in progress):
        raise DomainError('progress references unplanned milestone')
    if any(e.milestone_id not in by_id for e in expenses):
        raise DomainError('expense references unplanned milestone')
    total_baseline = sum((m.budgeted_cost for m in milestones), Decimal('0'))
    if total_baseline > project.approved_budget:
        raise DomainError('milestone budget exceeds approved total')
    latest_progress = {}
    for row in sorted(progress, key=lambda r: (r.reported_on, r.progress_id)):
        if row.reported_on <= as_of:
            previous = latest_progress.get(row.milestone_id)
            if previous and row.percent_complete < previous.percent_complete:
                raise DomainError('verified milestone progress regressed')
            latest_progress[row.milestone_id] = row
    planned = Decimal('0')
    earned = Decimal('0')
    for m in milestones:
        duration = max(1, (m.baseline_end - m.baseline_start).days)
        elapsed = max(0, (as_of - m.baseline_start).days)
        baseline_fraction = min(Decimal('1'), Decimal(elapsed) / Decimal(duration))
        planned += m.budgeted_cost * baseline_fraction
        actual_pct = latest_progress[m.milestone_id].percent_complete if m.milestone_id in latest_progress else 0
        earned += m.budgeted_cost * Decimal(actual_pct) / 100
    spent = sum((e.amount for e in expenses if e.incurred_on <= as_of and e.posted), Decimal('0'))
    approved_delta = sum((c.amount_delta for c in changes if c.approved_on and c.approved_on <= as_of), Decimal('0'))
    budget = project.approved_budget + approved_delta
    if budget < 0:
        raise DomainError('approved variations yield negative overall budget')
    cpi = earned / spent if spent > 0 else None
    spi = earned / planned if planned > 0 else None
    eac = budget / cpi if cpi and cpi > 0 else None
    warnings = []
    if spent > earned:
        warnings.append('COST_OVERRUN_AGAINST_VERIFIED_PROGRESS')
    if earned < planned:
        warnings.append('BEHIND_BASELINE')
    if any(c.approved_on is None for c in changes):
        warnings.append('UNAPPROVED_CHANGE_REQUESTS_EXCLUDED')
    if any(not e.posted for e in expenses):
        warnings.append('UNPOSTED_EXPENSES_EXCLUDED')
    return EarnedValueReport(project.project_id, as_of, budget, money(planned), money(earned),
                             money(spent), money(earned - spent), money(earned - planned),
                             cpi, spi, money(eac) if eac is not None else None, tuple(warnings))


def project_portfolio(projects: Iterable[CapitalProject], reports: Iterable[EarnedValueReport]) -> dict[str, object]:
    projects = unique_by(projects, lambda p: p.project_id)
    reports = unique_by(reports, lambda r: r.project_id)
    known = {p.project_id: p for p in projects}
    total_budget = defaultdict(lambda: Decimal('0'))
    total_spent = defaultdict(lambda: Decimal('0'))
    warnings = defaultdict(int)
    for report in reports:
        if report.project_id not in known:
            raise DomainError('earned-value report targets unknown project')
        currency = known[report.project_id].currency
        total_budget[currency] += report.budget_at_completion
        total_spent[currency] += report.actual_cost
        for warning in report.warnings:
            warnings[warning] += 1
    return {'projects': len(projects), 'reviewed': len(reports),
            'budget_by_currency': dict(sorted(total_budget.items())),
            'spent_by_currency': dict(sorted(total_spent.items())),
            'warnings': dict(sorted(warnings.items())),
            'unreviewed': tuple(sorted(set(known) - {r.project_id for r in reports}))}
