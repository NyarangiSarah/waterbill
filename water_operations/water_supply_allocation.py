"""Advisory water-shortage allocations and customer impact accounting.

Allocation schedules do not authorize rationing, declare potable supply or
control any physical assets. Emergency decisions require local authority.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_DOWN
from typing import Iterable, Sequence

from .common import DomainError, as_date, decimal_number, identifier, unique_by


@dataclass(frozen=True)
class SupplyEnvelope:
    envelope_id: str
    zone_id: str
    available_m3: Decimal
    reserve_m3: Decimal
    effective_on: date
    expires_on: date
    evidence_ref: str
    independently_verified_by: str

    def __post_init__(self):
        for name in ('envelope_id', 'zone_id', 'evidence_ref', 'independently_verified_by'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        object.__setattr__(self, 'expires_on', as_date(self.expires_on))
        if self.expires_on < self.effective_on:
            raise DomainError('water supply envelope expiry invalid')
        for name in ('available_m3', 'reserve_m3'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.reserve_m3 > self.available_m3:
            raise DomainError('reserve cannot exceed verified water availability')


@dataclass(frozen=True)
class DemandGroup:
    group_id: str
    zone_id: str
    demand_m3: Decimal
    critical_minimum_m3: Decimal
    priority: int
    customer_count: int
    evidence_ref: str
    category: str

    def __post_init__(self):
        for name in ('group_id', 'zone_id', 'evidence_ref', 'category'):
            identifier(getattr(self, name), name)
        for name in ('demand_m3', 'critical_minimum_m3'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.critical_minimum_m3 > self.demand_m3:
            raise DomainError('critical minimum above overall group demand')
        if not 1 <= self.priority <= 5:
            raise DomainError('priority outside supported scale')
        if not isinstance(self.customer_count, int) or self.customer_count < 0:
            raise DomainError('customer count must be a nonnegative integer')


@dataclass(frozen=True)
class AllocationLine:
    group_id: str
    requested_m3: Decimal
    minimum_m3: Decimal
    allocated_m3: Decimal
    unmet_m3: Decimal
    priority: int
    human_review: bool


@dataclass(frozen=True)
class AllocationReview:
    zone_id: str
    available_after_reserve_m3: Decimal
    allocated_m3: Decimal
    unmet_m3: Decimal
    minimum_shortfall_m3: Decimal
    lines: tuple[AllocationLine, ...]
    warnings: tuple[str, ...]


def allocate_shortage(envelope: SupplyEnvelope, groups: Iterable[DemandGroup],
                      *, as_of: date) -> AllocationReview:
    as_of = as_date(as_of)
    if not envelope.effective_on <= as_of <= envelope.expires_on:
        raise DomainError('water allocation must use current reviewed supply envelope')
    groups = unique_by(groups, lambda g: g.group_id)
    if any(g.zone_id != envelope.zone_id for g in groups):
        raise DomainError('water demand group belongs to another supply zone')
    available = envelope.available_m3 - envelope.reserve_m3
    minima = sum((g.critical_minimum_m3 for g in groups), Decimal('0'))
    remaining = available
    allocation = {g.group_id: Decimal('0') for g in groups}
    # First pass allocates minimum demands by priority, with no implied
    # authority to reduce vital supply; shortfall is escalated explicitly.
    for group in sorted(groups, key=lambda g: (-g.priority, g.group_id)):
        assigned = min(group.critical_minimum_m3, remaining)
        allocation[group.group_id] += assigned
        remaining -= assigned
    # Second pass distributes discretionary volume proportionally among
    # demands of equal priority, then proceeds down the priority scale.
    for priority in sorted({g.priority for g in groups}, reverse=True):
        peers = sorted((g for g in groups if g.priority == priority), key=lambda g: g.group_id)
        need = sum((g.demand_m3 - allocation[g.group_id] for g in peers), Decimal('0'))
        if need <= 0 or remaining <= 0:
            continue
        budget = min(need, remaining)
        # Each priority cohort receives at most its initial budget.  Track
        # increments explicitly instead of subtracting minimum allocations:
        # minimum coverage and discretionary coverage are different ledgers.
        distributed = Decimal('0')
        for index, group in enumerate(peers):
            unmet = group.demand_m3 - allocation[group.group_id]
            outstanding_budget = budget - distributed
            if index == len(peers) - 1:
                share = min(unmet, outstanding_budget)
            else:
                # Downward rounding prevents a sum of recurring fractional
                # shares exceeding physically available water by Decimal
                # context rounding. The last peer receives any remainder.
                proportional = (budget * unmet / need).quantize(
                    Decimal('0.000001'), rounding=ROUND_DOWN)
                share = min(unmet, outstanding_budget, proportional)
            allocation[group.group_id] += share
            distributed += share
            remaining -= share
    result = tuple(AllocationLine(g.group_id, g.demand_m3, g.critical_minimum_m3,
                                  allocation[g.group_id], g.demand_m3 - allocation[g.group_id],
                                  g.priority, allocation[g.group_id] < g.critical_minimum_m3)
                   for g in sorted(groups, key=lambda g: (-g.priority, g.group_id)))
    total = sum((line.allocated_m3 for line in result), Decimal('0'))
    minimum_shortfall = sum((max(0, line.minimum_m3 - line.allocated_m3)
                             for line in result), Decimal('0'))
    if total > available:
        raise DomainError('allocation exceeds verified envelope')
    warnings = []
    if minimum_shortfall:
        warnings.append('CRITICAL_MINIMUM_ALLOCATION_SHORTFALL')
    if any(line.unmet_m3 for line in result):
        warnings.append('DEMAND_NOT_FULLY_COVERED')
    warnings.append('REQUIRES_AUTHORIZED_UTILITY_AND_SAFETY_REVIEW')
    return AllocationReview(envelope.zone_id, available, total,
                            sum((line.unmet_m3 for line in result), Decimal('0')),
                            minimum_shortfall, result, tuple(warnings))


def allocation_portfolio(reviews: Iterable[AllocationReview]) -> dict[str, object]:
    reviews = unique_by(reviews, lambda r: r.zone_id)
    return {'zones': len(reviews),
            'available_m3': sum((r.available_after_reserve_m3 for r in reviews), Decimal('0')),
            'allocated_m3': sum((r.allocated_m3 for r in reviews), Decimal('0')),
            'unmet_m3': sum((r.unmet_m3 for r in reviews), Decimal('0')),
            'zones_with_critical_shortfall': tuple(sorted(r.zone_id for r in reviews
                                                         if r.minimum_shortfall_m3 > 0))}
