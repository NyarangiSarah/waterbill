"""Evidence-led leakage investigations, independent verification and estimates.

An anomaly is not proof of an underground leak. Review proposals do not
operate valves, certify network safety, or bill any customer.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from statistics import median
from typing import Iterable, Sequence

from .common import DomainError, as_date, as_utc, decimal_number, identifier, unique_by


class LeakState(str, Enum):
    REPORTED = 'reported'
    SCREENING = 'screening'
    INVESTIGATING = 'investigating'
    CONFIRMED = 'confirmed'
    REPAIR_PLANNED = 'repair_planned'
    REPAIRED = 'repaired'
    VERIFIED = 'verified'
    DISMISSED = 'dismissed'


@dataclass(frozen=True)
class LeakReport:
    report_id: str
    zone_id: str
    asset_id: str | None
    reported_at: datetime
    reporter_id: str
    source: str
    description: str
    evidence_ref: str
    pressure_loss: bool = False
    visible_water: bool = False
    public_safety_risk: bool = False

    def __post_init__(self):
        for name in ('report_id', 'zone_id', 'reporter_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        if self.asset_id:
            identifier(self.asset_id, 'asset_id')
        object.__setattr__(self, 'reported_at', as_utc(self.reported_at))
        if self.source not in {'customer', 'crew', 'sensor', 'audit', 'contractor'}:
            raise DomainError('unsupported leak report source')
        if not self.description.strip() or len(self.description) > 2000:
            raise DomainError('leak report needs a bounded description')


@dataclass(frozen=True)
class AcousticObservation:
    observation_id: str
    zone_id: str
    measured_at: datetime
    instrument_id: str
    technician_id: str
    background_db: Decimal
    peak_db: Decimal
    confidence: Decimal
    evidence_ref: str
    calibrated_on: date | None = None

    def __post_init__(self):
        for name in ('observation_id', 'zone_id', 'instrument_id', 'technician_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'measured_at', as_utc(self.measured_at))
        for name in ('background_db', 'peak_db'):
            v = decimal_number(getattr(self, name), field=name, negative=True)
            if not Decimal('-120') <= v <= Decimal('180'):
                raise DomainError('acoustic level outside supported instrument range')
            object.__setattr__(self, name, v)
        if self.peak_db < self.background_db:
            raise DomainError('peak acoustic level below background')
        conf = decimal_number(self.confidence, field='confidence')
        if conf > 1:
            raise DomainError('confidence must be between zero and one')
        object.__setattr__(self, 'confidence', conf)
        if self.calibrated_on is not None:
            object.__setattr__(self, 'calibrated_on', as_date(self.calibrated_on))
            if self.calibrated_on > self.measured_at.date():
                raise DomainError('calibration date cannot be future of measurement')


@dataclass(frozen=True)
class FlowObservation:
    record_id: str
    zone_id: str
    observed_at: datetime
    flow_lps: Decimal
    instrument_id: str
    quality: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('record_id', 'zone_id', 'instrument_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'observed_at', as_utc(self.observed_at))
        object.__setattr__(self, 'flow_lps', decimal_number(self.flow_lps, field='flow_lps'))
        if self.quality not in {'verified', 'provisional', 'invalid'}:
            raise DomainError('unsupported flow quality')


@dataclass(frozen=True)
class LeakCase:
    case_id: str
    zone_id: str
    opened_at: datetime
    opened_by: str
    state: LeakState
    primary_report_id: str
    assigned_investigator: str = ''
    confirmer_id: str = ''
    repair_order_ref: str = ''
    verifier_id: str = ''
    last_event_at: datetime | None = None

    def __post_init__(self):
        for name in ('case_id', 'zone_id', 'opened_by', 'primary_report_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'opened_at', as_utc(self.opened_at))
        object.__setattr__(self, 'state', LeakState(self.state))
        if self.last_event_at is not None:
            last = as_utc(self.last_event_at)
            if last < self.opened_at:
                raise DomainError('last case event predates opening')
            object.__setattr__(self, 'last_event_at', last)


@dataclass(frozen=True)
class LeakEvent:
    event_id: str
    case_id: str
    actor_id: str
    occurred_at: datetime
    action: str
    evidence_ref: str
    subject_ref: str = ''
    explanation: str = ''

    def __post_init__(self):
        for name in ('event_id', 'case_id', 'actor_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'occurred_at', as_utc(self.occurred_at))
        if self.action not in {'triage', 'assign', 'confirm', 'dismiss', 'plan_repair',
                               'complete_repair', 'verify', 'reopen'}:
            raise DomainError('unsupported leak case transition')
        if self.subject_ref:
            identifier(self.subject_ref, 'subject_ref')


TRANSITIONS = {
    LeakState.REPORTED: {'triage': LeakState.SCREENING},
    LeakState.SCREENING: {'assign': LeakState.INVESTIGATING, 'dismiss': LeakState.DISMISSED},
    LeakState.INVESTIGATING: {'confirm': LeakState.CONFIRMED, 'dismiss': LeakState.DISMISSED},
    LeakState.CONFIRMED: {'plan_repair': LeakState.REPAIR_PLANNED},
    LeakState.REPAIR_PLANNED: {'complete_repair': LeakState.REPAIRED},
    LeakState.REPAIRED: {'verify': LeakState.VERIFIED, 'reopen': LeakState.INVESTIGATING},
    LeakState.DISMISSED: {'reopen': LeakState.INVESTIGATING},
    LeakState.VERIFIED: {'reopen': LeakState.INVESTIGATING},
}


def advance_leak_case(case: LeakCase, event: LeakEvent,
                      history: Iterable[LeakEvent] = ()) -> LeakCase:
    if case.case_id != event.case_id:
        raise DomainError('leak event targets another case')
    if any(e.event_id == event.event_id for e in history):
        raise DomainError('duplicate leak event')
    if event.occurred_at < (case.last_event_at or case.opened_at):
        raise DomainError('leak event out of chronological order')
    next_state = TRANSITIONS.get(case.state, {}).get(event.action)
    if next_state is None:
        raise DomainError('illegal leak case transition')
    changes = {'state': next_state, 'last_event_at': event.occurred_at}
    if event.action == 'assign':
        if event.actor_id == case.opened_by or not event.subject_ref:
            raise DomainError('assignments require an independent lead and named technician')
        changes['assigned_investigator'] = event.subject_ref
    if event.action == 'confirm':
        if not case.assigned_investigator or event.actor_id == case.assigned_investigator:
            raise DomainError('independent leak confirmation required')
        changes['confirmer_id'] = event.actor_id
    if event.action == 'plan_repair':
        if not event.subject_ref:
            raise DomainError('repair plan requires work-order reference')
        changes['repair_order_ref'] = event.subject_ref
    if event.action == 'complete_repair':
        if event.actor_id != case.assigned_investigator:
            raise DomainError('only assigned technician may declare repair complete')
    if event.action == 'verify':
        if event.actor_id in {case.assigned_investigator, case.confirmer_id, case.opened_by}:
            raise DomainError('repair closure requires another independent verifier')
        changes['verifier_id'] = event.actor_id
    if event.action == 'reopen':
        changes.update(confirmer_id='', verifier_id='', repair_order_ref='')
    return replace(case, **changes)


@dataclass(frozen=True)
class LeakSignal:
    zone_id: str
    night_flow_delta: Decimal | None
    acoustic_excess: Decimal | None
    reports: int
    safety_risk: bool
    evidence_count: int
    assessment: str
    confidence: str
    warnings: tuple[str, ...]


def screen_leak_signals(reports: Iterable[LeakReport],
                        acoustic: Iterable[AcousticObservation],
                        current_flows: Iterable[FlowObservation],
                        historical_flows: Iterable[FlowObservation],
                        *, as_of: datetime, max_age_hours: int = 96) -> tuple[LeakSignal, ...]:
    """Triages potential anomalies while retaining absent evidence as unknown."""
    as_of = as_utc(as_of)
    if not 1 <= max_age_hours <= 720:
        raise DomainError('invalid observation freshness')
    reports = unique_by(reports, lambda r: r.report_id)
    acoustic = unique_by(acoustic, lambda r: r.observation_id)
    current_flows = unique_by(current_flows, lambda r: r.record_id)
    historical_flows = unique_by(historical_flows, lambda r: r.record_id)
    cutoff = as_of - timedelta(hours=max_age_hours)
    for records, attribute in [(reports, 'reported_at'), (acoustic, 'measured_at'),
                               (current_flows, 'observed_at'), (historical_flows, 'observed_at')]:
        if any(getattr(x, attribute) > as_of for x in records):
            raise DomainError('future-dated evidence in leakage review')
    zones = {x.zone_id for collection in (reports, acoustic, current_flows, historical_flows)
             for x in collection}
    signals = []
    for zone in sorted(zones):
        rs = [r for r in reports if r.zone_id == zone and r.reported_at >= cutoff]
        acoustics = [r for r in acoustic if r.zone_id == zone and r.measured_at >= cutoff]
        recent = [f.flow_lps for f in current_flows if f.zone_id == zone
                  and f.observed_at >= cutoff and f.quality == 'verified']
        baseline = [f.flow_lps for f in historical_flows if f.zone_id == zone
                    and f.quality == 'verified' and f.observed_at < cutoff]
        delta = ((Decimal(str(median(recent))) - Decimal(str(median(baseline))))
                 if recent and baseline else None)
        excess = max((a.peak_db - a.background_db for a in acoustics), default=None)
        safety = any(r.public_safety_risk for r in rs)
        count = len(rs) + len(acoustics) + len(recent)
        flags = []
        if not baseline:
            flags.append('MISSING_VERIFIED_BASELINE')
        if not recent:
            flags.append('MISSING_RECENT_VERIFIED_FLOW')
        if not acoustics:
            flags.append('NO_ACOUSTIC_EVIDENCE')
        if any(a.calibrated_on is None for a in acoustics):
            flags.append('UNCALIBRATED_ACOUSTIC_OBSERVATION')
        if safety:
            assessment = 'URGENT_SAFETY_REVIEW'
        elif delta is not None and delta > 0 and (excess is not None or rs):
            assessment = 'INVESTIGATE'
        elif rs or acoustics:
            assessment = 'SCREEN'
        else:
            assessment = 'INSUFFICIENT_EVIDENCE'
        confidence = 'multi_source' if rs and recent and acoustics else 'provisional'
        signals.append(LeakSignal(zone, delta, excess, len(rs), safety, count,
                                  assessment, confidence, tuple(flags)))
    return tuple(signals)


@dataclass(frozen=True)
class RepairValidation:
    case_id: str
    before_median_lps: Decimal | None
    after_median_lps: Decimal | None
    change_lps: Decimal | None
    estimated_daily_volume_reduction_m3: Decimal | None
    comparable: bool
    reasons: tuple[str, ...]


def compare_repair_flows(case: LeakCase, before: Sequence[FlowObservation],
                         after: Sequence[FlowObservation], *, min_samples: int = 3) -> RepairValidation:
    if case.state not in {LeakState.REPAIRED, LeakState.VERIFIED}:
        raise DomainError('cannot validate unrepaired case')
    if not 1 <= min_samples <= 10000:
        raise DomainError('invalid minimum sample size')
    reasons = []
    base = [x.flow_lps for x in before if x.zone_id == case.zone_id and x.quality == 'verified']
    follow = [x.flow_lps for x in after if x.zone_id == case.zone_id and x.quality == 'verified']
    if len(base) < min_samples or len(follow) < min_samples:
        reasons.append('INSUFFICIENT_COMPARABLE_SAMPLES')
    if {x.instrument_id for x in before} != {x.instrument_id for x in after}:
        reasons.append('DIFFERENT_INSTRUMENT_SETS')
    if before and after and max(x.observed_at for x in before) >= min(x.observed_at for x in after):
        reasons.append('OVERLAPPING_OBSERVATION_WINDOWS')
    old = Decimal(str(median(base))) if base else None
    new = Decimal(str(median(follow))) if follow else None
    change = old - new if old is not None and new is not None else None
    return RepairValidation(case.case_id, old, new, change,
                            change * Decimal('86.4') if change is not None and not reasons else None,
                            not reasons, tuple(reasons))


def leak_case_summary(cases: Iterable[LeakCase], as_of: datetime) -> dict[str, object]:
    as_of = as_utc(as_of)
    cases = unique_by(cases, lambda c: c.case_id)
    by_state = defaultdict(int)
    by_zone = defaultdict(int)
    aging = []
    for case in cases:
        if case.opened_at > as_of:
            raise DomainError('case opened in the future')
        by_state[case.state.value] += 1
        by_zone[case.zone_id] += 1
        if case.state not in {LeakState.VERIFIED, LeakState.DISMISSED}:
            aging.append((case.case_id, (as_of - case.opened_at).days))
    return {'total': len(cases), 'states': dict(sorted(by_state.items())),
            'zones': dict(sorted(by_zone.items())),
            'open_case_days': tuple(sorted(aging, key=lambda a: (-a[1], a[0])))}
