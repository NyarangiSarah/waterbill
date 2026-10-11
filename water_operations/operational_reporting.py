"""Metric provenance, privacy thresholds, analytic rollups and safe export.

Data are aggregated only after the caller provides typed, independently
validated observations. Unlike direct SQL reporting, this module never
executes arbitrary queries or grants access to customer-level records.
"""
from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from hashlib import sha256
from typing import Iterable, Mapping, Sequence

from .common import DomainError, as_date, decimal_number, identifier, unique_by


class Aggregation(str, Enum):
    SUM = 'sum'
    AVERAGE = 'average'
    MIN = 'min'
    MAX = 'max'
    COUNT = 'count'
    DISTINCT = 'distinct'
    RATE = 'rate'


@dataclass(frozen=True)
class MetricDefinition:
    metric_id: str
    title: str
    unit: str
    aggregation: Aggregation
    valid_from: date
    nullable: bool
    scope: str
    source_system: str
    numerator: str = ''
    denominator: str = ''
    scale: Decimal = Decimal('1')

    def __post_init__(self):
        for field in ('metric_id', 'unit', 'scope', 'source_system'):
            identifier(getattr(self, field), field)
        if not self.title.strip():
            raise DomainError('metric title required')
        object.__setattr__(self, 'aggregation', Aggregation(self.aggregation))
        object.__setattr__(self, 'valid_from', as_date(self.valid_from))
        object.__setattr__(self, 'scale', decimal_number(self.scale, field='scale'))
        if self.aggregation == Aggregation.RATE:
            if not self.numerator or not self.denominator:
                raise DomainError('rate metric requires numerator and denominator')
            identifier(self.numerator, 'numerator')
            identifier(self.denominator, 'denominator')
        elif self.numerator or self.denominator:
            raise DomainError('non-rate metric cannot specify ratio components')


@dataclass(frozen=True)
class MetricObservation:
    observation_id: str
    metric_id: str
    record_id: str
    branch_id: str
    zone_id: str
    observed_on: date
    value: Decimal | None
    source_digest: str
    quality: str
    customer_ref: str = ''

    def __post_init__(self):
        for name in ('observation_id', 'metric_id', 'record_id', 'branch_id',
                     'zone_id'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'observed_on', as_date(self.observed_on))
        if self.value is not None:
            object.__setattr__(self, 'value', decimal_number(self.value,
                                 field='value', negative=True))
        if len(self.source_digest) != 64 or any(c not in '0123456789abcdef' for c in self.source_digest):
            raise DomainError('source digest must be lowercase sha256')
        if self.quality not in {'verified', 'provisional', 'invalid'}:
            raise DomainError('metric observation requires explicit quality')
        if self.customer_ref:
            identifier(self.customer_ref, 'customer_ref')


@dataclass(frozen=True)
class MetricSlice:
    metric_id: str
    group_key: str
    interval_start: date
    interval_end: date
    value: Decimal | None
    accepted_count: int
    rejected_count: int
    distinct_sources: int
    suppressed: bool
    warnings: tuple[str, ...]
    lineage_digest: str


@dataclass(frozen=True)
class ReportRequest:
    report_id: str
    metrics: tuple[str, ...]
    start: date
    end: date
    dimension: str
    verified_only: bool = True
    min_group_size: int = 5
    suppress_customer_rows: bool = True
    max_results: int = 1000

    def __post_init__(self):
        identifier(self.report_id, 'report_id')
        object.__setattr__(self, 'start', as_date(self.start))
        object.__setattr__(self, 'end', as_date(self.end))
        if self.end < self.start or (self.end - self.start).days > 3650:
            raise DomainError('unsupported reporting window')
        if not self.metrics or len(set(self.metrics)) != len(self.metrics):
            raise DomainError('report metrics must be a nonempty unique list')
        for metric_id in self.metrics:
            identifier(metric_id, 'metric_id')
        if self.dimension not in {'branch', 'zone', 'month', 'day'}:
            raise DomainError('unsupported reporting dimension')
        if not 2 <= self.min_group_size <= 100000:
            raise DomainError('invalid privacy suppression threshold')
        if not 1 <= self.max_results <= 100000:
            raise DomainError('report result limit outside supported range')


def _dimension(row: MetricObservation, dimension: str) -> str:
    if dimension == 'branch':
        return row.branch_id
    if dimension == 'zone':
        return row.zone_id
    if dimension == 'month':
        return row.observed_on.strftime('%Y-%m')
    return row.observed_on.isoformat()


def _lineage(rows: Sequence[MetricObservation]) -> str:
    payload = '\n'.join(sorted(r.observation_id + ':' + r.source_digest for r in rows))
    return sha256(payload.encode('utf-8')).hexdigest()


def _aggregate(metric: MetricDefinition, rows: Sequence[MetricObservation]) -> Decimal | None:
    values = [r.value for r in rows if r.value is not None]
    if metric.aggregation == Aggregation.COUNT:
        return Decimal(len(values))
    if metric.aggregation == Aggregation.DISTINCT:
        return Decimal(len({r.record_id for r in rows if r.value is not None}))
    if not values:
        return None
    if metric.aggregation == Aggregation.SUM:
        return sum(values, Decimal('0')) * metric.scale
    if metric.aggregation == Aggregation.AVERAGE:
        return sum(values, Decimal('0')) / Decimal(len(values)) * metric.scale
    if metric.aggregation == Aggregation.MIN:
        return min(values) * metric.scale
    if metric.aggregation == Aggregation.MAX:
        return max(values) * metric.scale
    raise DomainError('rate metric requires separate numerator and denominator analysis')


def build_report(request: ReportRequest, definitions: Iterable[MetricDefinition],
                 observations: Iterable[MetricObservation]) -> tuple[MetricSlice, ...]:
    definitions = unique_by(definitions, lambda m: m.metric_id)
    observations = unique_by(observations, lambda o: o.observation_id)
    known = {m.metric_id: m for m in definitions}
    if not set(request.metrics) <= set(known):
        raise DomainError('report references unknown metric definitions')
    accepted = defaultdict(list)
    rejected = defaultdict(list)
    for row in observations:
        if not request.start <= row.observed_on <= request.end or row.metric_id not in request.metrics:
            continue
        definition = known[row.metric_id]
        if row.observed_on < definition.valid_from:
            raise DomainError('metric observations predate configured metric definition')
        key = (row.metric_id, _dimension(row, request.dimension))
        if row.quality == 'invalid' or (request.verified_only and row.quality != 'verified'):
            rejected[key].append(row)
        elif row.value is None and not definition.nullable:
            rejected[key].append(row)
        else:
            accepted[key].append(row)
    keys = sorted(set(accepted) | set(rejected))
    if len(keys) > request.max_results:
        raise DomainError('metric report would exceed bounded result size')
    slices = []
    for metric_id, group in keys:
        definition = known[metric_id]
        records = accepted.get((metric_id, group), [])
        rejects = rejected.get((metric_id, group), [])
        distinct = len({r.customer_ref or r.record_id for r in records})
        suppressed = request.suppress_customer_rows and distinct < request.min_group_size
        warnings = []
        if rejects:
            warnings.append('REJECTED_OR_UNVERIFIED_INPUTS')
        if not records:
            warnings.append('NO_VERIFIED_OBSERVATIONS')
        if definition.aggregation == Aggregation.RATE:
            warnings.append('RATE_CALCULATED_SEPARATELY')
            value = None
        else:
            value = None if suppressed else _aggregate(definition, records)
        if suppressed:
            warnings.append('SMALL_GROUP_PRIVACY_SUPPRESSION')
        slices.append(MetricSlice(metric_id, group, request.start, request.end, value,
                                  len(records), len(rejects), distinct, suppressed,
                                  tuple(warnings), _lineage(records)))
    return tuple(slices)


@dataclass(frozen=True)
class RateSlice:
    metric_id: str
    group_key: str
    numerator: Decimal | None
    denominator: Decimal | None
    value: Decimal | None
    suppressed: bool
    warnings: tuple[str, ...]


def derive_rate(metric: MetricDefinition, slices: Iterable[MetricSlice]) -> tuple[RateSlice, ...]:
    if metric.aggregation != Aggregation.RATE:
        raise DomainError('derive_rate only supports rate definitions')
    slices = unique_by(slices, lambda s: (s.metric_id, s.group_key))
    by_group = defaultdict(dict)
    for s in slices:
        if s.metric_id in {metric.numerator, metric.denominator}:
            by_group[s.group_key][s.metric_id] = s
    output = []
    for group, found in sorted(by_group.items()):
        a = found.get(metric.numerator)
        b = found.get(metric.denominator)
        reasons = []
        if a is None or b is None:
            reasons.append('RATE_COMPONENT_MISSING')
        elif a.suppressed or b.suppressed:
            reasons.append('RATE_COMPONENT_SUPPRESSED')
        elif a.value is None or b.value is None:
            reasons.append('RATE_COMPONENT_HAS_NO_VALUE')
        elif b.value == 0:
            reasons.append('ZERO_DENOMINATOR')
        value = None if reasons else a.value / b.value * metric.scale
        output.append(RateSlice(metric.metric_id, group,
                                a.value if a and not a.suppressed else None,
                                b.value if b and not b.suppressed else None,
                                value, bool(reasons), tuple(reasons)))
    return tuple(output)


@dataclass(frozen=True)
class Comparison:
    metric_id: str
    group_key: str
    prior_value: Decimal | None
    current_value: Decimal | None
    absolute_change: Decimal | None
    percentage_change: Decimal | None
    warnings: tuple[str, ...]


def compare_periods(prior: Iterable[MetricSlice], current: Iterable[MetricSlice]) -> tuple[Comparison, ...]:
    prior = unique_by(prior, lambda x: (x.metric_id, x.group_key))
    current = unique_by(current, lambda x: (x.metric_id, x.group_key))
    old = {(r.metric_id, r.group_key): r for r in prior}
    new = {(r.metric_id, r.group_key): r for r in current}
    output = []
    for key in sorted(set(old) | set(new)):
        a, b = old.get(key), new.get(key)
        reasons = []
        if a is None or b is None:
            reasons.append('MISSING_COMPARISON_PERIOD')
        if (a and a.suppressed) or (b and b.suppressed):
            reasons.append('PRIVACY_SUPPRESSED')
        av = a.value if a and not a.suppressed else None
        bv = b.value if b and not b.suppressed else None
        change = bv - av if av is not None and bv is not None else None
        pct = change / av * 100 if change is not None and av != 0 else None
        if change is not None and av == 0:
            reasons.append('ZERO_BASELINE_PERCENT_UNDEFINED')
        output.append(Comparison(key[0], key[1], av, bv, change, pct, tuple(reasons)))
    return tuple(output)


def _safe_csv_cell(value: object) -> str:
    text = '' if value is None else str(value)
    # Spreadsheet applications can interpret leading formula operators.
    if text.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'" + text
    return text


def export_report_csv(slices: Iterable[MetricSlice], *, max_rows: int = 50000) -> str:
    slices = tuple(slices)
    if len(slices) > max_rows:
        raise DomainError('report export exceeds configured row limit')
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(['metric_id', 'group', 'start', 'end', 'value', 'verified_count',
                     'rejected_count', 'suppressed', 'lineage_sha256', 'warnings'])
    for row in slices:
        writer.writerow([_safe_csv_cell(row.metric_id), _safe_csv_cell(row.group_key),
                         row.interval_start.isoformat(), row.interval_end.isoformat(),
                         '' if row.suppressed else _safe_csv_cell(row.value),
                         row.accepted_count, row.rejected_count,
                         'yes' if row.suppressed else 'no', row.lineage_digest,
                         '|'.join(row.warnings)])
    return stream.getvalue()


def report_fingerprint(slices: Iterable[MetricSlice]) -> str:
    document = [{'metric': s.metric_id, 'group': s.group_key,
                 'period': [s.interval_start.isoformat(), s.interval_end.isoformat()],
                 'value': str(s.value) if s.value is not None and not s.suppressed else None,
                 'lineage': s.lineage_digest, 'suppressed': s.suppressed}
                for s in sorted(slices, key=lambda x: (x.metric_id, x.group_key))]
    return sha256(json.dumps(document, separators=(',', ':'), sort_keys=True).encode('utf-8')).hexdigest()
