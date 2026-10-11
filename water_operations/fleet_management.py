"""Utility field fleet serviceability, mileage, inspection and fuel anomaly review.

Dispatch recommendations are advisory, not commands to drivers or vehicle
telematics. Required roadworthiness rules must be provided by fleet staff.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, as_utc, decimal_number, identifier, money, unique_by


@dataclass(frozen=True)
class FleetVehicle:
    vehicle_id: str
    plate_ref: str
    home_branch: str
    vehicle_type: str
    acquired_on: date
    rated_payload_kg: Decimal
    service_every_km: int
    license_expires_on: date
    retired_on: date | None = None

    def __post_init__(self):
        for name in ('vehicle_id', 'plate_ref', 'home_branch', 'vehicle_type'):
            identifier(getattr(self, name), name)
        for field in ('acquired_on', 'license_expires_on', 'retired_on'):
            value = getattr(self, field)
            if value is not None:
                object.__setattr__(self, field, as_date(value))
        object.__setattr__(self, 'rated_payload_kg', decimal_number(self.rated_payload_kg,
                                                    field='rated_payload_kg'))
        if self.rated_payload_kg <= 0 or not 100 <= self.service_every_km <= 100000:
            raise DomainError('invalid vehicle service intervals or payload')
        if self.retired_on is not None and self.retired_on < self.acquired_on:
            raise DomainError('vehicle retirement predates acquisition')


@dataclass(frozen=True)
class OdometerEntry:
    entry_id: str
    vehicle_id: str
    observed_at: datetime
    kilometres: Decimal
    observer_id: str
    evidence_ref: str
    method: str

    def __post_init__(self):
        for name in ('entry_id', 'vehicle_id', 'observer_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'observed_at', as_utc(self.observed_at))
        object.__setattr__(self, 'kilometres', decimal_number(self.kilometres, field='kilometres'))
        if self.method not in {'manual', 'telematics', 'garage'}:
            raise DomainError('unsupported odometer reading method')


@dataclass(frozen=True)
class FleetService:
    service_id: str
    vehicle_id: str
    completed_on: date
    odometer_km: Decimal
    service_type: str
    cost: Decimal
    workshop_ref: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('service_id', 'vehicle_id', 'service_type', 'workshop_ref', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'completed_on', as_date(self.completed_on))
        object.__setattr__(self, 'odometer_km', decimal_number(self.odometer_km, field='odometer_km'))
        object.__setattr__(self, 'cost', money(self.cost))


@dataclass(frozen=True)
class FuelReceipt:
    receipt_id: str
    vehicle_id: str
    filled_on: date
    odometer_km: Decimal
    litres: Decimal
    amount: Decimal
    station_ref: str
    driver_id: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('receipt_id', 'vehicle_id', 'station_ref', 'driver_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'filled_on', as_date(self.filled_on))
        for name in ('odometer_km', 'litres'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        object.__setattr__(self, 'amount', money(self.amount))
        if self.litres <= 0:
            raise DomainError('positive fuel volume required')


@dataclass(frozen=True)
class VehicleStatus:
    vehicle_id: str
    latest_km: Decimal | None
    last_service_km: Decimal | None
    due_service_km: Decimal | None
    licence_valid: bool
    dispatchable: bool
    warnings: tuple[str, ...]


def vehicle_status(vehicle: FleetVehicle, readings: Iterable[OdometerEntry],
                   services: Iterable[FleetService], *, as_of: date) -> VehicleStatus:
    as_of = as_date(as_of)
    readings = unique_by(readings, lambda r: r.entry_id)
    services = unique_by(services, lambda r: r.service_id)
    if any(x.vehicle_id != vehicle.vehicle_id for x in (*readings, *services)):
        raise DomainError('mixed fleet vehicle records')
    ordered = sorted(readings, key=lambda r: (r.observed_at, r.entry_id))
    warnings = []
    for earlier, later in zip(ordered, ordered[1:]):
        if later.kilometres < earlier.kilometres:
            warnings.append('ODOMETER_REGRESSION')
    latest = max((r.kilometres for r in ordered if r.observed_at.date() <= as_of), default=None)
    eligible_services = [r for r in services if r.completed_on <= as_of]
    last_service = max(eligible_services, key=lambda r: (r.completed_on, r.service_id)) if eligible_services else None
    due = last_service.odometer_km + vehicle.service_every_km if last_service else None
    if latest is None:
        warnings.append('NO_CURRENT_ODOMETER_EVIDENCE')
    if last_service is None:
        warnings.append('NO_SERVICE_RECORD')
    if due is not None and latest is not None and latest >= due:
        warnings.append('SERVICE_OVERDUE_BY_MILEAGE')
    if vehicle.license_expires_on < as_of:
        warnings.append('VEHICLE_LICENSE_EXPIRED')
    if vehicle.retired_on and vehicle.retired_on <= as_of:
        warnings.append('VEHICLE_RETIRED')
    if vehicle.acquired_on > as_of:
        warnings.append('VEHICLE_NOT_YET_ACQUIRED')
    return VehicleStatus(vehicle.vehicle_id, latest,
                         last_service.odometer_km if last_service else None, due,
                         vehicle.license_expires_on >= as_of,
                         not warnings, tuple(sorted(set(warnings))))


@dataclass(frozen=True)
class FuelEfficiency:
    vehicle_id: str
    receipt_count: int
    distance_km: Decimal | None
    litres: Decimal
    currency_total: Decimal
    litres_per_100km: Decimal | None
    warnings: tuple[str, ...]


def fuel_efficiency(vehicle: FleetVehicle, receipts: Iterable[FuelReceipt],
                    *, maximum_litres_per_100km: Decimal) -> FuelEfficiency:
    receipts = unique_by(receipts, lambda r: r.receipt_id)
    if any(r.vehicle_id != vehicle.vehicle_id for r in receipts):
        raise DomainError('fuel receipt for another vehicle')
    limit = decimal_number(maximum_litres_per_100km, field='maximum_litres_per_100km')
    if limit <= 0:
        raise DomainError('fuel rate threshold must be positive')
    ordered = sorted(receipts, key=lambda r: (r.filled_on, r.odometer_km, r.receipt_id))
    warnings = []
    for earlier, later in zip(ordered, ordered[1:]):
        if later.odometer_km <= earlier.odometer_km:
            warnings.append('REPEATED_OR_REGRESSED_FUEL_ODOMETER')
    distance = ordered[-1].odometer_km - ordered[0].odometer_km if len(ordered) >= 2 else None
    total_litres = sum((r.litres for r in ordered), Decimal('0'))
    spent = sum((r.amount for r in ordered), Decimal('0'))
    # Exclude first fill because tank state before that receipt is unknown.
    consumed = sum((r.litres for r in ordered[1:]), Decimal('0'))
    efficiency = consumed * 100 / distance if distance and distance > 0 else None
    if efficiency is None:
        warnings.append('INSUFFICIENT_DISTANCE_OR_REFILL_EVIDENCE')
    elif efficiency > limit:
        warnings.append('FUEL_CONSUMPTION_ABOVE_CONFIGURED_THRESHOLD')
    return FuelEfficiency(vehicle.vehicle_id, len(ordered), distance, total_litres,
                          money(spent), efficiency, tuple(sorted(set(warnings))))


@dataclass(frozen=True)
class FleetAssignment:
    assignment_id: str
    vehicle_id: str
    crew_id: str
    work_order: str
    starts_at: datetime
    ends_at: datetime
    estimated_payload_kg: Decimal
    authorization_ref: str

    def __post_init__(self):
        for name in ('assignment_id', 'vehicle_id', 'crew_id', 'work_order', 'authorization_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'starts_at', as_utc(self.starts_at))
        object.__setattr__(self, 'ends_at', as_utc(self.ends_at))
        if self.ends_at <= self.starts_at:
            raise DomainError('vehicle assignment end must follow start')
        object.__setattr__(self, 'estimated_payload_kg', decimal_number(self.estimated_payload_kg,
                                                field='estimated_payload_kg'))


def validate_assignments(vehicles: Iterable[FleetVehicle],
                         assignments: Iterable[FleetAssignment],
                         statuses: Iterable[VehicleStatus]) -> tuple[tuple[str, str], ...]:
    vehicles = unique_by(vehicles, lambda v: v.vehicle_id)
    assignments = unique_by(assignments, lambda a: a.assignment_id)
    statuses = unique_by(statuses, lambda s: s.vehicle_id)
    by_vehicle = {v.vehicle_id: v for v in vehicles}
    status_lookup = {s.vehicle_id: s for s in statuses}
    findings = []
    grouped = defaultdict(list)
    for assignment in assignments:
        vehicle = by_vehicle.get(assignment.vehicle_id)
        if vehicle is None:
            findings.append((assignment.assignment_id, 'UNKNOWN_VEHICLE'))
            continue
        if assignment.estimated_payload_kg > vehicle.rated_payload_kg:
            findings.append((assignment.assignment_id, 'PAYLOAD_EXCEEDS_CAPACITY'))
        if not status_lookup.get(vehicle.vehicle_id) or not status_lookup[vehicle.vehicle_id].dispatchable:
            findings.append((assignment.assignment_id, 'VEHICLE_NOT_VERIFIED_DISPATCHABLE'))
        grouped[assignment.vehicle_id].append(assignment)
    for group in grouped.values():
        group.sort(key=lambda a: (a.starts_at, a.assignment_id))
        for current, following in zip(group, group[1:]):
            if current.ends_at > following.starts_at:
                findings.append((following.assignment_id, 'OVERLAPPING_ASSIGNMENT'))
    return tuple(sorted(set(findings)))


def fleet_cost_summary(services: Iterable[FleetService],
                       fuel_receipts: Iterable[FuelReceipt]) -> dict[str, object]:
    services = unique_by(services, lambda s: s.service_id)
    fuel_receipts = unique_by(fuel_receipts, lambda r: r.receipt_id)
    by_vehicle = defaultdict(lambda: {'service_cost': Decimal('0'),
                                      'fuel_cost': Decimal('0'), 'fuel_litres': Decimal('0')})
    for service in services:
        by_vehicle[service.vehicle_id]['service_cost'] += service.cost
    for receipt in fuel_receipts:
        by_vehicle[receipt.vehicle_id]['fuel_cost'] += receipt.amount
        by_vehicle[receipt.vehicle_id]['fuel_litres'] += receipt.litres
    return dict(sorted(by_vehicle.items()))
