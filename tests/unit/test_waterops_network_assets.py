"""Deterministic graph and infrastructure risk tests; no network or DB access."""
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
from dataclasses import replace
import pytest

from water_operations.common import DomainError
from water_operations.network_graph import (
    Junction, Link, Network, NetworkSnapshot, adjacency, reachable,
    source_ids, shortest_path, supplied_junctions, unsupplied_impact,
    bridge_links, connected_components, single_failure_impact,
    vulnerable_links, plan_isolation, summarize_zones,
)
from water_operations.asset_management import (
    Asset, Inspection, MaintenanceAction, Condition, Priority, validate_register,
    latest_inspection_for, risk_assessment, inspection_calendar,
    plan_maintenance, portfolio_summary, maintenance_spend, asset_lifecycle_cost,
)


def demo_network():
    return Network((Junction('SOURCE', 'source', zone_id='A'),
                    Junction('J1', zone_id='A'),
                    Junction('J2', zone_id='B'),
                    Junction('C1', 'customer', '8', zone_id='B', critical=True),
                    Junction('C2', 'customer', '4', zone_id='A')),
                   (Link('L1','SOURCE','J1', 2), Link('V1','J1','J2', 1, 'valve'),
                    Link('L2','J2','C1', 1), Link('L3','J1','C2', 5)))


def test_network_connected_and_shortest():
    n = demo_network()
    assert supplied_junctions(n) == {'SOURCE', 'J1', 'J2', 'C1', 'C2'}
    assert shortest_path(n, 'SOURCE', 'C1').link_ids == ('L1','V1','L2')
    assert shortest_path(n, 'C2', 'SOURCE').length_m == 7
    assert bridge_links(n) == ('L1','L2','L3','V1')
    assert len(connected_components(n)) == 1
    assert source_ids(n, NetworkSnapshot(offline_sources={'SOURCE'})) == frozenset()


def test_network_valve_closure_isolated():
    n = demo_network()
    impacted = unsupplied_impact(n, NetworkSnapshot(closed_links={'V1'}))
    assert impacted.disconnected_customer_ids == ('C1',)
    assert impacted.estimated_demand_weight == 8
    assert impacted.disconnected_critical_ids == ('C1',)
    assert len(connected_components(n, NetworkSnapshot(closed_links={'V1'}))) == 2
    assert summarize_zones(n, NetworkSnapshot(closed_links={'V1'}))[1]['unsupplied_weight'] == 8


def test_network_single_failure_ranking():
    risks = vulnerable_links(demo_network(), critical_only=True)
    assert {link for link, _ in risks} == {'L1','V1','L2'}
    assert single_failure_impact(demo_network(), 'V1').estimated_demand_weight == 8
    assert plan_isolation(demo_network(), 'L2', max_closures=1)


@pytest.mark.parametrize('bad', [
    lambda: Network((Junction('A'),), (Link('E','A','Z',1),)),
    lambda: Network((Junction('A'), Junction('A')), ()),
    lambda: Link('E','A','A',1),
    lambda: Link('E','A','B',0),
    lambda: Junction('A', 'nonsense'),
    lambda: Junction('A','source',1),
])
def test_network_invalid_models(bad):
    with pytest.raises(DomainError):
        bad()


def test_network_invalid_state():
    n = demo_network()
    with pytest.raises(DomainError):
        adjacency(n, NetworkSnapshot(closed_links={'L1'}))
    with pytest.raises(DomainError):
        adjacency(n, NetworkSnapshot(offline_sources={'J1'}))
    with pytest.raises(DomainError):
        shortest_path(n,'SOURCE','INVALID')
    with pytest.raises(DomainError):
        plan_isolation(n,'MISSING')


def demo_asset(condition=Condition.POOR):
    return Asset('A1','pump','Z1',date(2010,1,1),10000,15,5,condition,4,
                 'Maker','Model',date(2012,1,1))


def test_asset_risk_responds_to_age_and_failures():
    old = demo_asset()
    old_score = risk_assessment(old, (), date(2026,10,10))
    young = replace(old, installed_on=date(2025,1,1), failure_count=0,
                    planned_life_years=25, condition=Condition.GOOD, warranty_until=None)
    new_score = risk_assessment(young, (), date(2026,10,10))
    assert old_score.priority in {Priority.URGENT, Priority.IMMEDIATE_REVIEW}
    assert old_score.risk_score > new_score.risk_score
    assert old_score.inspection_overdue
    assert not old_score.warranty_active


def test_asset_inspection_safety_review():
    a = demo_asset()
    i = Inspection('I1','A1', date(2026,1,1), 'TECH',Condition.CRITICAL,
                   ('leaking seal',),'PHOTO1',True)
    validate_register((a,), (i,))
    assessed = risk_assessment(a, (i,), date(2026,3,1))
    assert assessed.priority == Priority.IMMEDIATE_REVIEW
    items, spent = plan_maintenance((a,), (i,), as_of=date(2026,3,1),budget=0)
    assert items[0].suggested_action == 'independent_safety_review'
    assert spent == 0


def test_asset_rejects_unknown_inspection_and_actions():
    a = demo_asset()
    i = Inspection('I1','B1',date(2026,1,1),'TECH', Condition.GOOD)
    with pytest.raises(DomainError):
        validate_register((a,), (i,))
    act = MaintenanceAction('MA1','B1',date(2026,1,1),'repair',100)
    with pytest.raises(DomainError):
        validate_register((a,), (), (act,))


def test_asset_maintenance_calendar_summary():
    a = demo_asset()
    inspection = Inspection('I1','A1',date(2026,1,1),'TECH',Condition.FAIR)
    calendar = inspection_calendar((a,), (inspection,), date(2026,10,10),{'pump':90})
    assert calendar[0]['requires_attention']
    summary = portfolio_summary((a,), (inspection,), date(2026,10,10))
    assert summary.assets == 1
    assert summary.replacement_value == 10000
    assert summary.overdue_inspections == 0  # default 365-day assessment interval
    assert summary.zone_breakdown[0][0] == 'Z1'


def test_asset_maintenance_costs_and_retirement():
    a = demo_asset()
    work = [MaintenanceAction('MA1','A1',date(2026,4,1),'repair',100,2,True),
            MaintenanceAction('MA2','A1',date(2026,8,1),'inspection',200,1,False)]
    report = maintenance_spend((a,), work, date(2026,1,1),date(2026,12,31))
    assert report[0]['corrective_actions'] == 1
    assert report[0]['total_cost'] == 300
    assert asset_lifecycle_cost(a, work, date(2026,10,10))['documented_maintenance'] == 300
    retired = replace(a, retired_on=date(2026,1,1))
    assert portfolio_summary((retired,), (), date(2026,10,10)).active_assets == 0
    assert not plan_maintenance((retired,), (), as_of=date(2026,10,10), budget=10000)[0]


def test_check_valve_is_directed_for_supply_but_connected_physically():
    network = Network((Junction('A','source'),Junction('B')),
                      (Link('CHECK','B','A',1,'check_valve'),))
    assert 'B' not in supplied_junctions(network)
    assert len(connected_components(network)) == 1
