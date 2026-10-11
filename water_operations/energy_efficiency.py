"""Pump energy accountability and electricity-bill anomaly review.

Energy policies and flow conversion assumptions are external inputs. The
module does not select motor protection settings or operate electrical plant.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, as_utc, decimal_number, identifier, money, unique_by


class ReadingValidity(str, Enum):
    VERIFIED = 'verified'
    ESTIMATED = 'estimated'
    INVALID = 'invalid'


@dataclass(frozen=True)
class PumpUnit:
    pump_id: str
    station_id: str
    motor_rating_kw: Decimal
    rated_flow_m3h: Decimal
    installed_on: date
    power_meter_id: str
    flow_meter_id: str
    retired_on: date | None = None

    def __post_init__(self):
        for name in ('pump_id', 'station_id', 'power_meter_id', 'flow_meter_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'installed_on', as_date(self.installed_on))
        if self.retired_on is not None:
            object.__setattr__(self, 'retired_on', as_date(self.retired_on))
            if self.retired_on < self.installed_on:
                raise DomainError('pump retirement precedes installation')
        for name in ('motor_rating_kw', 'rated_flow_m3h'):
            quantity = decimal_number(getattr(self, name), field=name)
            if quantity <= 0:
                raise DomainError('pump rated capacities must be positive')
            object.__setattr__(self, name, quantity)


@dataclass(frozen=True)
class EnergyObservation:
    event_id: str
    pump_id: str
    started_at: datetime
    ended_at: datetime
    measured_kwh: Decimal
    volume_pumped_m3: Decimal
    quality: ReadingValidity
    evidence_ref: str
    instrument_ref: str

    def __post_init__(self):
        for name in ('event_id', 'pump_id', 'evidence_ref', 'instrument_ref'):
            identifier(getattr(self, name), name)
        for name in ('started_at', 'ended_at'):
            object.__setattr__(self, name, as_utc(getattr(self, name)))
        if self.ended_at <= self.started_at or self.ended_at - self.started_at > timedelta(days=31):
            raise DomainError('invalid pump energy observation interval')
        for name in ('measured_kwh', 'volume_pumped_m3'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        object.__setattr__(self, 'quality', ReadingValidity(self.quality))


@dataclass(frozen=True)
class EnergyPolicy:
    policy_id: str
    station_id: str
    valid_from: date
    reference_kwh_per_m3: Decimal
    warning_above_ratio: Decimal
    minimum_interval_coverage: Decimal
    monthly_budget_kwh: Decimal

    def __post_init__(self):
        identifier(self.policy_id, 'policy_id')
        identifier(self.station_id, 'station_id')
        object.__setattr__(self, 'valid_from', as_date(self.valid_from))
        for name in ('reference_kwh_per_m3', 'warning_above_ratio',
                     'minimum_interval_coverage', 'monthly_budget_kwh'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.reference_kwh_per_m3 <= 0 or self.warning_above_ratio < 1:
            raise DomainError('invalid energy reference or alert threshold')
        if self.minimum_interval_coverage > 1:
            raise DomainError('interval coverage is a zero-to-one fraction')


@dataclass(frozen=True)
class PumpEfficiency:
    pump_id: str
    station_id: str
    measured_kwh: Decimal
    volume_m3: Decimal
    specific_consumption: Decimal | None
    expected_kwh: Decimal
    excess_kwh: Decimal | None
    coverage_fraction: Decimal
    warnings: tuple[str, ...]


def evaluate_pump(pump: PumpUnit, observations: Iterable[EnergyObservation],
                  policy: EnergyPolicy, start: datetime, end: datetime) -> PumpEfficiency:
    start = as_utc(start)
    end = as_utc(end)
    if end <= start or end - start > timedelta(days=366):
        raise DomainError('invalid energy reporting window')
    if pump.station_id != policy.station_id or policy.valid_from > start.date():
        raise DomainError('energy policy not applicable')
    observations = unique_by(observations, lambda r: r.event_id)
    valid = []
    warnings = []
    for row in observations:
        if row.pump_id != pump.pump_id:
            raise DomainError('mixed pump energy readings')
        if row.started_at < start or row.ended_at > end:
            warnings.append('OBSERVATION_OUTSIDE_REPORTING_WINDOW')
            continue
        if row.quality != ReadingValidity.VERIFIED:
            warnings.append('UNVERIFIED_READING_EXCLUDED')
            continue
        if row.started_at.date() < pump.installed_on or (pump.retired_on and row.ended_at.date() > pump.retired_on):
            warnings.append('OBSERVATION_OUTSIDE_PUMP_SERVICE_DATES')
            continue
        valid.append(row)
    valid.sort(key=lambda x: (x.started_at, x.event_id))
    for before, after in zip(valid, valid[1:]):
        if before.ended_at > after.started_at:
            raise DomainError('overlapping verified pump energy readings')
    seconds = Decimal(str((end - start).total_seconds()))
    observed_seconds = sum((Decimal(str((r.ended_at - r.started_at).total_seconds()))
                            for r in valid), Decimal('0'))
    coverage = observed_seconds / seconds
    kwh = sum((r.measured_kwh for r in valid), Decimal('0'))
    volume = sum((r.volume_pumped_m3 for r in valid), Decimal('0'))
    reference = volume * policy.reference_kwh_per_m3
    consumption = kwh / volume if volume > 0 else None
    excess = kwh - reference if consumption is not None else None
    if coverage < policy.minimum_interval_coverage:
        warnings.append('INSUFFICIENT_COVERAGE')
    if consumption is None:
        warnings.append('ZERO_VERIFIED_PUMPED_VOLUME')
    elif consumption > policy.reference_kwh_per_m3 * policy.warning_above_ratio:
        warnings.append('SPECIFIC_ENERGY_ABOVE_POLICY')
    return PumpEfficiency(pump.pump_id, pump.station_id, kwh, volume,
                          consumption, reference, excess, coverage, tuple(sorted(set(warnings))))


@dataclass(frozen=True)
class ElectricityTariff:
    tariff_id: str
    currency: str
    effective_on: date
    flat_kwh_rate: Decimal
    demand_kw_rate: Decimal
    fixed_charge: Decimal
    tax_rate: Decimal

    def __post_init__(self):
        identifier(self.tariff_id, 'tariff_id')
        identifier(self.currency, 'currency')
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        for name in ('flat_kwh_rate', 'demand_kw_rate', 'fixed_charge', 'tax_rate'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.tax_rate > 1:
            raise DomainError('tax rate must be fractional')


@dataclass(frozen=True)
class ElectricityInvoice:
    invoice_id: str
    station_id: str
    billing_start: date
    billing_end: date
    reported_kwh: Decimal
    billed_peak_kw: Decimal
    net_amount: Decimal
    currency: str
    reference: str

    def __post_init__(self):
        for name in ('invoice_id', 'station_id', 'currency', 'reference'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'billing_start', as_date(self.billing_start))
        object.__setattr__(self, 'billing_end', as_date(self.billing_end))
        if self.billing_end < self.billing_start:
            raise DomainError('electricity billing dates reversed')
        for name in ('reported_kwh', 'billed_peak_kw'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        object.__setattr__(self, 'net_amount', money(self.net_amount))


@dataclass(frozen=True)
class ElectricityReview:
    invoice_id: str
    model_net: Decimal
    bill_net: Decimal
    variance: Decimal
    matching_observed_kwh: Decimal | None
    reported_kwh: Decimal
    findings: tuple[str, ...]


def compare_electricity_bill(invoice: ElectricityInvoice, tariff: ElectricityTariff,
                             efficiencies: Sequence[PumpEfficiency],
                             *, amount_tolerance: Decimal = Decimal('1')) -> ElectricityReview:
    if invoice.currency != tariff.currency or tariff.effective_on > invoice.billing_start:
        raise DomainError('electricity tariff not applicable to invoice')
    tolerance = money(amount_tolerance)
    net = money(invoice.reported_kwh * tariff.flat_kwh_rate +
                invoice.billed_peak_kw * tariff.demand_kw_rate + tariff.fixed_charge)
    net = money(net * (1 + tariff.tax_rate))
    findings = []
    if abs(invoice.net_amount - net) > tolerance:
        findings.append('AMOUNT_OUTSIDE_MODEL_TOLERANCE')
    station_eff = [e for e in efficiencies if e.station_id == invoice.station_id]
    verified = sum((e.measured_kwh for e in station_eff), Decimal('0')) if station_eff else None
    if verified is None:
        findings.append('NO_TELEMETRY_FOR_COMPARISON')
    elif abs(verified - invoice.reported_kwh) > Decimal('0.01'):
        findings.append('ENERGY_METER_AND_INVOICE_MISMATCH')
    return ElectricityReview(invoice.invoice_id, net, invoice.net_amount,
                             money(invoice.net_amount - net), verified,
                             invoice.reported_kwh, tuple(findings))


def energy_portfolio(evaluations: Iterable[PumpEfficiency]) -> dict[str, object]:
    evaluations = unique_by(evaluations, lambda e: e.pump_id)
    by_station = defaultdict(lambda: {'energy_kwh': Decimal('0'), 'pumped_m3': Decimal('0'),
                                      'pumps': 0, 'warnings': 0})
    for evaluation in evaluations:
        station = by_station[evaluation.station_id]
        station['energy_kwh'] += evaluation.measured_kwh
        station['pumped_m3'] += evaluation.volume_m3
        station['pumps'] += 1
        station['warnings'] += len(evaluation.warnings)
    return {'pumps': len(evaluations), 'stations': dict(sorted(by_station.items()))}
