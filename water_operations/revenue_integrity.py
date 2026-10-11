"""Read-only water billing coverage, account linkage and anomaly triage.

No case is a finding of fraud. A missing receipt, unusual consumption or
identity discrepancy requires source verification and due process.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from statistics import median
from typing import Iterable, Sequence

from .common import DomainError, as_date, decimal_number, identifier, money, unique_by


@dataclass(frozen=True)
class AccountSnapshot:
    account_id: str
    meter_id: str
    zone_id: str
    customer_class: str
    effective_on: date
    is_active: bool
    approved_tariff_ref: str
    owner_review_ref: str

    def __post_init__(self):
        for name in ('account_id', 'meter_id', 'zone_id', 'customer_class',
                     'approved_tariff_ref', 'owner_review_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))


@dataclass(frozen=True)
class MeterUsagePeriod:
    period_id: str
    meter_id: str
    period_start: date
    period_end: date
    verified_volume_m3: Decimal | None
    evidence_ref: str
    reading_quality: str

    def __post_init__(self):
        for name in ('period_id', 'meter_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'period_start', as_date(self.period_start))
        object.__setattr__(self, 'period_end', as_date(self.period_end))
        if self.period_end < self.period_start:
            raise DomainError('meter usage period reversed')
        if self.verified_volume_m3 is not None:
            object.__setattr__(self, 'verified_volume_m3', decimal_number(self.verified_volume_m3,
                                                  field='verified_volume_m3'))
        if self.reading_quality not in {'verified', 'estimated', 'missing', 'invalid'}:
            raise DomainError('meter usage evidence quality invalid')
        if self.reading_quality == 'verified' and self.verified_volume_m3 is None:
            raise DomainError('verified meter period cannot lack consumption volume')


@dataclass(frozen=True)
class BilledConsumption:
    bill_id: str
    account_id: str
    period_id: str
    billed_volume_m3: Decimal
    net_charge: Decimal
    issued_on: date
    tariff_ref: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('bill_id', 'account_id', 'period_id', 'tariff_ref', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'issued_on', as_date(self.issued_on))
        object.__setattr__(self, 'billed_volume_m3', decimal_number(self.billed_volume_m3,
                                                  field='billed_volume_m3'))
        object.__setattr__(self, 'net_charge', money(self.net_charge))


@dataclass(frozen=True)
class CoverageException:
    exception_code: str
    account_id: str
    meter_id: str
    period_id: str
    observed: str
    proposed_followup: str


@dataclass(frozen=True)
class CoverageReview:
    meters: int
    accounts: int
    usage_periods: int
    bills: int
    verified_consumption_m3: Decimal
    billed_consumption_m3: Decimal
    billable_difference_m3: Decimal | None
    exceptions: tuple[CoverageException, ...]
    requires_manual_review: bool


def billing_coverage(accounts: Iterable[AccountSnapshot],
                     usage: Iterable[MeterUsagePeriod], bills: Iterable[BilledConsumption],
                     *, as_of: date, tolerance_m3: Decimal = Decimal('0.001')) -> CoverageReview:
    as_of = as_date(as_of)
    tolerance = decimal_number(tolerance_m3, field='tolerance_m3')
    accounts = unique_by(accounts, lambda a: a.account_id)
    usage = unique_by(usage, lambda u: u.period_id)
    bills = unique_by(bills, lambda b: b.bill_id)
    by_account = {a.account_id: a for a in accounts}
    by_meter = defaultdict(list)
    for account in accounts:
        if account.effective_on <= as_of and account.is_active:
            by_meter[account.meter_id].append(account)
    exceptions = []
    for meter_id, active in by_meter.items():
        if len(active) > 1:
            exceptions.append(CoverageException('METER_LINKED_TO_MULTIPLE_ACTIVE_ACCOUNTS',
                                                ','.join(sorted(a.account_id for a in active)),
                                                meter_id, '', 'conflicting account linkage',
                                                'verify owner account mapping'))
    for period in usage:
        if period.period_end > as_of:
            continue
        matched = by_meter.get(period.meter_id, [])
        if not matched:
            exceptions.append(CoverageException('NO_ACTIVE_ACCOUNT_FOR_USAGE', '',
                                                period.meter_id, period.period_id,
                                                'usage period has no active account',
                                                'review property and meter custody'))
        if period.reading_quality != 'verified':
            exceptions.append(CoverageException('UNVERIFIED_CONSUMPTION',
                                                matched[0].account_id if len(matched) == 1 else '',
                                                period.meter_id, period.period_id,
                                                period.reading_quality, 'verify reading evidence'))
    bills_by_period = defaultdict(list)
    for bill in bills:
        if bill.account_id not in by_account:
            exceptions.append(CoverageException('BILL_TO_UNKNOWN_ACCOUNT', bill.account_id, '',
                                                bill.period_id, 'missing account',
                                                'reconcile source billing records'))
        bills_by_period[bill.period_id].append(bill)
    verified_total = Decimal('0')
    billed_total = Decimal('0')
    for period in usage:
        rows = bills_by_period.get(period.period_id, [])
        if len(rows) > 1:
            exceptions.append(CoverageException('MULTIPLE_BILLS_FOR_PERIOD', '', period.meter_id,
                                                period.period_id, str(len(rows)),
                                                'review duplicate invoice history'))
        period_billed = sum((r.billed_volume_m3 for r in rows), Decimal('0'))
        billed_total += period_billed
        if period.reading_quality == 'verified' and period.verified_volume_m3 is not None:
            verified_total += period.verified_volume_m3
            if abs(period.verified_volume_m3 - period_billed) > tolerance:
                exceptions.append(CoverageException('BILLED_VOLUME_DIFFERS_FROM_VERIFIED_USAGE',
                                                    rows[0].account_id if rows else '',
                                                    period.meter_id, period.period_id,
                                                    str(period_billed),
                                                    'review tariff period, adjustments and usage'))
        if not rows:
            exceptions.append(CoverageException('USAGE_PERIOD_WITHOUT_BILL', '',
                                                period.meter_id, period.period_id,
                                                'no invoice', 'verify account billing cycle'))
    for period_id in set(bills_by_period) - {period.period_id for period in usage}:
        exceptions.append(CoverageException('BILL_WITHOUT_USAGE_PERIOD', '', '', period_id,
                                            'no source meter period',
                                            'trace legitimate fixed charges or reading source'))
    fully_verified = all(p.reading_quality == 'verified' for p in usage)
    return CoverageReview(len(by_meter), len(accounts), len(usage), len(bills),
                          verified_total, billed_total,
                          verified_total - billed_total if fully_verified else None,
                          tuple(sorted(exceptions, key=lambda x: (x.exception_code, x.period_id))),
                          bool(exceptions))


@dataclass(frozen=True)
class ConsumptionAnomaly:
    meter_id: str
    periods: int
    historical_median_m3: Decimal | None
    latest_m3: Decimal | None
    ratio_to_median: Decimal | None
    signal: str
    warnings: tuple[str, ...]


def consumption_anomalies(periods: Iterable[MeterUsagePeriod],
                          *, min_baseline_periods: int = 4,
                          low_ratio: Decimal = Decimal('0.2'),
                          high_ratio: Decimal = Decimal('5')) -> tuple[ConsumptionAnomaly, ...]:
    periods = unique_by(periods, lambda p: p.period_id)
    if not 2 <= min_baseline_periods <= 1000:
        raise DomainError('invalid consumption baseline length')
    low = decimal_number(low_ratio, field='low_ratio')
    high = decimal_number(high_ratio, field='high_ratio')
    if low >= 1 or high <= 1:
        raise DomainError('consumption anomaly ratios must straddle one')
    by_meter = defaultdict(list)
    for period in periods:
        by_meter[period.meter_id].append(period)
    results = []
    for meter_id, history in sorted(by_meter.items()):
        verified = sorted((p for p in history if p.reading_quality == 'verified'
                           and p.verified_volume_m3 is not None),
                          key=lambda p: (p.period_end, p.period_id))
        warnings = []
        if len(verified) < min_baseline_periods + 1:
            results.append(ConsumptionAnomaly(meter_id, len(verified), None, None,
                                              None, 'insufficient_verified_history',
                                              ('INSUFFICIENT_VERIFIED_PERIODS',)))
            continue
        base = Decimal(str(median([p.verified_volume_m3 for p in verified[:-1]])))
        latest = verified[-1].verified_volume_m3
        ratio = latest / base if base else None
        if ratio is None:
            signal = 'zero_historical_baseline'
            warnings.append('ZERO_MEDIAN_BASELINE')
        elif ratio < low:
            signal = 'sharp_drop_review'
        elif ratio > high:
            signal = 'sharp_increase_review'
        else:
            signal = 'within_relative_threshold'
        results.append(ConsumptionAnomaly(meter_id, len(verified), base, latest,
                                          ratio, signal, tuple(warnings)))
    return tuple(results)
