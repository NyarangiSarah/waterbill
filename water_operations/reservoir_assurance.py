"""Reservoir observations, storage balances and inspection evidence.

Outputs are operational review flags. They are not independent engineering
certification, structural condition assessment or live reservoir controls.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from statistics import median
from typing import Iterable, Sequence

from .common import DomainError, as_date, as_utc, decimal_number, identifier, unique_by


@dataclass(frozen=True)
class Reservoir:
    reservoir_id: str
    zone_id: str
    nominal_capacity_m3: Decimal
    minimum_operating_m3: Decimal
    maximum_operating_m3: Decimal
    dead_storage_m3: Decimal
    constructed_on: date
    elevation_datum_m: Decimal
    instrument_ref: str

    def __post_init__(self):
        for name in ('reservoir_id', 'zone_id', 'instrument_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'constructed_on', as_date(self.constructed_on))
        for name in ('nominal_capacity_m3', 'minimum_operating_m3',
                     'maximum_operating_m3', 'dead_storage_m3'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        object.__setattr__(self, 'elevation_datum_m', decimal_number(self.elevation_datum_m,
                                               field='elevation_datum_m', negative=True))
        if not (0 <= self.dead_storage_m3 <= self.minimum_operating_m3 <
                self.maximum_operating_m3 <= self.nominal_capacity_m3):
            raise DomainError('reservoir storage policy bounds inconsistent')


@dataclass(frozen=True)
class ReservoirMeasurement:
    sample_id: str
    reservoir_id: str
    observed_at: datetime
    stored_m3: Decimal
    inflow_m3h: Decimal
    outflow_m3h: Decimal
    quality: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('sample_id', 'reservoir_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'observed_at', as_utc(self.observed_at))
        for name in ('stored_m3', 'inflow_m3h', 'outflow_m3h'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.quality not in {'verified', 'estimated', 'invalid'}:
            raise DomainError('reservoir reading needs supported quality flag')


@dataclass(frozen=True)
class ReservoirInterval:
    first_sample: str
    last_sample: str
    hours: Decimal
    observed_volume_change_m3: Decimal
    nominal_inflow_minus_outflow_m3: Decimal
    unexplained_residual_m3: Decimal
    lower_storage_alarm: bool
    higher_storage_alarm: bool
    warnings: tuple[str, ...]


def storage_intervals(reservoir: Reservoir,
                      observations: Iterable[ReservoirMeasurement],
                      *, max_interval_hours: int = 24) -> tuple[ReservoirInterval, ...]:
    observations = unique_by(observations, lambda x: x.sample_id)
    if not 1 <= max_interval_hours <= 720:
        raise DomainError('invalid reservoir observation interval limit')
    if any(x.reservoir_id != reservoir.reservoir_id for x in observations):
        raise DomainError('reservoir measurements from unrelated asset')
    records = sorted(observations, key=lambda x: (x.observed_at, x.sample_id))
    results = []
    for previous, current in zip(records, records[1:]):
        hours = Decimal(str((current.observed_at - previous.observed_at).total_seconds() / 3600))
        if hours <= 0:
            raise DomainError('duplicate reservoir observation timestamps')
        warnings = []
        if current.quality != 'verified' or previous.quality != 'verified':
            warnings.append('UNVERIFIED_STORAGE_SAMPLES')
        if hours > max_interval_hours:
            warnings.append('INTERVAL_TOO_LONG_FOR_RECONCILIATION')
        if current.stored_m3 > reservoir.nominal_capacity_m3 or previous.stored_m3 > reservoir.nominal_capacity_m3:
            warnings.append('STORAGE_READING_EXCEEDS_DESIGN_VOLUME')
        volume_change = current.stored_m3 - previous.stored_m3
        # Trapezoid integration of average in/out flows over each interval.
        net = ((previous.inflow_m3h + current.inflow_m3h -
                previous.outflow_m3h - current.outflow_m3h) / 2 * hours)
        residual = volume_change - net
        results.append(ReservoirInterval(previous.sample_id, current.sample_id,
                                         hours, volume_change, net, residual,
                                         current.stored_m3 < reservoir.minimum_operating_m3,
                                         current.stored_m3 > reservoir.maximum_operating_m3,
                                         tuple(warnings)))
    return tuple(results)


@dataclass(frozen=True)
class InspectionPoint:
    point_id: str
    reservoir_id: str
    category: str
    observed_on: date
    condition: str
    severity: int
    inspector_id: str
    evidence_ref: str
    requires_followup: bool = False

    def __post_init__(self):
        for field in ('point_id', 'reservoir_id', 'category', 'inspector_id', 'evidence_ref'):
            identifier(getattr(self, field), field)
        object.__setattr__(self, 'observed_on', as_date(self.observed_on))
        if self.condition not in {'satisfactory', 'monitor', 'unsatisfactory', 'unknown'}:
            raise DomainError('unsupported reservoir inspection condition')
        if not 0 <= self.severity <= 5:
            raise DomainError('inspection severity must be zero to five')
        if self.condition == 'unsatisfactory' and not self.requires_followup:
            raise DomainError('unsatisfactory inspection must be referred for follow-up')


@dataclass(frozen=True)
class StorageReview:
    reservoir_id: str
    sample_count: int
    interval_count: int
    valid_interval_count: int
    lower_alarm_intervals: int
    upper_alarm_intervals: int
    median_residual_m3: Decimal | None
    unsafe_inspections: tuple[str, ...]
    overdue_followups: tuple[str, ...]
    findings: tuple[str, ...]


def storage_review(reservoir: Reservoir, observations: Iterable[ReservoirMeasurement],
                   inspections: Iterable[InspectionPoint],
                   *, as_of: date, followup_days: int = 30) -> StorageReview:
    as_of = as_date(as_of)
    if not 1 <= followup_days <= 365:
        raise DomainError('invalid follow-up threshold')
    observations = tuple(observations)
    inspections = unique_by(inspections, lambda x: x.point_id)
    if any(x.reservoir_id != reservoir.reservoir_id for x in inspections):
        raise DomainError('inspection for another reservoir')
    intervals = storage_intervals(reservoir, observations)
    valid = [x for x in intervals if not x.warnings]
    residual = Decimal(str(median([x.unexplained_residual_m3 for x in valid]))) if valid else None
    unsafe = tuple(sorted(x.point_id for x in inspections if x.condition == 'unsatisfactory'))
    overdue = tuple(sorted(x.point_id for x in inspections if x.requires_followup
                           and (as_of - x.observed_on).days > followup_days))
    warnings = []
    if len(valid) < len(intervals):
        warnings.append('INCOMPLETE_VERIFIED_STORAGE_BALANCE')
    if unsafe:
        warnings.append('UNSATISFACTORY_STRUCTURAL_OR_OPERATIONAL_INSPECTION')
    if overdue:
        warnings.append('FOLLOWUP_OVERDUE')
    if any(x.lower_storage_alarm for x in valid):
        warnings.append('BELOW_CONFIGURED_MINIMUM_STORAGE')
    if any(x.higher_storage_alarm for x in valid):
        warnings.append('ABOVE_CONFIGURED_MAXIMUM_STORAGE')
    return StorageReview(reservoir.reservoir_id, len(observations), len(intervals),
                         len(valid), sum(x.lower_storage_alarm for x in intervals),
                         sum(x.higher_storage_alarm for x in intervals), residual,
                         unsafe, overdue, tuple(warnings))


@dataclass(frozen=True)
class StorageProjection:
    reservoir_id: str
    as_of: datetime
    current_volume_m3: Decimal
    net_rate_m3h: Decimal
    hours_to_minimum: Decimal | None
    hours_to_maximum: Decimal | None
    flags: tuple[str, ...]


def storage_projection(reservoir: Reservoir, latest: ReservoirMeasurement) -> StorageProjection:
    if latest.reservoir_id != reservoir.reservoir_id:
        raise DomainError('projection uses wrong reservoir measurement')
    if latest.quality != 'verified':
        raise DomainError('storage projection requires verified measurement')
    net = latest.inflow_m3h - latest.outflow_m3h
    lower = ((latest.stored_m3 - reservoir.minimum_operating_m3) / (-net)
             if net < 0 and latest.stored_m3 >= reservoir.minimum_operating_m3 else None)
    upper = ((reservoir.maximum_operating_m3 - latest.stored_m3) / net
             if net > 0 and latest.stored_m3 <= reservoir.maximum_operating_m3 else None)
    flags = []
    if latest.stored_m3 < reservoir.minimum_operating_m3:
        flags.append('ALREADY_BELOW_MINIMUM')
    if latest.stored_m3 > reservoir.maximum_operating_m3:
        flags.append('ALREADY_ABOVE_MAXIMUM')
    flags.append('LINEAR_PROJECTION_ONLY_NOT_A_CONTROL_SIGNAL')
    return StorageProjection(reservoir.reservoir_id, latest.observed_at,
                             latest.stored_m3, net, lower, upper, tuple(flags))


def storage_portfolio(reviews: Sequence[StorageReview], reservoirs: Sequence[Reservoir]) -> dict[str, object]:
    reviews = unique_by(reviews, lambda x: x.reservoir_id)
    reservoirs = unique_by(reservoirs, lambda x: x.reservoir_id)
    known = {r.reservoir_id: r for r in reservoirs}
    by_zone = defaultdict(lambda: {'reservoirs': 0, 'storage_capacity_m3': Decimal('0'),
                                   'open_findings': 0})
    for review in reviews:
        if review.reservoir_id not in known:
            raise DomainError('storage review for unknown asset')
        reservoir = known[review.reservoir_id]
        group = by_zone[reservoir.zone_id]
        group['reservoirs'] += 1
        group['storage_capacity_m3'] += reservoir.nominal_capacity_m3
        group['open_findings'] += len(review.findings)
    return {'zones': dict(sorted(by_zone.items())),
            'unreviewed': tuple(sorted(set(known) - {r.reservoir_id for r in reviews}))}
