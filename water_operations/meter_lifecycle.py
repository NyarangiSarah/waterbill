"""Meter installation histories, bench tests and counter continuity review.

This module cannot register a new billing meter in the database. Accuracy
tolerances are explicitly configured by qualified utility metrologists.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, as_utc, decimal_number, identifier, unique_by


class MeterState(str, Enum):
    WAREHOUSE = 'warehouse'
    INSTALLED = 'installed'
    SUSPENDED = 'suspended'
    REMOVED = 'removed'
    SCRAPPED = 'scrapped'


@dataclass(frozen=True)
class MeterAsset:
    meter_id: str
    serial_number: str
    model_ref: str
    size_mm: int
    purchased_on: date
    initial_counter: Decimal
    max_counter: Decimal | None = None
    state: MeterState = MeterState.WAREHOUSE
    property_ref: str = ''
    installed_on: date | None = None
    removed_on: date | None = None

    def __post_init__(self):
        for field in ('meter_id', 'serial_number', 'model_ref'):
            identifier(getattr(self, field), field)
        object.__setattr__(self, 'purchased_on', as_date(self.purchased_on))
        object.__setattr__(self, 'initial_counter', decimal_number(self.initial_counter, field='initial_counter'))
        if self.max_counter is not None:
            object.__setattr__(self, 'max_counter', decimal_number(self.max_counter, field='max_counter'))
            if self.max_counter <= self.initial_counter:
                raise DomainError('meter maximum counter must exceed starting counter')
        if not 10 <= self.size_mm <= 1000:
            raise DomainError('unsupported meter diameter')
        object.__setattr__(self, 'state', MeterState(self.state))
        if self.property_ref:
            identifier(self.property_ref, 'property_ref')
        for field in ('installed_on', 'removed_on'):
            if getattr(self, field) is not None:
                object.__setattr__(self, field, as_date(getattr(self, field)))
        if self.installed_on and self.installed_on < self.purchased_on:
            raise DomainError('meter installed before purchase')
        if self.removed_on and (not self.installed_on or self.removed_on < self.installed_on):
            raise DomainError('invalid meter removal date')


@dataclass(frozen=True)
class MeterCustodyEvent:
    event_id: str
    meter_id: str
    action: str
    occurred_at: datetime
    actor_id: str
    witness_id: str
    property_ref: str
    counter: Decimal
    evidence_ref: str

    def __post_init__(self):
        for field in ('event_id', 'meter_id', 'actor_id', 'witness_id', 'evidence_ref'):
            identifier(getattr(self, field), field)
        if self.action not in {'install', 'suspend', 'resume', 'remove', 'scrap'}:
            raise DomainError('unsupported meter custody action')
        object.__setattr__(self, 'occurred_at', as_utc(self.occurred_at))
        object.__setattr__(self, 'counter', decimal_number(self.counter, field='counter'))
        if self.actor_id == self.witness_id:
            raise DomainError('meter custody requires independent witness')
        if self.property_ref:
            identifier(self.property_ref, 'property_ref')


def apply_custody(meter: MeterAsset, event: MeterCustodyEvent,
                  prior_events: Iterable[MeterCustodyEvent] = ()) -> MeterAsset:
    if event.meter_id != meter.meter_id:
        raise DomainError('custody event for different meter')
    if any(e.event_id == event.event_id for e in prior_events):
        raise DomainError('duplicate meter custody event')
    if event.occurred_at.date() < meter.purchased_on:
        raise DomainError('custody event predates purchase')
    transitions = {
        (MeterState.WAREHOUSE, 'install'): MeterState.INSTALLED,
        (MeterState.INSTALLED, 'suspend'): MeterState.SUSPENDED,
        (MeterState.SUSPENDED, 'resume'): MeterState.INSTALLED,
        (MeterState.INSTALLED, 'remove'): MeterState.REMOVED,
        (MeterState.SUSPENDED, 'remove'): MeterState.REMOVED,
        (MeterState.REMOVED, 'scrap'): MeterState.SCRAPPED,
        (MeterState.WAREHOUSE, 'scrap'): MeterState.SCRAPPED,
    }
    new_state = transitions.get((meter.state, event.action))
    if new_state is None:
        raise DomainError('unsupported meter state transition')
    if event.action == 'install':
        if not event.property_ref:
            raise DomainError('installation requires property reference')
        return replace(meter, state=new_state, property_ref=event.property_ref,
                       installed_on=event.occurred_at.date())
    if event.action == 'remove':
        if event.property_ref != meter.property_ref:
            raise DomainError('meter removal property mismatch')
        return replace(meter, state=new_state, removed_on=event.occurred_at.date())
    return replace(meter, state=new_state)


@dataclass(frozen=True)
class AccuracyBand:
    policy_id: str
    flow_point: str
    allowed_under_registration_pct: Decimal
    allowed_over_registration_pct: Decimal
    effective_on: date

    def __post_init__(self):
        identifier(self.policy_id, 'policy_id')
        identifier(self.flow_point, 'flow_point')
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        for field in ('allowed_under_registration_pct', 'allowed_over_registration_pct'):
            rate = decimal_number(getattr(self, field), field=field)
            if rate > Decimal('100'):
                raise DomainError('accuracy tolerance percent exceeds 100')
            object.__setattr__(self, field, rate)


@dataclass(frozen=True)
class BenchTest:
    test_id: str
    meter_id: str
    tested_at: datetime
    test_point: str
    reference_volume: Decimal
    registered_volume: Decimal
    laboratory_id: str
    technician_id: str
    calibration_ref: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('test_id', 'meter_id', 'test_point', 'laboratory_id',
                     'technician_id', 'calibration_ref', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'tested_at', as_utc(self.tested_at))
        for name in ('reference_volume', 'registered_volume'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.reference_volume <= 0:
            raise DomainError('positive reference volume required for accuracy test')


@dataclass(frozen=True)
class AccuracyDecision:
    test_id: str
    meter_id: str
    error_percent: Decimal
    within_policy: bool
    policy_id: str
    warning: str


def assess_accuracy(tests: Iterable[BenchTest], bands: Iterable[AccuracyBand]) -> tuple[AccuracyDecision, ...]:
    tests = unique_by(tests, lambda t: t.test_id)
    bands = unique_by(bands, lambda b: (b.policy_id, b.flow_point, b.effective_on))
    result = []
    for test in sorted(tests, key=lambda t: (t.tested_at, t.test_id)):
        choices = [p for p in bands if p.flow_point == test.test_point
                   and p.effective_on <= test.tested_at.date()]
        if not choices:
            raise DomainError('missing explicit accuracy policy')
        recent = max(p.effective_on for p in choices)
        matching = [p for p in choices if p.effective_on == recent]
        if len(matching) != 1:
            raise DomainError('ambiguous accuracy policy for test')
        band = matching[0]
        error = (test.registered_volume - test.reference_volume) / test.reference_volume * Decimal('100')
        passed = -band.allowed_under_registration_pct <= error <= band.allowed_over_registration_pct
        result.append(AccuracyDecision(test.test_id, test.meter_id,
                                       error.quantize(Decimal('.001')), passed,
                                       band.policy_id, '' if passed else 'REQUIRES_METROLOGIST_REVIEW'))
    return tuple(result)


@dataclass(frozen=True)
class CounterObservation:
    observation_id: str
    meter_id: str
    read_at: datetime
    count: Decimal
    reader_id: str
    source: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('observation_id', 'meter_id', 'reader_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'read_at', as_utc(self.read_at))
        object.__setattr__(self, 'count', decimal_number(self.count, field='count'))
        if self.source not in {'field', 'remote', 'bench', 'handover'}:
            raise DomainError('unsupported counter observation source')


@dataclass(frozen=True)
class CounterInterval:
    meter_id: str
    from_id: str
    to_id: str
    elapsed_days: Decimal
    consumption: Decimal | None
    rollover_assumed: bool
    warnings: tuple[str, ...]


def review_meter_intervals(meter: MeterAsset,
                           observations: Sequence[CounterObservation],
                           *, assume_rollover: bool = False) -> tuple[CounterInterval, ...]:
    observations = unique_by(observations, lambda x: x.observation_id)
    if any(x.meter_id != meter.meter_id for x in observations):
        raise DomainError('counter observations from another meter')
    observations = sorted(observations, key=lambda x: (x.read_at, x.observation_id))
    result = []
    for earlier, later in zip(observations, observations[1:]):
        warnings = []
        days = Decimal(str((later.read_at - earlier.read_at).total_seconds() / 86400))
        if days <= 0:
            warnings.append('NON_INCREASING_OBSERVATION_TIME')
        if later.count >= earlier.count:
            volume = later.count - earlier.count
            rollover = False
        elif assume_rollover and meter.max_counter is not None:
            volume = meter.max_counter - earlier.count + later.count
            rollover = True
            warnings.append('ROLLOVER_REQUIRES_PHYSICAL_CONFIRMATION')
        else:
            volume = None
            rollover = False
            warnings.append('COUNTER_REGRESSION_NOT_BILLABLE')
        if meter.max_counter is not None and (earlier.count > meter.max_counter
                                              or later.count > meter.max_counter):
            volume = None
            warnings.append('COUNTER_EXCEEDS_DECLARED_CAPACITY')
        if meter.installed_on is not None and earlier.read_at.date() < meter.installed_on:
            warnings.append('READING_BEFORE_INSTALLATION')
        if meter.removed_on is not None and later.read_at.date() > meter.removed_on:
            warnings.append('READING_AFTER_REMOVAL')
        result.append(CounterInterval(meter.meter_id, earlier.observation_id,
                                      later.observation_id, days, volume,
                                      rollover, tuple(warnings)))
    return tuple(result)


@dataclass(frozen=True)
class ReplacementHandoff:
    old_meter_id: str
    new_meter_id: str
    property_ref: str
    removed_on: date
    old_final_counter: Decimal
    new_initial_counter: Decimal
    installer_id: str
    verifier_id: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('old_meter_id', 'new_meter_id', 'property_ref',
                     'installer_id', 'verifier_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'removed_on', as_date(self.removed_on))
        for name in ('old_final_counter', 'new_initial_counter'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.old_meter_id == self.new_meter_id or self.installer_id == self.verifier_id:
            raise DomainError('independent meter replacement verification required')


def verify_replacement(old: MeterAsset, new: MeterAsset,
                       handoff: ReplacementHandoff) -> tuple[str, ...]:
    findings = []
    if old.meter_id != handoff.old_meter_id or new.meter_id != handoff.new_meter_id:
        raise DomainError('replacement meter identity mismatch')
    if old.property_ref != handoff.property_ref or new.property_ref != handoff.property_ref:
        findings.append('PROPERTY_ASSOCIATION_MISMATCH')
    if old.removed_on != handoff.removed_on or new.installed_on != handoff.removed_on:
        findings.append('HANDOVER_DATE_MISMATCH')
    if old.state != MeterState.REMOVED or new.state != MeterState.INSTALLED:
        findings.append('CUSTODY_STATE_NOT_FINAL')
    if new.initial_counter != handoff.new_initial_counter:
        findings.append('NEW_METER_START_COUNTER_MISMATCH')
    if old.max_counter is not None and handoff.old_final_counter > old.max_counter:
        findings.append('OLD_METER_FINAL_COUNTER_EXCEEDS_CAPACITY')
    return tuple(findings)
