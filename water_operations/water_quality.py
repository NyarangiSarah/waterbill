"""Internal water-quality sampling and chain-of-custody evidence review.

No thresholds in this module are presented as legal, drinking-water or
national compliance limits. Clients must supply laboratory-approved policies
and have all health decisions independently reviewed by qualified personnel.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from hashlib import sha256
from typing import Iterable, Mapping, Sequence

from .common import DomainError, as_utc, decimal_number, identifier, unique_by


class SampleMatrix(str, Enum):
    RAW = 'raw'
    TREATED = 'treated'
    DISTRIBUTION = 'distribution'
    STORAGE = 'storage'
    CUSTOMER_TAP = 'customer_tap'


class ReviewState(str, Enum):
    COLLECTED = 'collected'
    RECEIVED = 'received'
    ANALYSED = 'analysed'
    REVIEW_REQUIRED = 'review_required'
    RELEASED = 'released'
    REJECTED = 'rejected'


@dataclass(frozen=True)
class AnalytePolicy:
    code: str
    unit: str
    low: Decimal | None
    high: Decimal | None
    method: str
    reporting_limit: Decimal
    maximum_hold_hours: int
    effective_on: datetime
    policy_id: str

    def __post_init__(self):
        for field in ('code', 'unit', 'method', 'policy_id'):
            identifier(getattr(self, field), field)
        object.__setattr__(self, 'effective_on', as_utc(self.effective_on))
        if self.low is None and self.high is None:
            raise DomainError('quality policy must specify at least one bound')
        for field in ('low', 'high'):
            value = getattr(self, field)
            if value is not None:
                object.__setattr__(self, field,
                                   decimal_number(value, field=field, negative=True))
        if self.low is not None and self.high is not None and self.low > self.high:
            raise DomainError('quality policy lower bound exceeds upper bound')
        object.__setattr__(self, 'reporting_limit',
                           decimal_number(self.reporting_limit, field='reporting_limit'))
        if self.reporting_limit > 1000000000:
            raise DomainError('reporting limit outside acceptable configured range')
        if not isinstance(self.maximum_hold_hours, int) or not 1 <= self.maximum_hold_hours <= 720:
            raise DomainError('maximum_hold_hours must be between 1 and 720')


@dataclass(frozen=True)
class Sample:
    sample_id: str
    location_id: str
    collected_at: datetime
    collector_id: str
    matrix: SampleMatrix
    collection_method: str
    seal_id: str
    temperature_c: Decimal | None = None
    field_notes_ref: str = ''

    def __post_init__(self):
        for name in ('sample_id', 'location_id', 'collector_id',
                     'collection_method', 'seal_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'collected_at', as_utc(self.collected_at))
        try:
            object.__setattr__(self, 'matrix', SampleMatrix(self.matrix))
        except (ValueError, TypeError) as exc:
            raise DomainError('unsupported water-quality matrix') from exc
        if self.temperature_c is not None:
            temperature = decimal_number(self.temperature_c,
                                         field='temperature_c', negative=True)
            if not Decimal('-20') <= temperature <= Decimal('80'):
                raise DomainError('sample temperature outside reviewable range')
            object.__setattr__(self, 'temperature_c', temperature)
        if self.field_notes_ref:
            identifier(self.field_notes_ref, 'field_notes_ref')


@dataclass(frozen=True)
class CustodyEvent:
    event_id: str
    sample_id: str
    at: datetime
    from_actor: str
    to_actor: str
    seal_confirmed: bool
    event_kind: str
    location_ref: str

    def __post_init__(self):
        for name in ('event_id', 'sample_id', 'from_actor', 'to_actor', 'location_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'at', as_utc(self.at))
        if self.event_kind not in {'transfer', 'receipt', 'analysis', 'storage', 'release'}:
            raise DomainError('unsupported custody event')
        if self.from_actor == self.to_actor and self.event_kind == 'transfer':
            raise DomainError('custody transfer requires distinct actors')
        if not isinstance(self.seal_confirmed, bool):
            raise DomainError('seal_confirmed must be boolean')


@dataclass(frozen=True)
class LaboratoryResult:
    result_id: str
    sample_id: str
    analyte: str
    measured: Decimal | None
    unit: str
    analysed_at: datetime
    method: str
    laboratory_id: str
    analyst_id: str
    qualifier: str = 'measured'
    instrument_reference: str = ''

    def __post_init__(self):
        for name in ('result_id', 'sample_id', 'analyte', 'unit',
                     'method', 'laboratory_id', 'analyst_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'analysed_at', as_utc(self.analysed_at))
        if self.qualifier not in {'measured', 'less_than', 'greater_than', 'not_detected', 'invalid'}:
            raise DomainError('unsupported laboratory qualifier')
        if self.qualifier == 'not_detected' and self.measured is not None:
            raise DomainError('not-detected result cannot carry a numeric value')
        if self.qualifier not in {'not_detected', 'invalid'} and self.measured is None:
            raise DomainError('numeric laboratory result missing')
        if self.measured is not None:
            object.__setattr__(self, 'measured',
                               decimal_number(self.measured, field='measured', negative=True))
        if self.instrument_reference:
            identifier(self.instrument_reference, 'instrument_reference')


@dataclass(frozen=True)
class QualityFinding:
    sample_id: str
    analyte: str
    code: str
    severity: str
    message: str
    policy_id: str = ''


@dataclass(frozen=True)
class SampleReview:
    sample_id: str
    state: ReviewState
    findings: tuple[QualityFinding, ...]
    accepted_results: tuple[str, ...]
    policy_ids: tuple[str, ...]
    reviewed_at: datetime
    needs_independent_action: bool


@dataclass(frozen=True)
class SamplingSite:
    location_id: str
    zone_id: str
    matrix: SampleMatrix
    risk_tier: int
    active: bool = True
    owner_contact_ref: str = ''

    def __post_init__(self):
        identifier(self.location_id, 'location_id')
        identifier(self.zone_id, 'zone_id')
        if self.owner_contact_ref:
            identifier(self.owner_contact_ref, 'owner_contact_ref')
        if not isinstance(self.risk_tier, int) or not 1 <= self.risk_tier <= 5:
            raise DomainError('risk tier must be 1 to 5')
        object.__setattr__(self, 'matrix', SampleMatrix(self.matrix))


def select_policy(policies: Sequence[AnalytePolicy], analyte: str,
                  at: datetime, *, unit: str) -> AnalytePolicy:
    at = as_utc(at)
    eligible = [policy for policy in policies if policy.code == analyte
                and policy.effective_on <= at]
    if not eligible:
        raise DomainError(f'no configured policy for {analyte}')
    newest = max(policy.effective_on for policy in eligible)
    latest = [policy for policy in eligible if policy.effective_on == newest]
    if len(latest) != 1:
        raise DomainError('ambiguous water quality policy revision')
    policy = latest[0]
    if policy.unit != unit:
        raise DomainError('unit mismatch: conversions require explicit method validation')
    return policy


def audit_custody(sample: Sample, events: Sequence[CustodyEvent],
                  *, as_of: datetime) -> tuple[QualityFinding, ...]:
    as_of = as_utc(as_of)
    history = sorted(unique_by((e for e in events if e.sample_id == sample.sample_id),
                               lambda e: e.event_id),
                     key=lambda e: (e.at, e.event_id))
    current = sample.collector_id
    previous = sample.collected_at
    findings = []
    if not history:
        findings.append(QualityFinding(sample.sample_id, '', 'MISSING_CUSTODY', 'error',
                                       'No custody history supplied'))
    for event in history:
        if event.at > as_of:
            findings.append(QualityFinding(sample.sample_id, '', 'FUTURE_CUSTODY', 'error',
                                           'Custody event after review timestamp'))
        if event.at < previous:
            findings.append(QualityFinding(sample.sample_id, '', 'CUSTODY_TIME_ORDER', 'error',
                                           'Out-of-order custody timestamp'))
        if event.from_actor != current:
            findings.append(QualityFinding(sample.sample_id, '', 'CUSTODY_GAP', 'error',
                                           'Custody transfer has unexpected current holder'))
        if not event.seal_confirmed:
            findings.append(QualityFinding(sample.sample_id, '', 'UNVERIFIED_SEAL', 'error',
                                           'Container seal was not confirmed'))
        current = event.to_actor
        previous = event.at
    return tuple(findings)


def assess_result(sample: Sample, result: LaboratoryResult,
                  policy: AnalytePolicy) -> tuple[QualityFinding, ...]:
    if result.sample_id != sample.sample_id or result.analyte != policy.code:
        raise DomainError('result, sample and policy identity mismatch')
    if result.unit != policy.unit or result.method != policy.method:
        return (QualityFinding(sample.sample_id, result.analyte,
                               'METHOD_OR_UNIT_MISMATCH', 'error',
                               'Method or units do not match approved internal policy', policy.policy_id),)
    findings = []
    elapsed = result.analysed_at - sample.collected_at
    if elapsed < timedelta():
        findings.append(QualityFinding(sample.sample_id, result.analyte,
                                       'ANALYSIS_PREDATES_SAMPLE', 'error',
                                       'Result predates collection', policy.policy_id))
    if elapsed > timedelta(hours=policy.maximum_hold_hours):
        findings.append(QualityFinding(sample.sample_id, result.analyte,
                                       'HOLD_TIME_EXCEEDED', 'error',
                                       'Configured holding time exceeded', policy.policy_id))
    value = result.measured
    if result.qualifier == 'invalid':
        findings.append(QualityFinding(sample.sample_id, result.analyte,
                                       'LAB_RESULT_INVALID', 'error', 'Laboratory marked result invalid',
                                       policy.policy_id))
    elif result.qualifier == 'not_detected':
        if policy.low is not None and policy.low > policy.reporting_limit:
            findings.append(QualityFinding(sample.sample_id, result.analyte,
                                           'BELOW_REQUIRED_MINIMUM_UNDETERMINED', 'warning',
                                           'Non-detect cannot demonstrate a minimum', policy.policy_id))
    elif result.qualifier in {'less_than', 'greater_than'}:
        findings.append(QualityFinding(sample.sample_id, result.analyte,
                                       'CENSORED_RESULT', 'warning',
                                       'Censored laboratory result requires manual bound review',
                                       policy.policy_id))
    elif value is not None:
        if value < policy.reporting_limit:
            findings.append(QualityFinding(sample.sample_id, result.analyte,
                                           'BELOW_REPORTING_LIMIT', 'warning',
                                           'Reported numeric value below laboratory limit', policy.policy_id))
        if policy.low is not None and value < policy.low:
            findings.append(QualityFinding(sample.sample_id, result.analyte,
                                           'INTERNAL_LOWER_BOUND', 'critical',
                                           'Below configured internal lower bound', policy.policy_id))
        if policy.high is not None and value > policy.high:
            findings.append(QualityFinding(sample.sample_id, result.analyte,
                                           'INTERNAL_UPPER_BOUND', 'critical',
                                           'Above configured internal upper bound', policy.policy_id))
    return tuple(findings)


def review_sample(sample: Sample, results: Sequence[LaboratoryResult],
                  custody: Sequence[CustodyEvent], policies: Sequence[AnalytePolicy],
                  *, at: datetime) -> SampleReview:
    at = as_utc(at)
    if at < sample.collected_at:
        raise DomainError('cannot review before sampling')
    selected = unique_by((r for r in results if r.sample_id == sample.sample_id),
                         lambda item: item.result_id)
    findings = list(audit_custody(sample, custody, as_of=at))
    accepted = []
    policy_ids = []
    tested = set()
    for result in selected:
        if result.analysed_at > at:
            findings.append(QualityFinding(sample.sample_id, result.analyte,
                                           'FUTURE_LAB_RESULT', 'error',
                                           'Laboratory result after review timestamp'))
            continue
        if result.analyte in tested:
            findings.append(QualityFinding(sample.sample_id, result.analyte,
                                           'DUPLICATE_ANALYTE_RESULT', 'error',
                                           'Multiple results need independent reconciliation'))
            continue
        tested.add(result.analyte)
        try:
            policy = select_policy(policies, result.analyte,
                                   sample.collected_at, unit=result.unit)
        except DomainError:
            findings.append(QualityFinding(sample.sample_id, result.analyte,
                                           'POLICY_UNAVAILABLE', 'error',
                                           'No unambiguous applicable internal policy'))
            continue
        policy_ids.append(policy.policy_id)
        findings.extend(assess_result(sample, result, policy))
        accepted.append(result.result_id)
    if not selected:
        findings.append(QualityFinding(sample.sample_id, '', 'NO_RESULTS', 'error',
                                       'No laboratory results available'))
    needs_action = any(f.severity in {'critical', 'error'} for f in findings)
    state = ReviewState.REVIEW_REQUIRED if findings else ReviewState.ANALYSED
    return SampleReview(sample.sample_id, state, tuple(findings),
                        tuple(accepted), tuple(sorted(set(policy_ids))), at, needs_action)


def authorize_release(review: SampleReview, reviewer_id: str, analyst_ids: Iterable[str],
                      *, explanation: str = '') -> SampleReview:
    identifier(reviewer_id, 'reviewer_id')
    if reviewer_id in set(analyst_ids):
        raise DomainError('reviewer must be independent of result analyst')
    if review.needs_independent_action:
        raise DomainError('cannot release record with unresolved error or critical finding')
    if any(finding.code == 'CENSORED_RESULT' for finding in review.findings) and not explanation.strip():
        raise DomainError('censored result release requires explanation')
    return replace(review, state=ReviewState.RELEASED)


def sample_schedule(sites: Sequence[SamplingSite], past_samples: Sequence[Sample],
                    *, at: datetime, frequency_days: Mapping[int, int]) -> tuple[dict, ...]:
    at = as_utc(at)
    sites = unique_by(sites, lambda x: x.location_id)
    seen = defaultdict(list)
    for sample in past_samples:
        if sample.collected_at <= at:
            seen[sample.location_id].append(sample.collected_at)
    rows = []
    for site in sites:
        if not site.active:
            continue
        days = frequency_days.get(site.risk_tier)
        if not isinstance(days, int) or not 1 <= days <= 365:
            raise DomainError('sampling frequency missing or invalid for tier')
        previous = max(seen.get(site.location_id, ()), default=None)
        due = previous + timedelta(days=days) if previous else at
        rows.append({'location_id': site.location_id, 'zone_id': site.zone_id,
                     'risk_tier': site.risk_tier, 'last_sample': previous,
                     'next_due': due, 'overdue': due < at})
    return tuple(sorted(rows, key=lambda item: (item['next_due'], -item['risk_tier'], item['location_id'])))


def summarize_quality(reviews: Sequence[SampleReview],
                      *, suppress_small_groups: int = 5) -> dict:
    if not isinstance(suppress_small_groups, int) or not 1 <= suppress_small_groups <= 100:
        raise DomainError('invalid privacy threshold')
    unique = unique_by(reviews, lambda r: r.sample_id)
    code_counts = defaultdict(int)
    reviewed = 0
    released = 0
    for review in unique:
        reviewed += 1
        released += review.state == ReviewState.RELEASED
        for finding in review.findings:
            code_counts[finding.code] += 1
    public_counts = {code: count if count >= suppress_small_groups else None
                     for code, count in sorted(code_counts.items())}
    return {'reviewed': reviewed, 'released': released, 'not_released': reviewed - released,
            'finding_counts': public_counts, 'suppression_threshold': suppress_small_groups,
            'warning': 'This is an internal quality-control report, not a public health certificate'}


def custody_digest(sample: Sample, events: Sequence[CustodyEvent]) -> str:
    """Content digest for audit comparison; NOT a digital signature."""
    relevant = sorted((e for e in events if e.sample_id == sample.sample_id),
                      key=lambda e: (e.at, e.event_id))
    canonical = '\n'.join(f'{e.event_id}|{e.at.isoformat()}|{e.from_actor}|{e.to_actor}|'
                          f'{int(e.seal_confirmed)}|{e.event_kind}' for e in relevant)
    return sha256(f'{sample.sample_id}\n{sample.seal_id}\n{canonical}'.encode('utf-8')).hexdigest()
