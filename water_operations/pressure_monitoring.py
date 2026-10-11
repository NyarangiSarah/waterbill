"""Pressure logger QA, trend analysis, alerts and evidence-based calibration review.

All limits here are supplied by operators as policy input, never asserted
as national engineering standards. This module cannot control pumps or valves.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from statistics import median
from typing import Iterable, Sequence

from .common import DomainError, as_utc, decimal_number, identifier, unique_by


class DataQuality(str, Enum):
    VALID = 'valid'
    SUSPECT = 'suspect'
    INVALID = 'invalid'
    MISSING = 'missing'


@dataclass(frozen=True)
class PressureLogger:
    logger_id: str
    zone_id: str
    asset_id: str
    elevation_m: Decimal
    sample_interval_minutes: int
    calibrated_at: datetime
    calibration_expires_at: datetime
    units: str = 'kpa'

    def __post_init__(self):
        for name in ('logger_id', 'zone_id', 'asset_id'):
            identifier(getattr(self, name), name)
        for name in ('calibrated_at', 'calibration_expires_at'):
            object.__setattr__(self, name, as_utc(getattr(self, name)))
        object.__setattr__(self, 'elevation_m', decimal_number(self.elevation_m,
                                                field='elevation_m', negative=True))
        if self.calibration_expires_at <= self.calibrated_at:
            raise DomainError('calibration must have a positive valid period')
        if self.units not in {'kpa', 'bar', 'm_h2o'}:
            raise DomainError('unsupported pressure unit')
        if not 1 <= self.sample_interval_minutes <= 1440:
            raise DomainError('sample interval must be between 1 and 1440 minutes')


@dataclass(frozen=True)
class PressureSample:
    sample_id: str
    logger_id: str
    collected_at: datetime
    reading: Decimal | None
    quality: DataQuality
    evidence_ref: str
    battery_percent: Decimal | None = None

    def __post_init__(self):
        identifier(self.sample_id, 'sample_id')
        identifier(self.logger_id, 'logger_id')
        identifier(self.evidence_ref, 'evidence_ref')
        object.__setattr__(self, 'collected_at', as_utc(self.collected_at))
        object.__setattr__(self, 'quality', DataQuality(self.quality))
        if self.reading is None:
            if self.quality != DataQuality.MISSING:
                raise DomainError('missing reading needs explicit missing quality')
        else:
            if self.quality == DataQuality.MISSING:
                raise DomainError('missing quality cannot include a reading')
            pressure = decimal_number(self.reading, field='pressure', negative=True)
            if not Decimal('-100') <= pressure <= Decimal('20000'):
                raise DomainError('pressure reading outside supported logger range')
            object.__setattr__(self, 'reading', pressure)
        if self.battery_percent is not None:
            battery = decimal_number(self.battery_percent, field='battery_percent')
            if battery > 100:
                raise DomainError('battery percentage exceeds 100')
            object.__setattr__(self, 'battery_percent', battery)


@dataclass(frozen=True)
class PressurePolicy:
    policy_id: str
    zone_id: str
    effective_at: datetime
    minimum: Decimal
    maximum: Decimal
    maximum_hourly_change: Decimal
    minimum_coverage_percent: Decimal
    max_calibration_age_days: int

    def __post_init__(self):
        identifier(self.policy_id, 'policy_id')
        identifier(self.zone_id, 'zone_id')
        object.__setattr__(self, 'effective_at', as_utc(self.effective_at))
        for name in ('minimum', 'maximum'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name, negative=True))
        if self.minimum >= self.maximum:
            raise DomainError('pressure policy minimum must be below maximum')
        for name in ('maximum_hourly_change', 'minimum_coverage_percent'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.minimum_coverage_percent > 100:
            raise DomainError('minimum coverage percent exceeds 100')
        if not 1 <= self.max_calibration_age_days <= 3650:
            raise DomainError('invalid maximum calibration age')


@dataclass(frozen=True)
class PressureFinding:
    code: str
    logger_id: str
    occurred_at: datetime | None
    reason: str
    severity: str


@dataclass(frozen=True)
class LoggerSummary:
    logger_id: str
    zone_id: str
    expected_samples: int
    received_valid: int
    missing_samples: int
    coverage_percent: Decimal
    minimum: Decimal | None
    maximum: Decimal | None
    median: Decimal | None
    status: str
    findings: tuple[PressureFinding, ...]


def normalize_pressure(value: Decimal, unit: str) -> Decimal:
    value = decimal_number(value, field='pressure', negative=True)
    if unit == 'kpa':
        return value
    if unit == 'bar':
        return value * Decimal('100')
    if unit == 'm_h2o':
        return value * Decimal('9.80665')
    raise DomainError('unknown pressure measurement unit')


def analyze_pressure(logger: PressureLogger, samples: Iterable[PressureSample],
                     policy: PressurePolicy, start: datetime, end: datetime) -> LoggerSummary:
    start = as_utc(start)
    end = as_utc(end)
    if end <= start or end - start > timedelta(days=90):
        raise DomainError('pressure review window must be positive and under 90 days')
    if logger.zone_id != policy.zone_id or policy.effective_at > start:
        raise DomainError('pressure policy not effective for this logger and window')
    samples = unique_by(samples, lambda s: s.sample_id)
    interval = timedelta(minutes=logger.sample_interval_minutes)
    expected = int((end - start) / interval)
    if expected <= 0:
        raise DomainError('analysis window shorter than logger sampling interval')
    time_slots = defaultdict(list)
    findings = []
    for sample in samples:
        if sample.logger_id != logger.logger_id:
            raise DomainError('sample belongs to another pressure logger')
        if not start <= sample.collected_at < end:
            continue
        slot = int((sample.collected_at - start) / interval)
        time_slots[slot].append(sample)
        if sample.battery_percent is not None and sample.battery_percent < 10:
            findings.append(PressureFinding('LOW_BATTERY', logger.logger_id,
                                            sample.collected_at, 'logger battery below ten percent', 'warning'))
    clean = []
    for slot, rows in sorted(time_slots.items()):
        if len(rows) > 1:
            findings.append(PressureFinding('DUPLICATE_SAMPLE_SLOT', logger.logger_id,
                                            start + slot * interval, 'multiple observations in one slot', 'warning'))
            continue
        sample = rows[0]
        if sample.quality != DataQuality.VALID or sample.reading is None:
            continue
        if not logger.calibrated_at <= sample.collected_at <= logger.calibration_expires_at:
            findings.append(PressureFinding('CALIBRATION_EXPIRED', logger.logger_id,
                                            sample.collected_at, 'calibration validity does not cover reading', 'error'))
            continue
        if sample.collected_at - logger.calibrated_at > timedelta(days=policy.max_calibration_age_days):
            findings.append(PressureFinding('CALIBRATION_TOO_OLD', logger.logger_id,
                                            sample.collected_at, 'policy calibration age exceeded', 'error'))
            continue
        pressure_kpa = normalize_pressure(sample.reading, logger.units)
        clean.append((sample.collected_at, pressure_kpa))
    coverage = Decimal(len(clean)) * Decimal('100') / Decimal(expected)
    if coverage < policy.minimum_coverage_percent:
        findings.append(PressureFinding('LOW_COVERAGE', logger.logger_id, None,
                                        'fewer verified samples than required by policy', 'error'))
    clean.sort()
    values = [p for _, p in clean]
    for i, (timestamp, pressure) in enumerate(clean):
        if pressure < policy.minimum:
            findings.append(PressureFinding('LOW_PRESSURE', logger.logger_id, timestamp,
                                            'sample below configured policy minimum', 'warning'))
        elif pressure > policy.maximum:
            findings.append(PressureFinding('HIGH_PRESSURE', logger.logger_id, timestamp,
                                            'sample above configured policy maximum', 'warning'))
        if i:
            old_time, old_p = clean[i - 1]
            hours = Decimal(str((timestamp - old_time).total_seconds() / 3600))
            if hours > 0 and abs(pressure - old_p) / hours > policy.maximum_hourly_change:
                findings.append(PressureFinding('RAPID_CHANGE', logger.logger_id, timestamp,
                                                'pressure change rate exceeds configured limit', 'warning'))
    status = ('insufficient_data' if not clean or coverage < policy.minimum_coverage_percent
              else 'review_required' if findings else 'within_configured_policy')
    return LoggerSummary(logger.logger_id, logger.zone_id, expected, len(clean),
                         max(0, expected - len(clean)), coverage,
                         min(values) if values else None, max(values) if values else None,
                         Decimal(str(median(values))) if values else None,
                         status, tuple(findings))


@dataclass(frozen=True)
class PressurePair:
    upstream_logger: str
    downstream_logger: str
    expected_loss_kpa: Decimal
    tolerance_kpa: Decimal

    def __post_init__(self):
        identifier(self.upstream_logger, 'upstream_logger')
        identifier(self.downstream_logger, 'downstream_logger')
        if self.upstream_logger == self.downstream_logger:
            raise DomainError('paired loggers must differ')
        for name in ('expected_loss_kpa', 'tolerance_kpa'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))


@dataclass(frozen=True)
class DifferentialResult:
    pair: PressurePair
    matched_intervals: int
    median_differential: Decimal | None
    unexplained_loss_kpa: Decimal | None
    status: str


def analyze_differential(pair: PressurePair, upstream: Sequence[PressureSample],
                         downstream: Sequence[PressureSample], *, max_lag_seconds: int = 300,
                         upstream_unit: str = 'kpa', downstream_unit: str = 'kpa') -> DifferentialResult:
    if not 0 <= max_lag_seconds <= 3600:
        raise DomainError('invalid maximum clock difference')
    u = sorted((x for x in upstream if x.logger_id == pair.upstream_logger
                and x.quality == DataQuality.VALID and x.reading is not None), key=lambda x: x.collected_at)
    d = sorted((x for x in downstream if x.logger_id == pair.downstream_logger
                and x.quality == DataQuality.VALID and x.reading is not None), key=lambda x: x.collected_at)
    seen = set()
    diffs = []
    for row in u:
        nearest = [(abs((x.collected_at - row.collected_at).total_seconds()), i, x)
                   for i, x in enumerate(d) if i not in seen]
        if not nearest:
            break
        delta_seconds, idx, match = min(nearest, key=lambda x: (x[0], x[1]))
        if delta_seconds > max_lag_seconds:
            continue
        seen.add(idx)
        diffs.append(normalize_pressure(row.reading, upstream_unit) -
                     normalize_pressure(match.reading, downstream_unit))
    median_diff = Decimal(str(median(diffs))) if diffs else None
    unexplained = median_diff - pair.expected_loss_kpa if median_diff is not None else None
    status = ('insufficient_data' if not diffs else
              'review_pressure_loss' if abs(unexplained) > pair.tolerance_kpa else
              'within_configured_tolerance')
    return DifferentialResult(pair, len(diffs), median_diff, unexplained, status)


def summarize_pressure_fleet(loggers: Iterable[PressureLogger],
                             summaries: Iterable[LoggerSummary]) -> dict[str, object]:
    loggers = unique_by(loggers, lambda l: l.logger_id)
    summaries = unique_by(summaries, lambda s: s.logger_id)
    by_id = {l.logger_id: l for l in loggers}
    zones = defaultdict(lambda: {'loggers': 0, 'data_gaps': 0, 'review_required': 0})
    for summary in summaries:
        if summary.logger_id not in by_id:
            raise DomainError('pressure summary refers to unknown logger')
        if summary.zone_id != by_id[summary.logger_id].zone_id:
            raise DomainError('logger zone mismatch')
        zone = zones[summary.zone_id]
        zone['loggers'] += 1
        zone['data_gaps'] += summary.missing_samples
        zone['review_required'] += summary.status != 'within_configured_policy'
    return {'fleet_loggers': len(loggers), 'reviewed': len(summaries),
            'unreviewed': tuple(sorted(set(by_id) - {s.logger_id for s in summaries})),
            'zones': dict(sorted(zones.items()))}
