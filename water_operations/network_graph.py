"""Auditable graph analysis of a water distribution network.

This is a *connectivity* model, not a hydraulic solver. In particular, a
reachable supply does not imply adequate residual pressure or flow. Any
isolation suggestion requires an engineer's field review before operation.

All functions are deterministic and side-effect free; the proposed valve
states do not operate physical equipment or change a database.
"""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, replace
from decimal import Decimal
from heapq import heappop, heappush
from itertools import combinations
from typing import Iterable, Mapping

from .common import DomainError, decimal_number, identifier, unique_by


@dataclass(frozen=True)
class Junction:
    junction_id: str
    kind: str = 'distribution'
    demand_weight: Decimal = Decimal('0')
    critical: bool = False
    zone_id: str = 'UNASSIGNED'

    def __post_init__(self):
        identifier(self.junction_id, 'junction_id')
        identifier(self.zone_id, 'zone_id')
        if self.kind not in {'source', 'reservoir', 'distribution', 'customer', 'hydrant'}:
            raise DomainError('unsupported junction type')
        object.__setattr__(self, 'demand_weight', decimal_number(self.demand_weight, field='demand_weight'))
        if not isinstance(self.critical, bool):
            raise DomainError('critical must be boolean')
        if self.kind in {'source', 'reservoir'} and self.demand_weight:
            raise DomainError('source/reservoir cannot also report customer demand')


@dataclass(frozen=True)
class Link:
    link_id: str
    first: str
    second: str
    length_m: Decimal
    kind: str = 'pipe'
    normally_open: bool = True
    capacity_weight: Decimal = Decimal('1')
    condition: str = 'normal'

    def __post_init__(self):
        identifier(self.link_id, 'link_id')
        identifier(self.first, 'first')
        identifier(self.second, 'second')
        if self.first == self.second:
            raise DomainError('self-loop network links are not supported')
        length = decimal_number(self.length_m, field='length_m')
        capacity = decimal_number(self.capacity_weight, field='capacity_weight')
        if length <= 0 or capacity <= 0:
            raise DomainError('links need positive length and capacity')
        object.__setattr__(self, 'length_m', length)
        object.__setattr__(self, 'capacity_weight', capacity)
        if self.kind not in {'pipe', 'valve', 'pump', 'check_valve'}:
            raise DomainError('unsupported link kind')
        if self.condition not in {'normal', 'failed', 'isolated', 'under_inspection'}:
            raise DomainError('unsupported link condition')
        if not isinstance(self.normally_open, bool):
            raise DomainError('normally_open must be boolean')


@dataclass(frozen=True)
class Network:
    junctions: tuple[Junction, ...]
    links: tuple[Link, ...]

    def __post_init__(self):
        junctions = unique_by(self.junctions, lambda j: j.junction_id)
        links = unique_by(self.links, lambda l: l.link_id)
        nodes = {j.junction_id for j in junctions}
        if not nodes:
            raise DomainError('network requires at least one junction')
        for link in links:
            if link.first not in nodes or link.second not in nodes:
                raise DomainError(f'{link.link_id}: link endpoint not in network')
        object.__setattr__(self, 'junctions', junctions)
        object.__setattr__(self, 'links', links)


@dataclass(frozen=True)
class NetworkSnapshot:
    """Operator-entered, reviewable state; does not operate real valves."""
    closed_links: frozenset[str] = frozenset()
    failed_links: frozenset[str] = frozenset()
    offline_sources: frozenset[str] = frozenset()

    def __post_init__(self):
        for collection in (self.closed_links, self.failed_links, self.offline_sources):
            for name in collection:
                identifier(name)


@dataclass(frozen=True)
class PathResult:
    junctions: tuple[str, ...]
    link_ids: tuple[str, ...]
    length_m: Decimal
    proxy_cost: Decimal


@dataclass(frozen=True)
class Impact:
    disconnected_junction_ids: tuple[str, ...]
    disconnected_customer_ids: tuple[str, ...]
    disconnected_critical_ids: tuple[str, ...]
    estimated_demand_weight: Decimal
    zones: tuple[str, ...]


@dataclass(frozen=True)
class IsolationOption:
    closed_valves: tuple[str, ...]
    isolated_link: str
    impact: Impact
    collateral_closed_links: tuple[str, ...]
    feasible_by_topology: bool
    note: str


def validate_snapshot(network: Network, snapshot: NetworkSnapshot) -> None:
    link_ids = {link.link_id for link in network.links}
    junctions = {node.junction_id: node for node in network.junctions}
    if (snapshot.closed_links | snapshot.failed_links) - link_ids:
        raise DomainError('snapshot refers to unknown link')
    if snapshot.offline_sources - junctions.keys():
        raise DomainError('snapshot refers to unknown source')
    if any(junctions[name].kind not in {'source', 'reservoir'} for name in snapshot.offline_sources):
        raise DomainError('only source/reservoir junctions may be offline')
    valves = {link.link_id for link in network.links if link.kind == 'valve'}
    if snapshot.closed_links - valves:
        raise DomainError('closed_links must refer only to valves')


def link_open(link: Link, snapshot: NetworkSnapshot) -> bool:
    if link.condition in {'failed', 'isolated'} or link.link_id in snapshot.failed_links:
        return False
    if link.kind == 'valve' and (link.link_id in snapshot.closed_links or not link.normally_open):
        return False
    return True


def adjacency(network: Network, snapshot: NetworkSnapshot) -> dict[str, tuple[tuple[str, Link], ...]]:
    validate_snapshot(network, snapshot)
    graph: dict[str, list[tuple[str, Link]]] = {node.junction_id: [] for node in network.junctions}
    for link in network.links:
        if link_open(link, snapshot):
            graph[link.first].append((link.second, link))
            if link.kind != 'check_valve':
                graph[link.second].append((link.first, link))
    return {key: tuple(sorted(items, key=lambda pair: (pair[0], pair[1].link_id))) for key, items in graph.items()}


def source_ids(network: Network, snapshot: NetworkSnapshot) -> frozenset[str]:
    validate_snapshot(network, snapshot)
    return frozenset(node.junction_id for node in network.junctions
                     if node.kind in {'source', 'reservoir'} and node.junction_id not in snapshot.offline_sources)


def reachable(network: Network, start_ids: Iterable[str], snapshot: NetworkSnapshot = NetworkSnapshot()) -> frozenset[str]:
    graph = adjacency(network, snapshot)
    starts = tuple(start_ids)
    if any(start not in graph for start in starts):
        raise DomainError('unknown starting junction')
    found = set(starts)
    queue = deque(sorted(starts))
    while queue:
        current = queue.popleft()
        for next_id, link in graph[current]:
            if next_id not in found:
                found.add(next_id)
                queue.append(next_id)
    return frozenset(found)


def supplied_junctions(network: Network, snapshot: NetworkSnapshot = NetworkSnapshot()) -> frozenset[str]:
    return reachable(network, source_ids(network, snapshot), snapshot)


def unsupplied_impact(network: Network, snapshot: NetworkSnapshot = NetworkSnapshot()) -> Impact:
    fed = supplied_junctions(network, snapshot)
    absent = sorted((node for node in network.junctions if node.junction_id not in fed), key=lambda x: x.junction_id)
    return Impact(
        tuple(node.junction_id for node in absent),
        tuple(node.junction_id for node in absent if node.kind == 'customer'),
        tuple(node.junction_id for node in absent if node.critical),
        sum((node.demand_weight for node in absent), Decimal('0')),
        tuple(sorted({node.zone_id for node in absent})),
    )


def shortest_path(network: Network, start: str, end: str,
                  snapshot: NetworkSnapshot = NetworkSnapshot(), *,
                  penalize_low_capacity: bool = False) -> PathResult | None:
    graph = adjacency(network, snapshot)
    if start not in graph or end not in graph:
        raise DomainError('unknown route endpoint')
    # Dijkstra with path signature as secondary key makes equal-cost answers deterministic.
    queue = [(Decimal('0'), (start,), start, tuple(), Decimal('0'))]
    best: dict[str, tuple[Decimal, tuple[str, ...]]] = {}
    while queue:
        cost, signature, current, links, length = heappop(queue)
        if current in best and best[current] <= (cost, signature):
            continue
        best[current] = (cost, signature)
        if current == end:
            return PathResult(signature, links, length, cost)
        for nxt, link in graph[current]:
            step = link.length_m / link.capacity_weight if penalize_low_capacity else link.length_m
            next_cost = cost + step
            next_signature = signature + (nxt,)
            if nxt not in best or (next_cost, next_signature) < best[nxt]:
                heappush(queue, (next_cost, next_signature, nxt, links + (link.link_id,), length + link.length_m))
    return None


def connected_components(network: Network, snapshot: NetworkSnapshot = NetworkSnapshot()) -> tuple[frozenset[str], ...]:
    """Undirected physical components, regardless of check-valve direction.

    Use ``supplied_junctions`` when investigating permitted supply direction;
    connectedness here is strictly structural rather than hydraulic.
    """
    validate_snapshot(network, snapshot)
    graph: dict[str, set[str]] = {node.junction_id: set() for node in network.junctions}
    for link in network.links:
        if not link_open(link, snapshot):
            continue
        graph[link.first].add(link.second)
        graph[link.second].add(link.first)
    remaining = set(graph)
    components = []
    while remaining:
        seed = min(remaining)
        discovered = {seed}
        queue = deque((seed,))
        while queue:
            for adjacent in sorted(graph[queue.popleft()]):
                if adjacent not in discovered:
                    discovered.add(adjacent)
                    queue.append(adjacent)
        remaining.difference_update(discovered)
        components.append(frozenset(discovered))
    return tuple(components)


def bridge_links(network: Network, snapshot: NetworkSnapshot = NetworkSnapshot()) -> tuple[str, ...]:
    """Find links whose outage increases weakly-connected components.

    The directed check-valve exception is ignored here: this is a structural
    civil-works report, not a proof of supply under pressure.
    """
    enabled = [link for link in network.links if link_open(link, snapshot)]
    graph = defaultdict(list)
    for link in enabled:
        graph[link.first].append((link.second, link.link_id))
        graph[link.second].append((link.first, link.link_id))
    discovery: dict[str, int] = {}
    low: dict[str, int] = {}
    bridges = []
    counter = 0

    def explore(node: str, parent_edge: str | None):
        nonlocal counter
        counter += 1
        discovery[node] = low[node] = counter
        for neighbor, edge in sorted(graph[node]):
            if edge == parent_edge:
                continue
            if neighbor not in discovery:
                explore(neighbor, edge)
                low[node] = min(low[node], low[neighbor])
                if low[neighbor] > discovery[node]:
                    bridges.append(edge)
            else:
                low[node] = min(low[node], discovery[neighbor])

    for node in sorted(j.junction_id for j in network.junctions):
        if node not in discovery:
            explore(node, None)
    return tuple(sorted(bridges))


def single_failure_impact(network: Network, link_id: str,
                          snapshot: NetworkSnapshot = NetworkSnapshot()) -> Impact:
    if link_id not in {link.link_id for link in network.links}:
        raise DomainError('unknown link')
    failed = replace(snapshot, failed_links=snapshot.failed_links | {link_id})
    return unsupplied_impact(network, failed)


def vulnerable_links(network: Network, snapshot: NetworkSnapshot = NetworkSnapshot(),
                     *, critical_only: bool = False) -> tuple[tuple[str, Impact], ...]:
    baseline = unsupplied_impact(network, snapshot)
    losses = []
    for link in sorted(network.links, key=lambda x: x.link_id):
        if not link_open(link, snapshot):
            continue
        impact = single_failure_impact(network, link.link_id, snapshot)
        demand_increment = impact.estimated_demand_weight - baseline.estimated_demand_weight
        critical_increment = set(impact.disconnected_critical_ids) - set(baseline.disconnected_critical_ids)
        if (critical_increment if critical_only else demand_increment > 0 or critical_increment):
            losses.append((link.link_id, impact))
    return tuple(losses)


def plan_isolation(network: Network, target_link: str,
                   snapshot: NetworkSnapshot = NetworkSnapshot(), *,
                   max_closures: int = 3) -> tuple[IsolationOption, ...]:
    """Enumerate small *candidate* valve closures; never imply field safety.

    A closure plan is topologically feasible when the two target endpoints
    cannot be connected under the proposed graph. Plans are ranked by demand
    weight disconnected from sources, then the number of closures.
    Physical isolation requires pressure, backfeed and asset checks not here.
    """
    if max_closures < 0 or max_closures > 5:
        raise DomainError('max_closures must be between 0 and 5')
    by_id = {link.link_id: link for link in network.links}
    if target_link not in by_id:
        raise DomainError('target link not present')
    target = by_id[target_link]
    candidates = [link.link_id for link in network.links
                  if link.kind == 'valve' and link_open(link, snapshot)
                  and link.link_id != target_link]
    if len(candidates) > 32:
        raise DomainError('too many valves for exhaustive isolation; partition the analysis')
    proposals = []
    failed = replace(snapshot, failed_links=snapshot.failed_links | {target_link})
    for count in range(min(max_closures, len(candidates)) + 1):
        for valves in combinations(sorted(candidates), count):
            proposed = replace(failed, closed_links=failed.closed_links | frozenset(valves))
            connected = reachable(network, (target.first,), proposed)
            feasible = target.second not in connected
            if feasible:
                proposals.append(IsolationOption(
                    valves, target_link, unsupplied_impact(network, proposed),
                    tuple(sorted(proposed.closed_links)), True,
                    'Connectivity-only candidate; verify field isolation, backfeed and pressure',
                ))
    return tuple(sorted(proposals, key=lambda option: (
        option.impact.estimated_demand_weight,
        len(option.closed_valves),
        option.closed_valves,
    )))


def summarize_zones(network: Network, snapshot: NetworkSnapshot = NetworkSnapshot()) -> tuple[dict, ...]:
    fed = supplied_junctions(network, snapshot)
    zones = defaultdict(list)
    for junction in network.junctions:
        zones[junction.zone_id].append(junction)
    summaries = []
    for zone, nodes in sorted(zones.items()):
        total = sum((node.demand_weight for node in nodes), Decimal('0'))
        supplied = sum((node.demand_weight for node in nodes if node.junction_id in fed), Decimal('0'))
        summaries.append({'zone_id': zone, 'junctions': len(nodes),
                          'critical_unsupplied': tuple(sorted(node.junction_id for node in nodes
                                                             if node.critical and node.junction_id not in fed)),
                          'total_demand_weight': total, 'supplied_weight': supplied,
                          'unsupplied_weight': total - supplied})
    return tuple(summaries)
