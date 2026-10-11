"""Infrastructure asset registers, inspections, lifecycle and work prioritization.

This module generates advisory plans, never modifies the installed asset
registry or dispatches field crews. Condition scores are not engineering
certification; safety-critical work always requires on-site assessment.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum
from statistics import median
from typing import Iterable, Mapping, Sequence

from .common import DomainError, as_date, bounded_int, decimal_number, identifier, money, unique_by


class Condition(str, Enum):
    EXCELLENT = 'excellent'
    GOOD = 'good'
    FAIR = 'fair'
    POOR = 'poor'
    CRITICAL = 'critical'
    UNKNOWN = 'unknown'


class Priority(str, Enum):
    ROUTINE = 'routine'
    ELEVATED = 'elevated'
    URGENT = 'urgent'
    IMMEDIATE_REVIEW = 'immediate_review'


CONDITION_POINTS = {
    Condition.EXCELLENT: 0, Condition.GOOD: 15,
    Condition.FAIR: 35, Condition.POOR: 65,
    Condition.CRITICAL: 90, Condition.UNKNOWN: 50,
}


@dataclass(frozen=True)
class Asset:
    asset_id: str
    kind: str
    zone_id: str
    installed_on: date
    replacement_cost: Decimal
    planned_life_years: int
    criticality: int
    condition: Condition = Condition.UNKNOWN
    failure_count: int = 0
    manufacturer: str = ''
    model: str = ''
    warranty_until: date | None = None
    retired_on: date | None = None

    def __post_init__(self):
        for field in ('asset_id', 'kind', 'zone_id'):
            identifier(getattr(self, field), field)
        if self.kind not in {'pipe', 'valve', 'pump', 'meter', 'reservoir', 'sensor',
                             'control_panel', 'filter', 'generator', 'vehicle'}:
            raise DomainError('asset kind unsupported')
        object.__setattr__(self, 'installed_on', as_date(self.installed_on))
        if self.warranty_until is not None:
            object.__setattr__(self, 'warranty_until', as_date(self.warranty_until))
        if self.retired_on is not None:
            object.__setattr__(self, 'retired_on', as_date(self.retired_on))
            if self.retired_on < self.installed_on:
                raise DomainError('retirement predates installation')
        object.__setattr__(self, 'replacement_cost', money(self.replacement_cost))
        bounded_int(self.planned_life_years, field='planned_life_years', low=1, high=150)
        bounded_int(self.criticality, field='criticality', low=1, high=5)
        bounded_int(self.failure_count, field='failure_count', low=0, high=100000)
        if self.warranty_until is not None and self.warranty_until < self.installed_on:
            raise DomainError('warranty predates installation')
        if not isinstance(self.condition, Condition):
            try:
                object.__setattr__(self, 'condition', Condition(self.condition))
            except (ValueError, TypeError) as exc:
                raise DomainError('invalid asset condition') from exc


@dataclass(frozen=True)
class Inspection:
    inspection_id: str
    asset_id: str
    occurred_on: date
    inspector_id: str
    observed_condition: Condition
    findings: tuple[str, ...] = ()
    evidence_ref: str = ''
    unsafe_to_operate: bool = False

    def __post_init__(self):
        for name in ('inspection_id', 'asset_id', 'inspector_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'occurred_on', as_date(self.occurred_on))
        try:
            object.__setattr__(self, 'observed_condition', Condition(self.observed_condition))
        except (ValueError, TypeError) as exc:
            raise DomainError('invalid observed condition') from exc
        if self.observed_condition == Condition.UNKNOWN:
            raise DomainError('inspection must assign a measured condition')
        if self.unsafe_to_operate and not self.evidence_ref:
            raise DomainError('unsafe condition requires evidence reference')
        if self.evidence_ref:
            identifier(self.evidence_ref, 'evidence_ref')
        if any(not isinstance(finding, str) or not finding.strip() for finding in self.findings):
            raise DomainError('inspection findings must be nonempty strings')


@dataclass(frozen=True)
class MaintenanceAction:
    action_id: str
    asset_id: str
    performed_on: date
    kind: str
    cost: Decimal
    downtime_hours: Decimal = Decimal('0')
    corrective: bool = False
    evidence_ref: str = ''

    def __post_init__(self):
        identifier(self.action_id, 'action_id')
        identifier(self.asset_id, 'asset_id')
        identifier(self.kind, 'kind')
        object.__setattr__(self, 'performed_on', as_date(self.performed_on))
        object.__setattr__(self, 'cost', money(self.cost))
        downtime = decimal_number(self.downtime_hours, field='downtime_hours')
        if downtime > 8784:
            raise DomainError('single maintenance event longer than a year')
        object.__setattr__(self, 'downtime_hours', downtime)
        if self.evidence_ref:
            identifier(self.evidence_ref, 'evidence_ref')


@dataclass(frozen=True)
class AssetAssessment:
    asset_id: str
    as_of: date
    effective_condition: Condition
    age_years: Decimal
    design_life_fraction: Decimal
    risk_score: int
    priority: Priority
    latest_inspection: date | None
    inspection_overdue: bool
    warranty_active: bool
    retired: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class PlannedWork:
    asset_id: str
    priority: Priority
    estimated_cost: Decimal
    suggested_action: str
    requires_independent_review: bool
    scheduled_after: date
    score: int
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class PortfolioSummary:
    assets: int
    active_assets: int
    replacement_value: Decimal
    weighted_risk: Decimal
    overdue_inspections: int
    high_priority_assets: tuple[str, ...]
    zone_breakdown: tuple[tuple[str, int, Decimal], ...]


def validate_register(assets: Iterable[Asset], inspections: Iterable[Inspection] = (),
                      actions: Iterable[MaintenanceAction] = ()) -> None:
    asset_map = {a.asset_id: a for a in unique_by(assets, lambda a: a.asset_id)}
    for inspection in unique_by(inspections, lambda x: x.inspection_id):
        if inspection.asset_id not in asset_map:
            raise DomainError('inspection refers to unknown asset')
        if inspection.occurred_on < asset_map[inspection.asset_id].installed_on:
            raise DomainError('inspection predates installation')
    for action in unique_by(actions, lambda x: x.action_id):
        if action.asset_id not in asset_map:
            raise DomainError('maintenance action refers to unknown asset')
        if action.performed_on < asset_map[action.asset_id].installed_on:
            raise DomainError('maintenance predates installation')


def latest_inspection_for(asset_id: str, inspections: Sequence[Inspection],
                          as_of: date) -> Inspection | None:
    candidates = [item for item in inspections
                  if item.asset_id == asset_id and item.occurred_on <= as_of]
    return max(candidates, key=lambda x: (x.occurred_on, x.inspection_id)) if candidates else None


def age_in_years(installed: date, as_of: date) -> Decimal:
    if as_of < installed:
        raise DomainError('assessment predates installation')
    # Day-based age avoids leap-day construction errors in annuity/risk charts.
    return Decimal((as_of - installed).days) / Decimal('365.2425')


def risk_assessment(asset: Asset, inspections: Sequence[Inspection], as_of: date,
                    *, inspection_interval_days: int = 365) -> AssetAssessment:
    as_of = as_date(as_of)
    bounded_int(inspection_interval_days, field='inspection_interval_days', low=1, high=3650)
    age = age_in_years(asset.installed_on, as_of)
    retired = asset.retired_on is not None and asset.retired_on <= as_of
    latest = latest_inspection_for(asset.asset_id, inspections, as_of)
    condition = latest.observed_condition if latest is not None else asset.condition
    elapsed = (as_of - latest.occurred_on).days if latest else (as_of - asset.installed_on).days
    overdue = elapsed > inspection_interval_days and not retired
    unsafe = latest is not None and latest.unsafe_to_operate
    age_ratio = age / Decimal(asset.planned_life_years)
    reasons = []
    condition_points = CONDITION_POINTS[condition]
    if condition in {Condition.POOR, Condition.CRITICAL}:
        reasons.append('condition_deficient')
    if condition == Condition.UNKNOWN:
        reasons.append('condition_unknown')
    if age_ratio >= 1:
        reasons.append('design_life_exceeded')
    if overdue:
        reasons.append('inspection_overdue')
    if asset.failure_count >= 3:
        reasons.append('recurrent_failures')
    if unsafe:
        reasons.append('unsafe_inspection')
    if retired:
        reasons.append('retired')
    # Score intentionally bounded: it is a decision aid, not reliability probability.
    risk = condition_points + min(30, int(age_ratio * 20))
    risk += min(30, asset.failure_count * 6)
    risk += (asset.criticality - 1) * 8
    risk += 10 if overdue else 0
    if unsafe:
        risk = 100
    score = min(100, risk)
    if retired:
        priority = Priority.ROUTINE
    elif unsafe or score >= 85:
        priority = Priority.IMMEDIATE_REVIEW
    elif score >= 65:
        priority = Priority.URGENT
    elif score >= 35:
        priority = Priority.ELEVATED
    else:
        priority = Priority.ROUTINE
    return AssetAssessment(
        asset.asset_id, as_of, condition, age, age_ratio, score,
        priority, latest.occurred_on if latest else None, overdue,
        bool(asset.warranty_until is not None and as_of <= asset.warranty_until),
        retired, tuple(reasons),
    )


def inspection_calendar(assets: Sequence[Asset], inspections: Sequence[Inspection],
                        as_of: date, intervals: Mapping[str, int]) -> tuple[dict, ...]:
    """List inspection dates using verified dates, never guessed inspection rows."""
    as_of = as_date(as_of)
    result = []
    for asset in unique_by(assets, lambda x: x.asset_id):
        if asset.retired_on is not None and asset.retired_on <= as_of:
            continue
        interval = intervals.get(asset.kind)
        if interval is None:
            raise DomainError(f'missing inspection interval for {asset.kind}')
        bounded_int(interval, field='inspection_interval', low=1, high=3650)
        last = latest_inspection_for(asset.asset_id, inspections, as_of)
        basis = last.occurred_on if last else asset.installed_on
        due = basis + timedelta(days=interval)
        result.append({'asset_id': asset.asset_id, 'kind': asset.kind,
                       'last_inspection': last.occurred_on if last else None,
                       'due_on': due, 'days_overdue': max(0, (as_of - due).days),
                       'requires_attention': due < as_of})
    return tuple(sorted(result, key=lambda item: (item['due_on'], item['asset_id'])))


def plan_maintenance(assets: Sequence[Asset], inspections: Sequence[Inspection],
                     *, as_of: date, budget: Decimal,
                     max_items: int = 100,
                     already_planned: Iterable[str] = ()) -> tuple[tuple[PlannedWork, ...], Decimal]:
    """Budget envelope selection only, with transparent greedy ranking.

    An immediate safety review is never silently treated as a funded repair;
    it appears in the plan as a zero-cost review even when budget is exhausted.
    """
    as_of = as_date(as_of)
    budget = money(budget)
    bounded_int(max_items, field='max_items', low=1, high=10000)
    planned = set(already_planned)
    options = []
    for asset in unique_by(assets, lambda x: x.asset_id):
        assessment = risk_assessment(asset, inspections, as_of)
        if assessment.retired or asset.asset_id in planned:
            continue
        if assessment.priority == Priority.IMMEDIATE_REVIEW:
            kind, cost = 'independent_safety_review', Decimal('0')
        elif assessment.priority == Priority.URGENT:
            kind, cost = 'targeted_rehabilitation_review', money(asset.replacement_cost * Decimal('0.15'))
        elif assessment.inspection_overdue or assessment.effective_condition == Condition.UNKNOWN:
            kind, cost = 'condition_inspection', money(min(asset.replacement_cost * Decimal('0.025'), Decimal('5000')))
        else:
            kind, cost = 'planned_preventive_service', money(asset.replacement_cost * Decimal('0.035'))
        options.append(PlannedWork(asset.asset_id, assessment.priority, cost, kind,
                                   kind == 'independent_safety_review', as_of,
                                   assessment.risk_score, assessment.reasons))
    options.sort(key=lambda item: (-item.score, item.estimated_cost, item.asset_id))
    selected = []
    spent = Decimal('0')
    for item in options:
        if len(selected) >= max_items:
            break
        if spent + item.estimated_cost > budget and item.estimated_cost > 0:
            continue
        selected.append(item)
        spent += item.estimated_cost
    return tuple(selected), spent


def maintenance_spend(assets: Sequence[Asset], actions: Iterable[MaintenanceAction],
                      from_date: date, through_date: date) -> tuple[dict, ...]:
    from_date = as_date(from_date)
    through_date = as_date(through_date)
    if through_date < from_date:
        raise DomainError('inverted maintenance report date range')
    lookup = {asset.asset_id: asset for asset in unique_by(assets, lambda x: x.asset_id)}
    totals = defaultdict(lambda: [Decimal('0'), Decimal('0'), 0, 0])
    for action in unique_by(actions, lambda x: x.action_id):
        if action.asset_id not in lookup:
            raise DomainError('action without registered asset')
        if from_date <= action.performed_on <= through_date:
            row = totals[lookup[action.asset_id].zone_id]
            row[0] += action.cost
            row[1] += action.downtime_hours
            row[2] += 1
            row[3] += int(action.corrective)
    return tuple({'zone_id': zone, 'total_cost': money(values[0]),
                  'downtime_hours': values[1], 'actions': values[2],
                  'corrective_actions': values[3]}
                 for zone, values in sorted(totals.items()))


def portfolio_summary(assets: Sequence[Asset], inspections: Sequence[Inspection],
                      as_of: date) -> PortfolioSummary:
    as_of = as_date(as_of)
    unique = unique_by(assets, lambda x: x.asset_id)
    value = Decimal('0')
    risk_numerator = Decimal('0')
    active = 0
    overdue = 0
    important = []
    breakdown = defaultdict(lambda: [0, Decimal('0')])
    for asset in unique:
        assessment = risk_assessment(asset, inspections, as_of)
        if assessment.retired:
            continue
        active += 1
        value += asset.replacement_cost
        risk_numerator += asset.replacement_cost * Decimal(assessment.risk_score)
        overdue += int(assessment.inspection_overdue)
        if assessment.priority in {Priority.URGENT, Priority.IMMEDIATE_REVIEW}:
            important.append(asset.asset_id)
        breakdown[asset.zone_id][0] += 1
        breakdown[asset.zone_id][1] += asset.replacement_cost
    return PortfolioSummary(len(unique), active, money(value),
                            (risk_numerator / value if value else Decimal('0')),
                            overdue, tuple(sorted(important)),
                            tuple((key, count, money(total)) for key, (count, total) in sorted(breakdown.items())))


def asset_lifecycle_cost(asset: Asset, actions: Sequence[MaintenanceAction],
                         as_of: date, *, annual_operating_allowance: Decimal = Decimal('0')) -> dict:
    assessment = risk_assessment(asset, (), as_of)
    annual = money(annual_operating_allowance)
    incurred = sum((item.cost for item in actions
                    if item.asset_id == asset.asset_id and item.performed_on <= as_of), Decimal('0'))
    forecast = money(Decimal(asset.planned_life_years) * annual)
    return {'asset_id': asset.asset_id, 'age_years': assessment.age_years,
            'replacement_cost': asset.replacement_cost, 'documented_maintenance': money(incurred),
            'forecast_operating_allowance': forecast,
            'estimated_life_envelope': asset.replacement_cost + money(incurred) + forecast,
            'note': 'Envelope only: excludes inflation, discounting and unrecorded work'}
