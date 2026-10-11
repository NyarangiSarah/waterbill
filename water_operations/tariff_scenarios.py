"""Regulated tariff scenario sensitivity and household affordability modelling.

Not a legal tariff determination; approved band schedules, tax treatment and
income/consumption figures must come from an authorized utility policy team.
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
class ScenarioBand:
    upper_volume: Decimal | None
    price_per_m3: Decimal

    def __post_init__(self):
        if self.upper_volume is not None:
            value = decimal_number(self.upper_volume, field='upper_volume')
            if value <= 0:
                raise DomainError('tariff tier bound must be positive')
            object.__setattr__(self, 'upper_volume', value)
        object.__setattr__(self, 'price_per_m3', money(self.price_per_m3))


@dataclass(frozen=True)
class ScenarioTariff:
    scenario_id: str
    customer_class: str
    currency: str
    effective_on: date
    fixed_fee: Decimal
    minimum_bill: Decimal
    tax_fraction: Decimal
    blocks: tuple[ScenarioBand, ...]
    approval_ref: str

    def __post_init__(self):
        for field in ('scenario_id', 'customer_class', 'currency', 'approval_ref'):
            identifier(getattr(self, field), field)
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        for field in ('fixed_fee', 'minimum_bill', 'tax_fraction'):
            val = decimal_number(getattr(self, field), field=field)
            object.__setattr__(self, field, val)
        if self.tax_fraction > 1:
            raise DomainError('tax fraction must not exceed one')
        if not self.blocks:
            raise DomainError('tariff scenario requires volume blocks')
        previous = Decimal('0')
        for i, band in enumerate(self.blocks):
            if band.upper_volume is None:
                if i != len(self.blocks) - 1:
                    raise DomainError('open-ended block must be final block')
            elif band.upper_volume <= previous:
                raise DomainError('tariff blocks must have strictly ascending bounds')
            else:
                previous = band.upper_volume
        if self.blocks[-1].upper_volume is not None:
            raise DomainError('final tariff band must be open ended')


@dataclass(frozen=True)
class CustomerDemand:
    group_id: str
    customer_class: str
    monthly_volume_m3: Decimal
    households: int
    verified_income_per_household: Decimal | None
    income_evidence_ref: str = ''

    def __post_init__(self):
        identifier(self.group_id, 'group_id')
        identifier(self.customer_class, 'customer_class')
        value = decimal_number(self.monthly_volume_m3, field='monthly_volume_m3')
        object.__setattr__(self, 'monthly_volume_m3', value)
        if not isinstance(self.households, int) or isinstance(self.households, bool) or self.households <= 0:
            raise DomainError('demand cohort must have positive household count')
        if self.verified_income_per_household is not None:
            object.__setattr__(self, 'verified_income_per_household',
                               money(self.verified_income_per_household, field='verified_income'))
            if not self.income_evidence_ref:
                raise DomainError('income data must include evidence reference')


@dataclass(frozen=True)
class TariffQuote:
    scenario_id: str
    volume_m3: Decimal
    consumption_charge: Decimal
    fixed_charge: Decimal
    tax: Decimal
    bill_total: Decimal
    effective_unit_price: Decimal | None


def evaluate_scenario(tariff: ScenarioTariff, volume_m3: Decimal) -> TariffQuote:
    volume_m3 = decimal_number(volume_m3, field='volume_m3')
    remaining = volume_m3
    lower = Decimal('0')
    variable = Decimal('0')
    for band in tariff.blocks:
        cap = remaining if band.upper_volume is None else min(remaining, band.upper_volume - lower)
        if cap < 0:
            raise DomainError('invalid tariff tier boundaries')
        variable += cap * band.price_per_m3
        remaining -= cap
        if band.upper_volume is not None:
            lower = band.upper_volume
        if remaining <= 0:
            break
    subtotal = max(tariff.minimum_bill, money(variable + tariff.fixed_fee))
    tax = money(subtotal * tariff.tax_fraction)
    total = subtotal + tax
    return TariffQuote(tariff.scenario_id, volume_m3, money(variable),
                       money(tariff.fixed_fee), tax, total,
                       total / volume_m3 if volume_m3 > 0 else None)


@dataclass(frozen=True)
class CohortEffect:
    group_id: str
    customer_class: str
    households: int
    baseline_bill: Decimal
    proposed_bill: Decimal
    household_change: Decimal
    change_percent: Decimal | None
    total_monthly_revenue_change: Decimal
    income_share_after: Decimal | None
    affordability_alert: bool | None
    warnings: tuple[str, ...]


def compare_tariff_scenarios(baseline: ScenarioTariff, proposed: ScenarioTariff,
                             cohorts: Iterable[CustomerDemand],
                             *, affordability_cap_fraction: Decimal = Decimal('0.05')) -> tuple[CohortEffect, ...]:
    cohorts = unique_by(cohorts, lambda c: c.group_id)
    if baseline.currency != proposed.currency or baseline.customer_class != proposed.customer_class:
        raise DomainError('scenario comparison requires consistent class and currency')
    cap = decimal_number(affordability_cap_fraction, field='affordability_cap_fraction')
    if cap > 1:
        raise DomainError('affordability cap must be fractional')
    results = []
    for cohort in sorted(cohorts, key=lambda c: c.group_id):
        if cohort.customer_class != baseline.customer_class:
            raise DomainError('mixed customer tariff classes in scenario comparison')
        before = evaluate_scenario(baseline, cohort.monthly_volume_m3)
        after = evaluate_scenario(proposed, cohort.monthly_volume_m3)
        change = after.bill_total - before.bill_total
        percent = change * 100 / before.bill_total if before.bill_total > 0 else None
        income_share = ((after.bill_total / cohort.verified_income_per_household)
                        if cohort.verified_income_per_household and cohort.verified_income_per_household > 0
                        else None)
        alert = income_share > cap if income_share is not None else None
        warnings = []
        if income_share is None:
            warnings.append('NO_VERIFIED_INCOME_FOR_AFFORDABILITY')
        if alert:
            warnings.append('ABOVE_CONFIGURED_AFFORDABILITY_GUIDE')
        results.append(CohortEffect(cohort.group_id, cohort.customer_class, cohort.households,
                                    before.bill_total, after.bill_total, change, percent,
                                    money(change * cohort.households), income_share,
                                    alert, tuple(warnings)))
    return tuple(results)


@dataclass(frozen=True)
class ScenarioSensitivity:
    scenario_id: str
    volume_m3: Decimal
    price_multiplier: Decimal
    adjusted_total: Decimal
    difference_from_base: Decimal


def price_sensitivity(tariff: ScenarioTariff, volumes: Iterable[Decimal],
                      multipliers: Iterable[Decimal]) -> tuple[ScenarioSensitivity, ...]:
    volumes = tuple(decimal_number(v, field='volume_m3') for v in volumes)
    multipliers = tuple(decimal_number(m, field='price_multiplier') for m in multipliers)
    if len(volumes) * len(multipliers) > 10000:
        raise DomainError('scenario sensitivity output would exceed bounded size')
    if any(m > 10 for m in multipliers):
        raise DomainError('multiplier outside supported scenario range')
    results = []
    for volume in volumes:
        base = evaluate_scenario(tariff, volume)
        for multiplier in multipliers:
            altered = ScenarioTariff(tariff.scenario_id, tariff.customer_class,
                                     tariff.currency, tariff.effective_on,
                                     tariff.fixed_fee, tariff.minimum_bill,
                                     tariff.tax_fraction,
                                     tuple(ScenarioBand(b.upper_volume,
                                                        money(b.price_per_m3 * multiplier))
                                           for b in tariff.blocks), tariff.approval_ref)
            adjusted = evaluate_scenario(altered, volume)
            results.append(ScenarioSensitivity(tariff.scenario_id, volume, multiplier,
                                               adjusted.bill_total, adjusted.bill_total - base.bill_total))
    return tuple(results)


def tariff_impact_summary(effects: Iterable[CohortEffect]) -> dict[str, object]:
    effects = unique_by(effects, lambda e: e.group_id)
    by_class = defaultdict(lambda: {'households': 0, 'revenue_change': Decimal('0'),
                                    'affordability_alerts': 0, 'missing_income_evidence': 0})
    for effect in effects:
        group = by_class[effect.customer_class]
        group['households'] += effect.households
        group['revenue_change'] += effect.total_monthly_revenue_change
        group['affordability_alerts'] += effect.households if effect.affordability_alert else 0
        group['missing_income_evidence'] += effect.households if effect.affordability_alert is None else 0
    return {'cohorts': len(effects), 'class_summary': dict(sorted(by_class.items()))}
