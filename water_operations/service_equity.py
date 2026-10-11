"""Utility service gap analysis with strict privacy suppression and uncertainty.

Group comparisons are descriptive, not demographic inference or claims of
discrimination. Inputs must be validated for informed use and lawful sourcing.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable, Sequence

from .common import DomainError, as_date, decimal_number, identifier, unique_by


@dataclass(frozen=True)
class ServicePopulation:
    population_id: str
    zone_id: str
    reporting_period: str
    households_total: int
    connected_households: int
    with_verified_service: int
    households_in_sample: int
    source_ref: str

    def __post_init__(self):
        for name in ('population_id', 'zone_id', 'reporting_period', 'source_ref'):
            identifier(getattr(self, name), name)
        for field in ('households_total', 'connected_households', 'with_verified_service',
                      'households_in_sample'):
            value = getattr(self, field)
            if not isinstance(value, int) or isinstance(value, bool) or value < 0:
                raise DomainError('population counts must be nonnegative integers')
        if self.connected_households > self.households_total:
            raise DomainError('connected households exceed zone total')
        if self.with_verified_service > self.connected_households:
            raise DomainError('verified service exceeds connected households')
        if self.households_in_sample > self.households_total:
            raise DomainError('sample size exceeds population')


@dataclass(frozen=True)
class ServiceExperience:
    sample_id: str
    population_id: str
    interruptions_30d: int
    median_daily_hours: Decimal | None
    complaint_count_30d: int
    source_evidence: str
    verified: bool

    def __post_init__(self):
        identifier(self.sample_id, 'sample_id')
        identifier(self.population_id, 'population_id')
        identifier(self.source_evidence, 'source_evidence')
        for field in ('interruptions_30d', 'complaint_count_30d'):
            value = getattr(self, field)
            if not isinstance(value, int) or value < 0:
                raise DomainError('service experience counts cannot be negative')
        if self.median_daily_hours is not None:
            value = decimal_number(self.median_daily_hours, field='median_daily_hours')
            if value > 24:
                raise DomainError('daily service hours above 24')
            object.__setattr__(self, 'median_daily_hours', value)


@dataclass(frozen=True)
class EquityPolicy:
    policy_id: str
    minimum_group_households: int
    minimum_verified_sample: int
    target_connection_fraction: Decimal
    target_service_fraction: Decimal
    target_daily_service_hours: Decimal
    effective_on: date

    def __post_init__(self):
        identifier(self.policy_id, 'policy_id')
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        if not 5 <= self.minimum_group_households <= 100000:
            raise DomainError('group suppression bound outside supported range')
        if not 5 <= self.minimum_verified_sample <= 100000:
            raise DomainError('sample suppression bound outside supported range')
        for name in ('target_connection_fraction', 'target_service_fraction',
                     'target_daily_service_hours'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.target_connection_fraction > 1 or self.target_service_fraction > 1:
            raise DomainError('coverage fractions must be zero to one')
        if self.target_daily_service_hours > 24:
            raise DomainError('service hours target above 24')


@dataclass(frozen=True)
class EquityIndicator:
    zone_id: str
    population_id: str
    households: int
    connection_fraction: Decimal | None
    service_fraction: Decimal | None
    median_service_hours: Decimal | None
    affected_households: int | None
    improvement_priority: str
    suppressed: bool
    findings: tuple[str, ...]


def equity_review(populations: Iterable[ServicePopulation],
                  experiences: Iterable[ServiceExperience],
                  policy: EquityPolicy, as_of: date) -> tuple[EquityIndicator, ...]:
    as_of = as_date(as_of)
    if policy.effective_on > as_of:
        raise DomainError('service equity policy not yet effective')
    populations = unique_by(populations, lambda r: r.population_id)
    experiences = unique_by(experiences, lambda r: r.sample_id)
    samples = defaultdict(list)
    known = {p.population_id: p for p in populations}
    for experience in experiences:
        if experience.population_id not in known:
            raise DomainError('service experience for unknown cohort')
        if experience.verified:
            samples[experience.population_id].append(experience)
    results = []
    for group in populations:
        observed = samples[group.population_id]
        small = (group.households_total < policy.minimum_group_households
                 or len(observed) < policy.minimum_verified_sample)
        if small:
            results.append(EquityIndicator(group.zone_id, group.population_id,
                                           group.households_total, None, None, None,
                                           None, 'insufficient_evidence', True,
                                           ('SMALL_GROUP_OR_INCOMPLETE_SAMPLE',)))
            continue
        connected_fraction = Decimal(group.connected_households) / group.households_total
        service_fraction = (Decimal(group.with_verified_service) / group.connected_households
                            if group.connected_households else None)
        daily = [x.median_daily_hours for x in observed if x.median_daily_hours is not None]
        median_hours = sorted(daily)[len(daily) // 2] if daily else None
        warnings = []
        if service_fraction is None:
            warnings.append('NO_CONNECTED_HOUSEHOLDS')
        if median_hours is None:
            warnings.append('NO_REVIEWABLE_SERVICE_DURATION')
        if connected_fraction < policy.target_connection_fraction:
            warnings.append('CONNECTION_GAP_RELATIVE_TO_POLICY')
        if service_fraction is not None and service_fraction < policy.target_service_fraction:
            warnings.append('VERIFIED_SERVICE_COVERAGE_GAP')
        if median_hours is not None and median_hours < policy.target_daily_service_hours:
            warnings.append('SERVICE_HOURS_GAP')
        priority = 'review' if warnings else 'within_targets'
        results.append(EquityIndicator(group.zone_id, group.population_id,
                                       group.households_total, connected_fraction,
                                       service_fraction, median_hours,
                                       group.households_total - group.with_verified_service,
                                       priority, False, tuple(warnings)))
    return tuple(results)


def compare_service_areas(indicators: Sequence[EquityIndicator], *, min_areas: int = 3) -> dict[str, object]:
    indicators = unique_by(indicators, lambda i: i.population_id)
    if not 2 <= min_areas <= 10000:
        raise DomainError('invalid minimum area count')
    usable = [i for i in indicators if not i.suppressed and i.connection_fraction is not None]
    if len(usable) < min_areas:
        return {'comparable': False, 'reason': 'INSUFFICIENT_UNSUPPRESSED_AREAS',
                'reviewed_areas': len(usable)}
    fractions = sorted(i.connection_fraction for i in usable)
    return {'comparable': True, 'reviewed_areas': len(usable),
            'min_connection_fraction': fractions[0],
            'max_connection_fraction': fractions[-1],
            'connection_fraction_spread': fractions[-1] - fractions[0],
            'priority_areas': tuple(sorted(i.zone_id for i in usable
                                           if i.improvement_priority == 'review'))}


def service_equity_portfolio(indicators: Iterable[EquityIndicator]) -> dict[str, object]:
    indicators = unique_by(indicators, lambda i: i.population_id)
    groups = defaultdict(list)
    for indicator in indicators:
        groups[indicator.zone_id].append(indicator)
    return {'reporting_zones': len(groups), 'suppressed_cohorts': sum(i.suppressed for i in indicators),
            'cohorts_for_review': sum(i.improvement_priority == 'review' for i in indicators),
            'zones_with_incomplete_evidence': tuple(sorted(z for z, group in groups.items()
                                                           if any(i.suppressed for i in group)))}
