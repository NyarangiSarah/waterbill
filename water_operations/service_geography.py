"""Conservative zone geometry checks, customer location matching and field routes.

Coordinates and travel distance are advisory. No GIS map-matching, terrain,
road closures, right-of-way checks or physical access approvals are implied.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from math import asin, cos, radians, sin, sqrt
from typing import Iterable, Sequence

from .common import DomainError, decimal_number, identifier, unique_by


@dataclass(frozen=True)
class Coordinate:
    latitude: Decimal
    longitude: Decimal

    def __post_init__(self):
        latitude = decimal_number(self.latitude, field='latitude', negative=True)
        longitude = decimal_number(self.longitude, field='longitude', negative=True)
        if not Decimal('-90') <= latitude <= Decimal('90'):
            raise DomainError('latitude outside [-90,90]')
        if not Decimal('-180') <= longitude <= Decimal('180'):
            raise DomainError('longitude outside [-180,180]')
        object.__setattr__(self, 'latitude', latitude)
        object.__setattr__(self, 'longitude', longitude)


@dataclass(frozen=True)
class ServicePolygon:
    polygon_id: str
    zone_id: str
    vertices: tuple[Coordinate, ...]
    geometry_evidence_ref: str
    version: int

    def __post_init__(self):
        for name in ('polygon_id', 'zone_id', 'geometry_evidence_ref'):
            identifier(getattr(self, name), name)
        if not 1 <= self.version <= 1000000:
            raise DomainError('geometry version must be positive')
        if len(self.vertices) < 4 or len(self.vertices) > 10000:
            raise DomainError('polygon must have 3 to 9999 vertices plus closing vertex')
        if self.vertices[0] != self.vertices[-1]:
            raise DomainError('polygon boundary must be explicitly closed')
        if len({(v.latitude, v.longitude) for v in self.vertices[:-1]}) < 3:
            raise DomainError('polygon has fewer than three unique vertices')
        if max(v.longitude for v in self.vertices) - min(v.longitude for v in self.vertices) > 180:
            raise DomainError('antimeridian-crossing geometry needs specialist GIS support')
        if polygon_area(self.vertices) == 0:
            raise DomainError('zero-area polygon')
        if self_intersects(self.vertices):
            raise DomainError('self-intersecting zone polygon')


def _cross(a: Coordinate, b: Coordinate, c: Coordinate) -> Decimal:
    return ((b.longitude - a.longitude) * (c.latitude - a.latitude) -
            (b.latitude - a.latitude) * (c.longitude - a.longitude))


def _on_segment(a: Coordinate, b: Coordinate, c: Coordinate) -> bool:
    return (min(a.longitude, b.longitude) <= c.longitude <= max(a.longitude, b.longitude) and
            min(a.latitude, b.latitude) <= c.latitude <= max(a.latitude, b.latitude))


def segments_intersect(a: Coordinate, b: Coordinate, c: Coordinate, d: Coordinate) -> bool:
    ab_c, ab_d, cd_a, cd_b = _cross(a, b, c), _cross(a, b, d), _cross(c, d, a), _cross(c, d, b)
    if ((ab_c > 0 and ab_d < 0) or (ab_c < 0 and ab_d > 0)) and \
       ((cd_a > 0 and cd_b < 0) or (cd_a < 0 and cd_b > 0)):
        return True
    if ab_c == 0 and _on_segment(a, b, c):
        return True
    if ab_d == 0 and _on_segment(a, b, d):
        return True
    if cd_a == 0 and _on_segment(c, d, a):
        return True
    if cd_b == 0 and _on_segment(c, d, b):
        return True
    return False


def self_intersects(vertices: Sequence[Coordinate]) -> bool:
    segments = list(zip(vertices, vertices[1:]))
    for i, (a, b) in enumerate(segments):
        for j, (c, d) in enumerate(segments):
            if i >= j or abs(i - j) <= 1 or {i, j} == {0, len(segments) - 1}:
                continue
            if segments_intersect(a, b, c, d):
                return True
    return False


def polygon_area(vertices: Sequence[Coordinate]) -> Decimal:
    return abs(sum((a.longitude * b.latitude - b.longitude * a.latitude
                    for a, b in zip(vertices, vertices[1:])), Decimal('0'))) / 2


def point_in_polygon(point: Coordinate, polygon: ServicePolygon,
                     *, on_boundary: bool = True) -> bool:
    crosses = 0
    for a, b in zip(polygon.vertices, polygon.vertices[1:]):
        if _cross(a, b, point) == 0 and _on_segment(a, b, point):
            return on_boundary
        if (a.latitude > point.latitude) != (b.latitude > point.latitude):
            longitude = (a.longitude + (point.latitude - a.latitude) *
                         (b.longitude - a.longitude) / (b.latitude - a.latitude))
            if longitude > point.longitude:
                crosses += 1
    return bool(crosses % 2)


@dataclass(frozen=True)
class LocatedAsset:
    asset_id: str
    location: Coordinate
    asset_kind: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('asset_id', 'asset_kind', 'evidence_ref'):
            identifier(getattr(self, name), name)


@dataclass(frozen=True)
class ZoneMatch:
    asset_id: str
    containing_zones: tuple[str, ...]
    unambiguous_zone: str | None
    warnings: tuple[str, ...]


def locate_assets(assets: Iterable[LocatedAsset], polygons: Iterable[ServicePolygon]) -> tuple[ZoneMatch, ...]:
    assets = unique_by(assets, lambda a: a.asset_id)
    polygons = unique_by(polygons, lambda p: p.polygon_id)
    results = []
    for asset in assets:
        matching = tuple(sorted({p.zone_id for p in polygons if point_in_polygon(asset.location, p)}))
        warnings = []
        if not matching:
            warnings.append('OUTSIDE_KNOWN_ZONE_BOUNDARIES')
        if len(matching) > 1:
            warnings.append('OVERLAPPING_ZONE_COVERAGE')
        results.append(ZoneMatch(asset.asset_id, matching,
                                 matching[0] if len(matching) == 1 else None,
                                 tuple(warnings)))
    return tuple(results)


def haversine_km(a: Coordinate, b: Coordinate) -> Decimal:
    """Great-circle straight-line distance, explicitly not drivable road length."""
    lat1, lon1 = radians(float(a.latitude)), radians(float(a.longitude))
    lat2, lon2 = radians(float(b.latitude)), radians(float(b.longitude))
    delta_lat, delta_lon = lat2 - lat1, lon2 - lon1
    h = sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    h = max(0, min(1, h))
    return Decimal(str(6371.0088 * 2 * asin(sqrt(h))))


@dataclass(frozen=True)
class FieldVisit:
    visit_id: str
    asset_id: str
    location: Coordinate
    priority: int
    service_minutes: int
    latest_arrival_minutes: int | None = None

    def __post_init__(self):
        identifier(self.visit_id, 'visit_id')
        identifier(self.asset_id, 'asset_id')
        if not 1 <= self.priority <= 5:
            raise DomainError('field visit priority must be 1 to 5')
        if not 1 <= self.service_minutes <= 480:
            raise DomainError('unsupported field service duration')
        if self.latest_arrival_minutes is not None and not 0 <= self.latest_arrival_minutes <= 1440:
            raise DomainError('field visit latest arrival outside supported window')


@dataclass(frozen=True)
class AdvisoryRoute:
    ordered_visits: tuple[str, ...]
    total_straight_line_km: Decimal
    estimated_minutes: Decimal
    missed_time_windows: tuple[str, ...]
    unvisited: tuple[str, ...]
    advisory_only: bool = True


def propose_field_visit_order(origin: Coordinate, visits: Iterable[FieldVisit],
                              *, max_visits: int = 100,
                              assumed_speed_kmh: Decimal = Decimal('20'),
                              max_minutes: int = 480) -> AdvisoryRoute:
    visits = unique_by(visits, lambda v: v.visit_id)
    speed = decimal_number(assumed_speed_kmh, field='assumed_speed_kmh')
    if speed <= 0 or speed > 200:
        raise DomainError('assumed travel speed outside supported review range')
    if not 1 <= max_visits <= 1000 or not 1 <= max_minutes <= 1440:
        raise DomainError('invalid field route planning bounds')
    pending = list(visits)
    used = []
    missed = []
    km = Decimal('0')
    minutes = Decimal('0')
    current = origin
    while pending and len(used) < max_visits:
        pending.sort(key=lambda v: (-v.priority, haversine_km(current, v.location), v.visit_id))
        next_visit = pending.pop(0)
        distance = haversine_km(current, next_visit.location)
        travel = distance / speed * 60
        if minutes + travel + next_visit.service_minutes > max_minutes:
            pending.append(next_visit)
            break
        arrival = minutes + travel
        if next_visit.latest_arrival_minutes is not None and arrival > next_visit.latest_arrival_minutes:
            missed.append(next_visit.visit_id)
        minutes = arrival + next_visit.service_minutes
        km += distance
        used.append(next_visit.visit_id)
        current = next_visit.location
    return AdvisoryRoute(tuple(used), km, minutes, tuple(missed),
                         tuple(sorted(v.visit_id for v in pending)))


def zone_asset_coverage(matches: Iterable[ZoneMatch]) -> dict[str, object]:
    matches = unique_by(matches, lambda x: x.asset_id)
    counts = defaultdict(int)
    ambiguous = []
    unmatched = []
    for match in matches:
        if match.unambiguous_zone:
            counts[match.unambiguous_zone] += 1
        elif match.containing_zones:
            ambiguous.append(match.asset_id)
        else:
            unmatched.append(match.asset_id)
    return {'matched_by_zone': dict(sorted(counts.items())),
            'ambiguous_assets': tuple(sorted(ambiguous)),
            'unmatched_assets': tuple(sorted(unmatched))}
