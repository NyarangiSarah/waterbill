"""Independent reading-quality checks; never mutates billed meter readings."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from statistics import median
from .common import DomainError, Finding, Severity, as_utc, decimal_number, identifier, volume

@dataclass(frozen=True)
class Reading:
    meter_id: str
    recorded_at: datetime
    counter: Decimal
    source: str
    evidence_id: str

    def __post_init__(self):
        identifier(self.meter_id, 'meter_id')
        identifier(self.evidence_id, 'evidence_id')
        object.__setattr__(self, 'recorded_at', as_utc(self.recorded_at))
        object.__setattr__(self, 'counter', volume(self.counter, 'counter'))
        if self.source not in {'manual', 'smart', 'estimated', 'inspection'}:
            raise DomainError('unknown reading source')

@dataclass(frozen=True)
class ConsumptionInterval:
    meter_id: str
    begins: datetime
    ends: datetime
    opening: Decimal
    closing: Decimal
    used: Decimal | None
    days: Decimal
    flags: tuple[Finding, ...]


def check_reading_chain(readings, *, counter_limit=None, high_daily=None,
                        max_gap_days=65, min_gap_minutes=1):
    items = sorted(tuple(readings), key=lambda r: (r.recorded_at, r.evidence_id))
    if not items:
        return ()
    if len({r.meter_id for r in items}) != 1:
        raise DomainError('mixed meter IDs')
    counter_limit = None if counter_limit is None else volume(counter_limit)
    high_daily = None if high_daily is None else volume(high_daily)
    intervals = []
    for previous, current in zip(items, items[1:]):
        flags = []
        elapsed = current.recorded_at - previous.recorded_at
        days = Decimal(str(elapsed.total_seconds())) / Decimal('86400')
        if elapsed.total_seconds() < min_gap_minutes * 60:
            flags.append(Finding('NEAR_DUPLICATE', Severity.WARNING, current.evidence_id,
                                 'Readings too close in time'))
        if days > max_gap_days:
            flags.append(Finding('LONG_INTERVAL', Severity.WARNING, current.evidence_id,
                                 'Meter has a long reading gap'))
        delta = current.counter - previous.counter
        consumption = delta
        if delta < 0:
            if counter_limit is None:
                consumption = None
                flags.append(Finding('COUNTER_REGRESSION', Severity.ERROR, current.evidence_id,
                                     'Counter decreased without verified rollover'))
            elif previous.counter > counter_limit or current.counter > counter_limit:
                consumption = None
                flags.append(Finding('COUNTER_ABOVE_LIMIT', Severity.ERROR, current.evidence_id,
                                     'Meter counter exceeds capacity'))
            else:
                consumption = counter_limit - previous.counter + current.counter
                flags.append(Finding('POSSIBLE_ROLLOVER', Severity.WARNING, current.evidence_id,
                                     'Possible rollover needs meter-specific validation'))
        if consumption is not None and high_daily is not None and days > 0:
            if consumption / days > high_daily:
                flags.append(Finding('HIGH_CONSUMPTION', Severity.WARNING, current.evidence_id,
                                     'Consumption exceeds daily review threshold'))
        if previous.source == 'estimated' or current.source == 'estimated':
            flags.append(Finding('ESTIMATED_READING', Severity.INFO, current.evidence_id,
                                 'Interval contains estimated reading'))
        intervals.append(ConsumptionInterval(current.meter_id, previous.recorded_at,
                                            current.recorded_at, previous.counter,
                                            current.counter, consumption, days, tuple(flags)))
    return tuple(intervals)


def detect_daily_outliers(intervals, *, multiple=Decimal('3'), min_history=3):
    multiple = decimal_number(multiple, field='multiple')
    if multiple <= 1:
        raise DomainError('outlier multiple must exceed 1')
    history = []
    output = []
    for interval in intervals:
        if interval.used is None or interval.days <= 0:
            continue
        rate = interval.used / interval.days
        if len(history) >= min_history:
            baseline = Decimal(str(median(history)))
            if baseline > 0 and rate > baseline * multiple:
                output.append(Finding('HISTORICAL_SPIKE', Severity.WARNING,
                                      interval.meter_id, 'Usage increased against history'))
            if baseline > 0 and rate == 0:
                output.append(Finding('ZERO_USAGE', Severity.INFO,
                                      interval.meter_id, 'Unexpected zero after positive history'))
        history.append(rate)
    return tuple(output)
