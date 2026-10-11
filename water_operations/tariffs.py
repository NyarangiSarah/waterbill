"""Versioned stepped tariffs with accurate conservation of cents."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Sequence
from .common import DomainError, as_date, decimal_number, money, volume, identifier

@dataclass(frozen=True)
class TariffBand:
    until_units: Decimal | None
    rate: Decimal

    def __post_init__(self):
        if self.until_units is not None:
            object.__setattr__(self, 'until_units', volume(self.until_units))
        object.__setattr__(self, 'rate', decimal_number(self.rate, field='rate'))

@dataclass(frozen=True)
class TariffPlan:
    code: str
    effective: date
    bands: tuple[TariffBand, ...]
    fixed_charge: Decimal = Decimal('0')
    minimum_charge: Decimal = Decimal('0')
    tax_rate: Decimal = Decimal('0')

    def __post_init__(self):
        identifier(self.code)
        object.__setattr__(self, 'effective', as_date(self.effective))
        if not self.bands:
            raise DomainError('at least one tariff band required')
        previous = Decimal('0')
        for position, band in enumerate(self.bands):
            if band.until_units is None:
                if position != len(self.bands) - 1:
                    raise DomainError('unbounded band must be final')
            else:
                if band.until_units <= previous:
                    raise DomainError('tariff boundaries must increase')
                previous = band.until_units
        if self.bands[-1].until_units is not None:
            raise DomainError('last band must be unbounded')
        object.__setattr__(self, 'fixed_charge', money(self.fixed_charge))
        object.__setattr__(self, 'minimum_charge', money(self.minimum_charge))
        tax = decimal_number(self.tax_rate, field='tax_rate')
        if tax > 1:
            raise DomainError('tax_rate must be a fraction')
        object.__setattr__(self, 'tax_rate', tax)

@dataclass(frozen=True)
class RatedBand:
    lower: Decimal
    upper: Decimal
    units: Decimal
    rate: Decimal
    amount: Decimal

@dataclass(frozen=True)
class RatedCharge:
    plan_code: str
    quantity: Decimal
    bands: tuple[RatedBand, ...]
    usage_charge: Decimal
    fixed_charge: Decimal
    minimum_adjustment: Decimal
    taxable_base: Decimal
    tax: Decimal
    total: Decimal


def rate_usage(plan: TariffPlan, quantity: Decimal) -> RatedCharge:
    quantity = volume(quantity)
    position = Decimal('0')
    parts = []
    for band in plan.bands:
        upper = quantity if band.until_units is None else min(band.until_units, quantity)
        units = max(Decimal('0'), upper - position)
        amount = money(units * band.rate)
        if units:
            parts.append(RatedBand(position, upper, units, band.rate, amount))
        position = upper
        if position >= quantity:
            break
    usage = sum((part.amount for part in parts), Decimal('0'))
    before_minimum = usage + plan.fixed_charge
    adjustment = max(Decimal('0'), plan.minimum_charge - before_minimum)
    taxable = before_minimum + adjustment
    tax = money(taxable * plan.tax_rate)
    return RatedCharge(plan.code, quantity, tuple(parts), usage, plan.fixed_charge,
                       adjustment, taxable, tax, taxable + tax)


def select_plan(plans: Sequence[TariffPlan], code: str, on_date: date) -> TariffPlan:
    on_date = as_date(on_date)
    applicable = [p for p in plans if p.code == code and p.effective <= on_date]
    if not applicable:
        raise DomainError('no approved tariff for account and date')
    if len(set(p.effective for p in applicable)) != len(applicable):
        raise DomainError('ambiguous tariff effective dates')
    return max(applicable, key=lambda plan: plan.effective)


def simulate_tariff_change(old: TariffPlan, new: TariffPlan, sample_consumptions) -> dict:
    comparisons = []
    for sample in sample_consumptions:
        before, after = rate_usage(old, sample), rate_usage(new, sample)
        comparisons.append((before.quantity, before.total, after.total, after.total - before.total))
    return {'old': old.code, 'new': new.code, 'comparisons': tuple(comparisons)}
