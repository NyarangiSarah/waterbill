"""Reservoir supply horizon and demand-curtailment scenario comparisons.

Hydrological forecasts, ecological flow needs and policy restrictions must
be provided by qualified planners; this does not order water rationing.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, decimal_number, identifier, unique_by


@dataclass(frozen=True)
class SupplyForecastDay:
    zone_id: str
    forecast_date: date
    predicted_inflow_m3: Decimal
    baseline_demand_m3: Decimal
    environmental_reserve_m3: Decimal
    forecast_quality: str
    source_ref: str

    def __post_init__(self):
        identifier(self.zone_id, 'zone_id')
        identifier(self.source_ref, 'source_ref')
        object.__setattr__(self, 'forecast_date', as_date(self.forecast_date))
        for name in ('predicted_inflow_m3', 'baseline_demand_m3', 'environmental_reserve_m3'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.forecast_quality not in {'verified_inputs', 'provisional', 'unknown'}:
            raise DomainError('supply forecast quality must be explicit')


@dataclass(frozen=True)
class DroughtPolicy:
    policy_id: str
    zone_id: str
    effective_on: date
    minimum_storage_m3: Decimal
    initial_storage_m3: Decimal
    maximum_storage_m3: Decimal
    alert_days_of_supply: int
    critical_days_of_supply: int
    policy_evidence_ref: str

    def __post_init__(self):
        for name in ('policy_id', 'zone_id', 'policy_evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        for name in ('minimum_storage_m3', 'initial_storage_m3', 'maximum_storage_m3'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if not 0 <= self.minimum_storage_m3 <= self.initial_storage_m3 <= self.maximum_storage_m3:
            raise DomainError('drought storage bounds inconsistent')
        if not 1 <= self.critical_days_of_supply <= self.alert_days_of_supply <= 365:
            raise DomainError('drought horizon alert thresholds invalid')


@dataclass(frozen=True)
class DemandIntervention:
    intervention_id: str
    zone_id: str
    effective_on: date
    reduction_fraction: Decimal
    max_duration_days: int
    evidence_ref: str
    approved_by: str
    voluntarily_adopted: bool = False

    def __post_init__(self):
        for name in ('intervention_id', 'zone_id', 'evidence_ref', 'approved_by'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        fraction = decimal_number(self.reduction_fraction, field='reduction_fraction')
        if fraction > 1:
            raise DomainError('demand reduction fraction above 100 percent')
        object.__setattr__(self, 'reduction_fraction', fraction)
        if not 1 <= self.max_duration_days <= 3650:
            raise DomainError('invalid intervention duration')


@dataclass(frozen=True)
class DroughtProjectionDay:
    day: date
    starting_volume_m3: Decimal
    forecast_inflow_m3: Decimal
    adjusted_demand_m3: Decimal
    environmental_reserve_m3: Decimal
    ending_volume_m3: Decimal
    unmet_water_m3: Decimal
    below_minimum: bool
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class DroughtProjection:
    zone_id: str
    policy_id: str
    days: tuple[DroughtProjectionDay, ...]
    first_day_below_minimum: date | None
    ending_volume_m3: Decimal
    total_shortage_m3: Decimal
    input_uncertainty_days: int
    warnings: tuple[str, ...]


def project_drought(policy: DroughtPolicy, days: Iterable[SupplyForecastDay],
                    interventions: Iterable[DemandIntervention],
                    *, start: date) -> DroughtProjection:
    start = as_date(start)
    if start < policy.effective_on:
        raise DomainError('drought policy not effective on projected start date')
    days = unique_by(days, lambda x: (x.zone_id, x.forecast_date))
    interventions = unique_by(interventions, lambda x: x.intervention_id)
    if any(row.zone_id != policy.zone_id for row in days):
        raise DomainError('drought forecast crosses zone boundaries')
    if any(i.zone_id != policy.zone_id for i in interventions):
        raise DomainError('intervention crosses zone boundaries')
    ordered = sorted(days, key=lambda d: d.forecast_date)
    if len(ordered) > 3650:
        raise DomainError('drought horizon exceeds supported limits')
    if any(row.forecast_date != start + timedelta(days=index)
           for index, row in enumerate(ordered)):
        raise DomainError('drought forecast must contain contiguous calendar days')
    volume = policy.initial_storage_m3
    output = []
    first_below = None
    shortage = Decimal('0')
    uncertain = 0
    for row in ordered:
        warnings = []
        if row.forecast_quality != 'verified_inputs':
            uncertain += 1
            warnings.append('FORECAST_INPUTS_PROVISIONAL')
        applicable = [i for i in interventions if i.voluntarily_adopted and
                      i.effective_on <= row.forecast_date < i.effective_on + timedelta(days=i.max_duration_days)]
        # Overlapping demand reductions are not cumulative; choose the largest
        # separately authorized intervention to prevent implausible reductions.
        fraction = max((i.reduction_fraction for i in applicable), default=Decimal('0'))
        demand = row.baseline_demand_m3 * (1 - fraction)
        usable = max(Decimal('0'), volume + row.predicted_inflow_m3 - row.environmental_reserve_m3)
        supplied = min(usable, demand)
        unmet = demand - supplied
        next_volume = min(policy.maximum_storage_m3, max(Decimal('0'), usable - supplied))
        below = next_volume < policy.minimum_storage_m3
        if below and first_below is None:
            first_below = row.forecast_date
        if unmet:
            warnings.append('PROJECTED_UNMET_DEMAND')
        if below:
            warnings.append('FORECAST_STORAGE_BELOW_CONFIGURED_MINIMUM')
        output.append(DroughtProjectionDay(row.forecast_date, volume, row.predicted_inflow_m3,
                                           demand, row.environmental_reserve_m3, next_volume,
                                           unmet, below, tuple(warnings)))
        shortage += unmet
        volume = next_volume
    alerts = []
    if first_below:
        days_until = (first_below - start).days
        if days_until <= policy.critical_days_of_supply:
            alerts.append('CRITICAL_STORAGE_HORIZON_REVIEW')
        elif days_until <= policy.alert_days_of_supply:
            alerts.append('STORAGE_HORIZON_EARLY_WARNING')
    if uncertain:
        alerts.append('PROJECTION_HAS_UNVERIFIED_INPUTS')
    alerts.append('ADVISORY_MODEL_NOT_HYDROLOGICAL_CERTIFICATION')
    return DroughtProjection(policy.zone_id, policy.policy_id, tuple(output),
                             first_below, volume, shortage, uncertain, tuple(alerts))


def compare_drought_interventions(policy: DroughtPolicy,
                                 forecasts: Sequence[SupplyForecastDay],
                                 alternatives: Sequence[Sequence[DemandIntervention]],
                                 *, start: date) -> tuple[tuple[int, Decimal, date | None], ...]:
    if len(alternatives) > 100:
        raise DomainError('drought scenario comparison exceeds supported size')
    result = []
    for index, alternative in enumerate(alternatives):
        projected = project_drought(policy, forecasts, alternative, start=start)
        result.append((index, projected.total_shortage_m3, projected.first_day_below_minimum))
    return tuple(result)


def drought_portfolio(projections: Iterable[DroughtProjection]) -> dict[str, object]:
    projections = unique_by(projections, lambda p: p.zone_id)
    return {'zones': len(projections),
            'zones_with_projected_shortage': tuple(sorted(p.zone_id for p in projections if p.total_shortage_m3)),
            'projected_shortage_m3': sum((p.total_shortage_m3 for p in projections), Decimal('0')),
            'zones_with_unverified_inputs': tuple(sorted(p.zone_id for p in projections if p.input_uncertainty_days))}
