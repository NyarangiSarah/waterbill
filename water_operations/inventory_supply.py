"""Offline, event-based utility inventory with reservations and traceable stock custody.

No method in this file modifies a real warehouse, database, or accounting journal.
The caller persists independently approved events only after reconciling them
with its authoritative physical count, goods receipt and procurement records.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from collections import defaultdict
from typing import Iterable, Sequence

from .common import DomainError, as_date, decimal_number, identifier, money, unique_by


class StockAction(str, Enum):
    RECEIVE = 'receive'
    ISSUE = 'issue'
    TRANSFER_OUT = 'transfer_out'
    TRANSFER_IN = 'transfer_in'
    ADJUST_UP = 'adjust_up'
    ADJUST_DOWN = 'adjust_down'
    QUARANTINE = 'quarantine'
    RELEASE = 'release'
    SCRAP = 'scrap'


@dataclass(frozen=True)
class CatalogItem:
    sku: str
    name: str
    unit: str
    min_quantity: Decimal
    reorder_quantity: Decimal
    max_quantity: Decimal | None = None
    shelf_life_days: int | None = None
    hazardous: bool = False
    critical: bool = False
    preferred_supplier: str = ''

    def __post_init__(self):
        identifier(self.sku, 'sku')
        if not self.name.strip() or len(self.name) > 250:
            raise DomainError('stock item needs a bounded display name')
        if self.unit not in {'each', 'm', 'kg', 'litre', 'box', 'set'}:
            raise DomainError('unsupported stock unit')
        for field in ('min_quantity', 'reorder_quantity'):
            object.__setattr__(self, field, decimal_number(getattr(self, field), field=field))
        if self.max_quantity is not None:
            object.__setattr__(self, 'max_quantity', decimal_number(self.max_quantity, field='max_quantity'))
            if self.max_quantity < self.min_quantity:
                raise DomainError('maximum stock below minimum stock')
        if self.reorder_quantity <= 0:
            raise DomainError('reorder increment must be positive')
        if self.shelf_life_days is not None and not 1 <= self.shelf_life_days <= 36500:
            raise DomainError('shelf life outside supported interval')
        if self.preferred_supplier:
            identifier(self.preferred_supplier, 'preferred_supplier')


@dataclass(frozen=True)
class StockLot:
    lot_id: str
    sku: str
    warehouse: str
    received_on: date
    expires_on: date | None
    unit_cost: Decimal
    supplier_ref: str
    certificate_ref: str = ''

    def __post_init__(self):
        for field in ('lot_id', 'sku', 'warehouse', 'supplier_ref'):
            identifier(getattr(self, field), field)
        object.__setattr__(self, 'received_on', as_date(self.received_on))
        if self.expires_on is not None:
            object.__setattr__(self, 'expires_on', as_date(self.expires_on))
            if self.expires_on <= self.received_on:
                raise DomainError('expiry must postdate goods receipt')
        object.__setattr__(self, 'unit_cost', money(self.unit_cost, field='unit_cost'))
        if self.certificate_ref:
            identifier(self.certificate_ref, 'certificate_ref')


@dataclass(frozen=True)
class StockEvent:
    event_id: str
    lot_id: str
    action: StockAction
    quantity: Decimal
    occurred_on: date
    actor: str
    evidence_ref: str
    work_order: str = ''
    transfer_ref: str = ''
    approved_by: str = ''

    def __post_init__(self):
        for field in ('event_id', 'lot_id', 'actor', 'evidence_ref'):
            identifier(getattr(self, field), field)
        object.__setattr__(self, 'action', StockAction(self.action))
        object.__setattr__(self, 'occurred_on', as_date(self.occurred_on))
        object.__setattr__(self, 'quantity', decimal_number(self.quantity, field='quantity'))
        if self.quantity <= 0:
            raise DomainError('zero or negative stock movement')
        if self.action in {StockAction.ADJUST_UP, StockAction.ADJUST_DOWN,
                           StockAction.SCRAP, StockAction.RELEASE}:
            if not self.approved_by or self.approved_by == self.actor:
                raise DomainError('sensitive inventory movements require independent approval')
        if self.action in {StockAction.TRANSFER_IN, StockAction.TRANSFER_OUT}:
            identifier(self.transfer_ref, 'transfer_ref')
        if self.action == StockAction.ISSUE:
            identifier(self.work_order, 'work_order')


@dataclass(frozen=True)
class Reservation:
    reservation_id: str
    lot_id: str
    work_order: str
    quantity: Decimal
    requested_on: date
    expires_on: date
    status: str = 'active'

    def __post_init__(self):
        for field in ('reservation_id', 'lot_id', 'work_order'):
            identifier(getattr(self, field), field)
        object.__setattr__(self, 'quantity', decimal_number(self.quantity, field='quantity'))
        object.__setattr__(self, 'requested_on', as_date(self.requested_on))
        object.__setattr__(self, 'expires_on', as_date(self.expires_on))
        if self.quantity <= 0 or self.expires_on < self.requested_on:
            raise DomainError('invalid reservation quantity or window')
        if self.status not in {'active', 'cancelled', 'fulfilled'}:
            raise DomainError('unsupported reservation status')


@dataclass(frozen=True)
class LotPosition:
    lot: StockLot
    on_hand: Decimal
    quarantined: Decimal
    committed: Decimal
    available: Decimal
    inventory_value: Decimal
    expired: bool


@dataclass(frozen=True)
class StockFinding:
    code: str
    lot_id: str
    reason: str
    severity: str = 'warning'


@dataclass(frozen=True)
class StockSnapshot:
    positions: tuple[LotPosition, ...]
    findings: tuple[StockFinding, ...]
    as_of: date

    def for_sku(self, sku: str) -> tuple[LotPosition, ...]:
        return tuple(p for p in self.positions if p.lot.sku == sku)

    def available(self, sku: str, warehouse: str | None = None) -> Decimal:
        return sum((p.available for p in self.positions if p.lot.sku == sku
                    and (warehouse is None or p.lot.warehouse == warehouse)), Decimal('0'))


def stock_snapshot(lots: Iterable[StockLot], events: Iterable[StockEvent],
                   reservations: Iterable[Reservation], as_of: date) -> StockSnapshot:
    """Replay physical movement evidence, then subtract active reservations.

    Events are ordered by (date, event id) so replay is deterministic. A
    negative physical balance is rejected instead of silently clamped to zero.
    Quarantine never removes stock physically; it simply forbids picking it.
    """
    as_of = as_date(as_of)
    lots = unique_by(lots, lambda x: x.lot_id)
    events = unique_by(events, lambda x: x.event_id)
    reservations = unique_by(reservations, lambda x: x.reservation_id)
    known = {lot.lot_id: lot for lot in lots}
    on_hand = defaultdict(lambda: Decimal('0'))
    held = defaultdict(lambda: Decimal('0'))
    findings = []
    seen_transfer_out = defaultdict(lambda: Decimal('0'))
    seen_transfer_in = defaultdict(lambda: Decimal('0'))
    for event in sorted(events, key=lambda x: (x.occurred_on, x.event_id)):
        if event.lot_id not in known:
            raise DomainError('movement references unknown lot')
        lot = known[event.lot_id]
        if event.occurred_on > as_of:
            continue
        if event.occurred_on < lot.received_on:
            raise DomainError('event predates lot receipt')
        if event.action in {StockAction.RECEIVE, StockAction.ADJUST_UP, StockAction.TRANSFER_IN}:
            on_hand[event.lot_id] += event.quantity
            if event.action == StockAction.TRANSFER_IN:
                seen_transfer_in[event.transfer_ref] += event.quantity
        elif event.action in {StockAction.ISSUE, StockAction.ADJUST_DOWN, StockAction.SCRAP, StockAction.TRANSFER_OUT}:
            if event.quantity > on_hand[event.lot_id] - held[event.lot_id]:
                raise DomainError('stock movement exceeds unquarantined on-hand inventory')
            on_hand[event.lot_id] -= event.quantity
            if event.action == StockAction.TRANSFER_OUT:
                seen_transfer_out[event.transfer_ref] += event.quantity
        elif event.action == StockAction.QUARANTINE:
            if held[event.lot_id] + event.quantity > on_hand[event.lot_id]:
                raise DomainError('cannot quarantine more than physically held')
            held[event.lot_id] += event.quantity
        elif event.action == StockAction.RELEASE:
            if held[event.lot_id] < event.quantity:
                raise DomainError('release exceeds quarantined quantity')
            held[event.lot_id] -= event.quantity
    for ref in sorted(set(seen_transfer_in) | set(seen_transfer_out)):
        if seen_transfer_in[ref] != seen_transfer_out[ref]:
            findings.append(StockFinding('UNBALANCED_TRANSFER', ref, 'pair quantities disagree'))
    reservations_by_lot = defaultdict(lambda: Decimal('0'))
    for reservation in reservations:
        if reservation.lot_id not in known:
            raise DomainError('reservation references unknown lot')
        if (reservation.status == 'active' and reservation.requested_on <= as_of
                and reservation.expires_on >= as_of):
            reservations_by_lot[reservation.lot_id] += reservation.quantity
    positions = []
    for lot in sorted(lots, key=lambda l: (l.warehouse, l.sku, l.received_on, l.lot_id)):
        expired = lot.expires_on is not None and lot.expires_on <= as_of
        committed = reservations_by_lot[lot.lot_id]
        available = on_hand[lot.lot_id] - held[lot.lot_id] - committed
        if available < 0:
            findings.append(StockFinding('OVERCOMMITTED', lot.lot_id, 'reservations exceed unquarantined stock', 'error'))
            available = Decimal('0')
        if expired:
            available = Decimal('0')
            if on_hand[lot.lot_id]:
                findings.append(StockFinding('EXPIRED_WITH_STOCK', lot.lot_id, 'lot must not be picked'))
        positions.append(LotPosition(lot, on_hand[lot.lot_id], held[lot.lot_id],
                                     committed, available, money(on_hand[lot.lot_id] * lot.unit_cost),
                                     expired))
    return StockSnapshot(tuple(positions), tuple(findings), as_of)


@dataclass(frozen=True)
class PickLine:
    lot_id: str
    sku: str
    warehouse: str
    quantity: Decimal
    extended_cost: Decimal
    expires_on: date | None


@dataclass(frozen=True)
class PickProposal:
    requested: Decimal
    allocated: Decimal
    shortage: Decimal
    lines: tuple[PickLine, ...]
    requires_approval: bool


def propose_pick(snapshot: StockSnapshot, sku: str, quantity: Decimal,
                 warehouse: str | None = None, *, require_certificate: bool = False) -> PickProposal:
    """Advisory FEFO allocation; does not reserve or issue inventory."""
    identifier(sku, 'sku')
    if warehouse is not None:
        identifier(warehouse, 'warehouse')
    qty = decimal_number(quantity, field='quantity')
    if qty <= 0:
        raise DomainError('pick quantity must be positive')
    candidates = [p for p in snapshot.positions if p.lot.sku == sku
                  and (warehouse is None or p.lot.warehouse == warehouse)
                  and p.available > 0 and not p.expired
                  and (not require_certificate or p.lot.certificate_ref)]
    candidates.sort(key=lambda p: (p.lot.expires_on or date.max, p.lot.received_on, p.lot.lot_id))
    remaining = qty
    lines = []
    for position in candidates:
        if remaining <= 0:
            break
        used = min(remaining, position.available)
        lines.append(PickLine(position.lot.lot_id, sku, position.lot.warehouse,
                              used, money(used * position.lot.unit_cost), position.lot.expires_on))
        remaining -= used
    return PickProposal(qty, qty - remaining, remaining, tuple(lines), remaining > 0)


@dataclass(frozen=True)
class ReorderProposal:
    sku: str
    warehouse: str
    available: Decimal
    target_quantity: Decimal
    suggested_order: Decimal
    preferred_supplier: str
    reason: str


def reorder_report(items: Iterable[CatalogItem], snapshot: StockSnapshot,
                   warehouses: Sequence[str]) -> tuple[ReorderProposal, ...]:
    """Compute replenishment requests; not a purchasing authorization."""
    items = unique_by(items, lambda item: item.sku)
    if len(warehouses) != len(set(warehouses)):
        raise DomainError('duplicate warehouse')
    results = []
    for wh in sorted(warehouses):
        identifier(wh, 'warehouse')
        for item in sorted(items, key=lambda i: i.sku):
            available = snapshot.available(item.sku, wh)
            if available > item.min_quantity:
                continue
            desired = item.min_quantity + item.reorder_quantity
            if item.max_quantity is not None:
                desired = min(desired, item.max_quantity)
            suggested = max(Decimal('0'), desired - available)
            results.append(ReorderProposal(item.sku, wh, available, desired,
                                           suggested, item.preferred_supplier,
                                           'below_minimum' if available < item.min_quantity else 'at_minimum'))
    return tuple(results)


@dataclass(frozen=True)
class CycleCount:
    count_id: str
    lot_id: str
    counted_on: date
    counted_quantity: Decimal
    counted_by: str
    witness_id: str
    evidence_ref: str

    def __post_init__(self):
        for field in ('count_id', 'lot_id', 'counted_by', 'witness_id', 'evidence_ref'):
            identifier(getattr(self, field), field)
        if self.counted_by == self.witness_id:
            raise DomainError('independent stock count witness required')
        object.__setattr__(self, 'counted_on', as_date(self.counted_on))
        object.__setattr__(self, 'counted_quantity', decimal_number(self.counted_quantity, field='counted_quantity'))


@dataclass(frozen=True)
class CountVariance:
    count_id: str
    lot_id: str
    system_quantity: Decimal
    physical_quantity: Decimal
    difference: Decimal
    value_impact: Decimal
    requires_review: bool


def review_cycle_counts(counts: Iterable[CycleCount], snapshot: StockSnapshot,
                        *, tolerance: Decimal = Decimal('0')) -> tuple[CountVariance, ...]:
    tolerance = decimal_number(tolerance, field='tolerance')
    counts = unique_by(counts, lambda c: c.count_id)
    positions = {p.lot.lot_id: p for p in snapshot.positions}
    seen_lots = set()
    result = []
    for count in counts:
        if count.lot_id in seen_lots:
            raise DomainError('conflicting count for same lot')
        seen_lots.add(count.lot_id)
        if count.counted_on != snapshot.as_of:
            raise DomainError('count date must equal inventory snapshot date')
        if count.lot_id not in positions:
            raise DomainError('count for missing lot')
        position = positions[count.lot_id]
        difference = count.counted_quantity - position.on_hand
        result.append(CountVariance(count.count_id, count.lot_id,
                                    position.on_hand, count.counted_quantity, difference,
                                    money(difference * position.lot.unit_cost), abs(difference) > tolerance))
    return tuple(result)


def stock_summary(snapshot: StockSnapshot) -> dict[str, object]:
    by_warehouse = defaultdict(lambda: {'on_hand': Decimal('0'), 'available': Decimal('0'),
                                       'quarantined': Decimal('0'), 'inventory_value': Decimal('0'),
                                       'expired_lots': 0})
    for position in snapshot.positions:
        summary = by_warehouse[position.lot.warehouse]
        summary['on_hand'] += position.on_hand
        summary['available'] += position.available
        summary['quarantined'] += position.quarantined
        summary['inventory_value'] += position.inventory_value
        summary['expired_lots'] += int(position.expired)
    return {'as_of': snapshot.as_of.isoformat(), 'lots': len(snapshot.positions),
            'warehouse_totals': dict(sorted(by_warehouse.items())),
            'findings': tuple(f.code for f in snapshot.findings)}
