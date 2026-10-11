"""District Metered Area (DMA) balancing with explicit data-quality exclusions.

DMA figures are estimates from selected, documented meter intervals; they are
not proof of physical leakage. Import/export boundaries, shared supplies and
meter uncertainty must be resolved by an engineer before regulatory use.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum
from statistics import median
from typing import Iterable, Mapping, Sequence

from .common import DomainError, as_date, decimal_number, identifier, volume, unique_by


class BoundaryKind(str, Enum):
    IMPORT = 'import'
    EXPORT = 'export'
    INTERNAL = 'internal'


@dataclass(frozen=True)
class District:
    district_id: str
    name: str
    parent_id: str = ''
    authorized_unmetered_m3: Decimal = Decimal('0')
    coverage_ratio: Decimal = Decimal('1')

    def __post_init__(self):
        identifier(self.district_id,'district_id')
        if self.parent_id:
            identifier(self.parent_id,'parent_id')
            if self.parent_id == self.district_id:
                raise DomainError('district cannot be its own parent')
        if not self.name.strip():
            raise DomainError('district name required')
        object.__setattr__(self,'authorized_unmetered_m3',volume(self.authorized_unmetered_m3))
        coverage = decimal_number(self.coverage_ratio,field='coverage_ratio')
        if coverage <= 0 or coverage > 1:
            raise DomainError('coverage_ratio outside (0,1]')
        object.__setattr__(self,'coverage_ratio',coverage)


@dataclass(frozen=True)
class BoundaryMeter:
    meter_id: str
    district_id: str
    kind: BoundaryKind
    in_service_from: date
    in_service_through: date | None = None
    meter_error_fraction: Decimal = Decimal('0.02')

    def __post_init__(self):
        identifier(self.meter_id,'meter_id')
        identifier(self.district_id,'district_id')
        object.__setattr__(self,'kind',BoundaryKind(self.kind))
        object.__setattr__(self,'in_service_from',as_date(self.in_service_from))
        if self.in_service_through is not None:
            object.__setattr__(self,'in_service_through',as_date(self.in_service_through))
            if self.in_service_through < self.in_service_from:
                raise DomainError('meter service period inverted')
        error = decimal_number(self.meter_error_fraction,field='meter_error_fraction')
        if error >= 1:
            raise DomainError('meter uncertainty fraction must be < 1')
        object.__setattr__(self,'meter_error_fraction',error)


@dataclass(frozen=True)
class IntervalObservation:
    observation_id: str
    meter_id: str
    period_start: date
    period_end: date
    measured_m3: Decimal
    verified: bool
    estimated: bool
    evidence_ref: str
    calibration_on: date | None = None

    def __post_init__(self):
        for name in ('observation_id','meter_id','evidence_ref'):
            identifier(getattr(self,name),name)
        object.__setattr__(self,'period_start',as_date(self.period_start))
        object.__setattr__(self,'period_end',as_date(self.period_end))
        if self.period_end <= self.period_start:
            raise DomainError('DMA interval requires positive duration')
        if self.period_end-self.period_start > timedelta(days=366):
            raise DomainError('interval cannot exceed a year')
        object.__setattr__(self,'measured_m3',volume(self.measured_m3))
        if self.calibration_on is not None:
            object.__setattr__(self,'calibration_on',as_date(self.calibration_on))
        if self.estimated and self.verified:
            raise DomainError('estimated data cannot be field-verified')


@dataclass(frozen=True)
class CustomerVolume:
    record_id: str
    district_id: str
    period_start: date
    period_end: date
    billed_m3: Decimal
    verified: bool
    unbilled_authorized_m3: Decimal = Decimal('0')

    def __post_init__(self):
        identifier(self.record_id,'record_id')
        identifier(self.district_id,'district_id')
        object.__setattr__(self,'period_start',as_date(self.period_start))
        object.__setattr__(self,'period_end',as_date(self.period_end))
        if self.period_end <= self.period_start:
            raise DomainError('customer volume period inverted')
        object.__setattr__(self,'billed_m3',volume(self.billed_m3))
        object.__setattr__(self,'unbilled_authorized_m3',volume(self.unbilled_authorized_m3))


@dataclass(frozen=True)
class DistrictBalance:
    district_id: str
    start: date
    end: date
    imported: Decimal
    exported: Decimal
    net_input: Decimal
    billed: Decimal
    unbilled_authorized: Decimal
    water_not_accounted: Decimal | None
    non_revenue_fraction: Decimal | None
    uncertainty_m3: Decimal
    missing_boundary_meters: tuple[str, ...]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class TrendPoint:
    start: date
    end: date
    input_m3: Decimal | None
    loss_fraction: Decimal | None
    status: str


def validate_hierarchy(districts: Sequence[District]) -> None:
    by_id = {d.district_id:d for d in unique_by(districts,lambda x:x.district_id)}
    for district in districts:
        if district.parent_id and district.parent_id not in by_id:
            raise DomainError('DMA hierarchy references unknown parent')
        observed = set()
        cursor = district
        while cursor.parent_id:
            if cursor.parent_id in observed:
                raise DomainError('cycle in DMA parent relationships')
            observed.add(cursor.parent_id)
            cursor = by_id[cursor.parent_id]


def district_ancestors(district_id: str, districts: Sequence[District]) -> tuple[str, ...]:
    validate_hierarchy(districts)
    by_id = {d.district_id:d for d in districts}
    if district_id not in by_id:
        raise DomainError('unknown DMA')
    parents = []
    current = by_id[district_id]
    while current.parent_id:
        parents.append(current.parent_id)
        current = by_id[current.parent_id]
    return tuple(parents)


def select_observations(boundaries: Sequence[BoundaryMeter],
                        readings: Sequence[IntervalObservation],
                        start: date,end: date) -> tuple[dict, ...]:
    start,end = as_date(start),as_date(end)
    if end <= start:
        raise DomainError('DMA period must be positive')
    unique_by(readings,lambda x:x.observation_id)
    unique_by(boundaries,lambda x:x.meter_id)
    by_meter = defaultdict(list)
    for row in readings:
        by_meter[row.meter_id].append(row)
    outcomes = []
    for meter in sorted(boundaries,key=lambda x:x.meter_id):
        if meter.in_service_from > start or meter.in_service_through and meter.in_service_through < end:
            outcomes.append({'meter_id':meter.meter_id,'status':'OUT_OF_SERVICE','volume':None})
            continue
        candidates = [row for row in by_meter[meter.meter_id]
                      if row.period_start==start and row.period_end==end]
        if len(candidates)>1:
            outcomes.append({'meter_id':meter.meter_id,'status':'AMBIGUOUS_INTERVAL','volume':None})
        elif not candidates:
            outcomes.append({'meter_id':meter.meter_id,'status':'MISSING_INTERVAL','volume':None})
        elif candidates[0].estimated:
            outcomes.append({'meter_id':meter.meter_id,'status':'ESTIMATED_INTERVAL','volume':None})
        elif not candidates[0].verified:
            outcomes.append({'meter_id':meter.meter_id,'status':'UNVERIFIED_INTERVAL','volume':None})
        else:
            outcomes.append({'meter_id':meter.meter_id,'status':'ACCEPTED',
                             'volume':candidates[0].measured_m3})
    return tuple(outcomes)


def district_balance(district: District, boundaries: Sequence[BoundaryMeter],
                     readings: Sequence[IntervalObservation],
                     customers: Sequence[CustomerVolume], *,
                     start: date, end: date) -> DistrictBalance:
    start,end = as_date(start),as_date(end)
    active = tuple(m for m in boundaries if m.district_id == district.district_id
                   and m.kind in {BoundaryKind.IMPORT,BoundaryKind.EXPORT})
    outcomes = select_observations(active,readings,start,end)
    by_id = {m.meter_id:m for m in active}
    errors = []
    warnings = []
    if not any(m.kind==BoundaryKind.IMPORT for m in active):
        errors.append('NO_IMPORT_BOUNDARY')
    accepted = {row['meter_id']:row['volume'] for row in outcomes if row['status']=='ACCEPTED'}
    missing = tuple(sorted(row['meter_id'] for row in outcomes if row['status']!='ACCEPTED'))
    if missing:
        errors.append('UNVERIFIED_BOUNDARY_VOLUME')
    imported = sum((amount for meter_id,amount in accepted.items()
                    if by_id[meter_id].kind==BoundaryKind.IMPORT),Decimal('0'))
    exported = sum((amount for meter_id,amount in accepted.items()
                    if by_id[meter_id].kind==BoundaryKind.EXPORT),Decimal('0'))
    net = imported-exported
    if net < 0:
        errors.append('NEGATIVE_NET_INPUT')
    relevant_customers = [row for row in unique_by(customers,lambda x:x.record_id)
                          if row.district_id==district.district_id
                          and row.period_start==start and row.period_end==end]
    if any(not row.verified for row in relevant_customers):
        errors.append('UNVERIFIED_CUSTOMER_VOLUME')
    billed = sum((row.billed_m3 for row in relevant_customers if row.verified),Decimal('0'))
    authorized = sum((row.unbilled_authorized_m3 for row in relevant_customers if row.verified),Decimal('0'))
    authorized += district.authorized_unmetered_m3
    if not relevant_customers:
        warnings.append('NO_CUSTOMER_CONSUMPTION_RECORDS')
    if district.coverage_ratio < 1:
        warnings.append('PARTIAL_CUSTOMER_METER_COVERAGE')
    if billed+authorized > net:
        errors.append('ACCOUNTED_VOLUME_EXCEEDS_INPUT')
    uncertainty = sum((by_id[meter_id].meter_error_fraction*amount for meter_id,amount in accepted.items()),Decimal('0'))
    can_reconcile = not errors and not warnings
    loss = net-billed-authorized if can_reconcile else None
    fraction = (loss/net if net else None) if loss is not None else None
    return DistrictBalance(district.district_id,start,end,imported,exported,net,billed,
                           authorized,loss,fraction,uncertainty,missing,
                           tuple(errors),tuple(warnings))


def compare_districts(balances: Sequence[DistrictBalance]) -> tuple[dict, ...]:
    grouped = defaultdict(list)
    for row in balances:
        grouped[row.district_id].append(row)
    comparison = []
    for district,series in sorted(grouped.items()):
        clean = [r for r in series if r.non_revenue_fraction is not None]
        if not clean:
            comparison.append({'district_id':district,'status':'INSUFFICIENT_VERIFIED_DATA',
                               'intervals':len(series)})
            continue
        fractions = sorted(r.non_revenue_fraction for r in clean)
        m = (fractions[(len(fractions)-1)//2]+fractions[len(fractions)//2])/2
        comparison.append({'district_id':district,'status':'REVIEWED_ESTIMATE',
                           'intervals':len(series),'accepted':len(clean),
                           'median_non_revenue_fraction':m,
                           'unreconciled_intervals':len(series)-len(clean)})
    return tuple(comparison)


def rolling_loss_signal(balances: Sequence[DistrictBalance], *,
                        window: int = 5, increase_threshold: Decimal = Decimal('0.1')) -> tuple[dict, ...]:
    if not isinstance(window,int) or not 2<=window<=52:
        raise DomainError('rolling window must be 2..52')
    threshold = decimal_number(increase_threshold,field='increase_threshold')
    if threshold > 1:
        raise DomainError('threshold must be a fraction')
    by_district = defaultdict(list)
    for row in balances:
        by_district[row.district_id].append(row)
    findings = []
    for district,rows in sorted(by_district.items()):
        rows.sort(key=lambda r:(r.start,r.end))
        for idx,row in enumerate(rows):
            previous = rows[max(0,idx-window):idx]
            valid = [r.non_revenue_fraction for r in previous if r.non_revenue_fraction is not None]
            if row.non_revenue_fraction is None:
                findings.append({'district_id':district,'start':row.start,
                                 'code':'INCOMPLETE_BALANCE','fraction':None})
            elif len(valid)<2:
                findings.append({'district_id':district,'start':row.start,
                                 'code':'BASELINE_TOO_SHORT','fraction':row.non_revenue_fraction})
            elif row.non_revenue_fraction-Decimal(str(median(valid))) >= threshold:
                findings.append({'district_id':district,'start':row.start,
                                 'code':'POTENTIAL_LOSS_INCREASE','fraction':row.non_revenue_fraction})
    return tuple(findings)
