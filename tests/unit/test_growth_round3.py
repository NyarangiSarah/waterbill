"""Independent functional checks for the AI-assisted offline utility expansion.

These fixtures never contact a real WaterBill database, submit payments, or
issue commands to field equipment. All numeric inputs are synthetic.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D
from hashlib import sha256
import importlib
import pkgutil
import random

import pytest

from water_operations.common import DomainError
from water_operations import water_supply_allocation as wa
from water_operations import field_evidence_sync as fs
from water_operations import inventory_supply as inv
from water_operations import tariff_scenarios as ts
from water_operations import service_geography as geo
from water_operations import benefits_realization as br
from water_operations import data_reliability as dr
from water_operations import data_exchange_contracts as ex
from water_operations import supplier_performance as sp
from water_operations import privacy_requests as pr

TODAY = date(2026, 10, 10)
NOW = datetime(2026, 10, 10, 12, tzinfo=timezone.utc)
HEX0 = '0' * 64
HEX1 = '1' * 64
HEX2 = '2' * 64


def supply(available='30', reserve='3'):
    return wa.SupplyEnvelope('env-a', 'zone-a', D(available), D(reserve),
                             date(2026, 1, 1), date(2027, 1, 1), 'review-a', 'reviewer-b')


def group(n, demand, minimum, priority=3):
    return wa.DemandGroup(f'group-{n}', 'zone-a', D(demand), D(minimum),
                          priority, 10, f'evidence-{n}', 'domestic')


@pytest.mark.parametrize('seed', range(120))
def test_shortage_allocation_is_bounded_deterministic_and_conservative(seed):
    rng = random.Random(seed)
    available = rng.randint(0, 300)
    reserve = rng.randint(0, available)
    groups = []
    for i in range(rng.randint(1, 16)):
        demand = rng.randint(0, 60)
        minimum = rng.randint(0, demand)
        groups.append(group(i, str(demand), str(minimum), rng.randint(1, 5)))
    env = supply(str(available), str(reserve))
    result = wa.allocate_shortage(env, groups, as_of=TODAY)
    assert result.available_after_reserve_m3 == available - reserve
    assert D('0') <= result.allocated_m3 <= available - reserve
    assert result.allocated_m3 == sum((x.allocated_m3 for x in result.lines), D(0))
    assert result.unmet_m3 == sum((x.unmet_m3 for x in result.lines), D(0))
    for line in result.lines:
        assert D(0) <= line.allocated_m3 <= line.requested_m3
        assert line.allocated_m3 + line.unmet_m3 == line.requested_m3
    assert result == wa.allocate_shortage(env, reversed(groups), as_of=TODAY)


@pytest.mark.parametrize('available,reserve,expected', [
    ('0', '0', 'CRITICAL_MINIMUM_ALLOCATION_SHORTFALL'),
    ('10', '0', 'DEMAND_NOT_FULLY_COVERED'),
    ('100', '10', None),
])
def test_shortage_accounting_warning_thresholds(available, reserve, expected):
    result = wa.allocate_shortage(supply(available, reserve),
                                  [group(1, '12', '8')], as_of=TODAY)
    if expected:
        assert expected in result.warnings
    else:
        assert result.unmet_m3 == D('0')


def test_shortage_zone_mismatch_and_expired_envelope_fail_closed():
    other = replace(group(1, '2', '1'), zone_id='other-zone')
    with pytest.raises(DomainError):
        wa.allocate_shortage(supply(), [other], as_of=TODAY)
    with pytest.raises(DomainError):
        wa.allocate_shortage(supply(), [group(1, '2', '1')], as_of=date(2030, 1, 1))


def device():
    return fs.FieldDevice('device-a', 'operator-a', 'branch-a', NOW - timedelta(days=5),
                          NOW + timedelta(days=5), 'registration-a')


def record(n, *, local_seq=None, previous=HEX0, digest=HEX1, resource_id=None):
    return fs.OfflineRecord(f'record-{n}', 'device-a', 'branch-a', 'meter',
                            resource_id or f'meter-{n}', NOW - timedelta(hours=1),
                            n if local_seq is None else local_seq, previous, digest,
                            f'custody-{n}')


def batch(records, *, first=None, last=None):
    return fs.SyncBatch('batch-a', 'device-a', NOW - timedelta(minutes=1),
                        first if first is not None else min(r.local_sequence for r in records),
                        last if last is not None else max(r.local_sequence for r in records),
                        tuple(r.record_id for r in records),
                        fs.offline_manifest_hash(records), 'operator-a')


def findings(assessment):
    return {f.code for f in assessment.findings}


def test_offline_chain_valid_and_replay_detection():
    first, second = record(1), record(2, previous=HEX1, digest=HEX2)
    assessment = fs.validate_offline_batch(device(), batch([first, second]),
                                           [first, second], [], as_of=NOW)
    assert assessment.accepted and assessment.record_count == 2
    replay = fs.validate_offline_batch(device(), batch([first, second]),
                                       [first, second], [first], as_of=NOW)
    assert not replay.accepted
    assert 'ALREADY_ACCEPTED_RECORD_REPLAY' in findings(replay)
    assert 'REPLAYED_LOCAL_SEQUENCE' in findings(replay)


def test_offline_chain_rejects_out_of_window_and_corrupted_predecessor():
    first, second = record(1), record(2, previous=HEX0, digest=HEX2)
    bad = fs.validate_offline_batch(device(), batch([first, second], first=1, last=1),
                                    [first, second], [], as_of=NOW)
    assert not bad.accepted
    assert 'BROKEN_OFFLINE_CHAIN' in findings(bad)
    assert 'SEQUENCE_OUTSIDE_MANIFEST' in findings(bad)


def test_offline_chain_rejects_expired_registration_and_future_record():
    first = record(1)
    expired = replace(device(), authorization_expires_at=NOW - timedelta(minutes=1))
    assessed = fs.validate_offline_batch(expired, batch([first]), [first], [], as_of=NOW)
    assert 'DEVICE_REGISTRATION_EXPIRED' in findings(assessed)
    future = replace(first, captured_at=NOW + timedelta(hours=1))
    assessed = fs.validate_offline_batch(device(), batch([future]), [future], [], as_of=NOW)
    assert 'FUTURE_OFFLINE_RECORD' in findings(assessed)


def lot():
    return inv.StockLot('lot-a', 'sku-a', 'warehouse-a', date(2026, 1, 1),
                        date(2027, 1, 1), D('17.50'), 'supplier-a', 'certificate-a')


def stock_event(name, action, quantity, **kwargs):
    return inv.StockEvent(name, 'lot-a', action, D(quantity),
                          TODAY, 'worker-a', f'voucher-{name}', **kwargs)


def test_inventory_receipts_quarantine_reservations_and_released_stock():
    events = [stock_event('a-recv', inv.StockAction.RECEIVE, '30'),
              stock_event('z-quarantine', inv.StockAction.QUARANTINE, '4')]
    reservation = inv.Reservation('reservation-a', 'lot-a', 'job-a', D('8'),
                                  TODAY, TODAY + timedelta(days=1))
    snapshot = inv.stock_snapshot([lot()], events, [reservation], TODAY)
    assert snapshot.positions[0].on_hand == D('30')
    assert snapshot.positions[0].quarantined == D('4')
    assert snapshot.positions[0].available == D('18')
    assert snapshot.available('sku-a') == D('18')


def test_inventory_rejects_phantom_issues_and_self_approved_adjustments():
    with pytest.raises(DomainError):
        stock_event('invalid', inv.StockAction.ADJUST_DOWN, '4', approved_by='worker-a')
    with pytest.raises(DomainError):
        inv.stock_snapshot([lot()], [stock_event('issue', inv.StockAction.ISSUE,
                                               '3', work_order='job-a')], [], TODAY)


def tariff(*, minimum='0', tax='0'):
    return ts.ScenarioTariff('scenario-a', 'domestic', 'KES', date(2026, 1, 1),
                             D('100'), D(minimum), D(tax),
                             (ts.ScenarioBand(D('10'), D('20')),
                              ts.ScenarioBand(None, D('30'))), 'policy-a')


@pytest.mark.parametrize('volume,consumption', [
    ('0', '0'), ('1', '20'), ('10', '200'), ('11', '230'), ('15.5', '365')
])
def test_tariff_uses_incremental_bands(volume, consumption):
    quote = ts.evaluate_scenario(tariff(), D(volume))
    assert quote.consumption_charge == D(consumption)
    assert quote.bill_total == quote.consumption_charge + quote.fixed_charge + quote.tax
    assert quote.bill_total >= 0


def test_tariff_rejects_nonmonotone_thresholds_and_negative_use():
    with pytest.raises(DomainError):
        ts.ScenarioTariff('bad', 'domestic', 'KES', TODAY, D('0'), D('0'), D('0'),
                          (ts.ScenarioBand(D('4'), D('1')),
                           ts.ScenarioBand(D('3'), D('2')),
                           ts.ScenarioBand(None, D('3'))), 'policy-a')
    with pytest.raises(DomainError):
        ts.evaluate_scenario(tariff(), D('-1'))


def square():
    points = tuple(geo.Coordinate(D(a), D(b)) for a, b in
                   ((0, 0), (0, 2), (2, 2), (2, 0), (0, 0)))
    return geo.ServicePolygon('polygon-a', 'zone-a', points, 'survey-a', 1)


@pytest.mark.parametrize('lat,lon,expected', [
    ('1', '1', True), ('3', '1', False), ('0', '1', True), ('1', '0', True)
])
def test_polygon_membership_and_boundary(lat, lon, expected):
    assert geo.point_in_polygon(geo.Coordinate(D(lat), D(lon)), square()) is expected


def test_polygon_rejects_self_crossing_and_reports_zone_overlap():
    with pytest.raises(DomainError):
        geo.ServicePolygon('cross', 'zone-a', tuple(geo.Coordinate(D(a), D(b))
                          for a, b in ((0,0),(2,2),(0,2),(2,0),(0,0))), 'survey-a', 1)
    match = geo.locate_assets([geo.LocatedAsset('asset-a', geo.Coordinate(D('1'), D('1')),
                                                   'meter', 'survey-a')],
                              [square(), replace(square(), polygon_id='polygon-b', zone_id='zone-b')])
    assert match[0].unambiguous_zone is None
    assert 'OVERLAPPING_ZONE_COVERAGE' in match[0].warnings


def benefit():
    return br.ExpectedBenefit('benefit-a', 'project-a', 'loss_reduction', 'percent',
                              D('30'), D('20'), date(2026, 1, 1), TODAY,
                              'baseline-a', 'owner-a', br.BenefitDirection.DECREASE)


def test_benefits_require_verified_outcome_not_construction_completion():
    result = br.assess_benefit(benefit(), [], [], as_of=TODAY)
    assert result.target_met is None
    assert 'NO_INDEPENDENTLY_VERIFIED_OUTCOME' in result.findings
    obs = br.OutcomeMeasurement('obs-a', 'benefit-a', TODAY, D('19'),
                                 'meter-a', 'collector-a', 'reviewer-b', 'verified')
    result = br.assess_benefit(benefit(), [obs], [], as_of=TODAY)
    assert result.target_met is True
    assert result.verified_actual == D('19')
    with pytest.raises(DomainError):
        replace(obs, independently_reviewed_by='collector-a')


def test_feed_reports_missed_delivery_and_schema_drift():
    feed = dr.DataFeed('feed-a', 'system-a', 'branch-a', 60, 5, 'owner-a', 2, True)
    arrival = dr.FeedDelivery('delivery-a', 'feed-a', NOW - timedelta(hours=2),
                              NOW - timedelta(hours=1, minutes=40), 1, 40, 5, HEX1)
    result = dr.assess_data_feed(feed, [arrival], start=NOW - timedelta(hours=3),
                                 end=NOW, as_of=NOW)
    assert result.expected_deliveries == 3
    assert result.schema_mismatch == 1
    assert result.invalid_records == 5
    assert 'SCHEMA_DRIFT' in result.findings
    assert 'MISSING_BATCH_DELIVERY' in result.findings


def test_exchange_checks_digest_and_schema_before_parsing():
    payload = b'ref,count\na,3\nb,4\n'
    schema = ex.ExchangeSchema('schema-a', 1, 'system-a',
                               (ex.ExchangeField('ref','identifier',True,False),
                                ex.ExchangeField('count','integer',True,False)),
                               ('ref',), 'approval-a', date(2026, 1, 1))
    batch = ex.ExchangeBatch('batch-a', 'schema-a', 1, 'system-a',
                             NOW - timedelta(hours=1), 2, sha256(payload).hexdigest(),
                             '', 'monitoring')
    review = ex.validate_exchange(schema, batch, payload, as_of=NOW)
    assert review.valid
    assert review.accepted_count == 2
    with pytest.raises(DomainError):
        ex.validate_exchange(schema, batch, payload + b'c,7\n', as_of=NOW)


def test_every_water_operations_module_imports_without_side_effects():
    import water_operations
    modules = [name for _, name, _ in pkgutil.iter_modules(water_operations.__path__)]
    assert len(modules) >= 50
    for name in modules:
        obj = importlib.import_module('water_operations.' + name)
        assert obj.__name__.endswith(name)


def test_supplier_score_requires_proven_delivery_sample_and_current_qualification():
    supplier = sp.Supplier('supplier-a', 'chemicals', date(2025, 1, 1),
                           'clear', date(2027, 1, 1), 'branch-a')
    policy = sp.ScoringPolicy('policy-a', date(2026, 1, 1), D('.5'), D('.3'), D('.2'), 2)
    received = sp.DeliveryRecord('delivery-a', 'supplier-a', TODAY, TODAY,
                                 D('10'), D('0'), D('10'), 'inspection-a', 'approver-a')
    one = sp.score_supplier(supplier, [received], [], policy, as_of=TODAY)
    assert one.weighted_score is None
    assert 'INSUFFICIENT_EVIDENCE' in one.findings
    two = replace(received, delivery_id='delivery-b')
    complete = sp.score_supplier(supplier, [received, two], [], policy, as_of=TODAY)
    assert complete.weighted_score == D('100')
    expired = replace(supplier, qualification_expires=date(2026, 9, 1))
    assert sp.score_supplier(expired, [received, two], [], policy,
                             as_of=TODAY).weighted_score is None


def test_privacy_consent_withdrawal_and_separation_by_purpose():
    record = pr.ConsentRecord('consent-a', 'subject-a', 'purpose-a', 'sms',
                              NOW - timedelta(days=10), None, 'signed-a')
    assert pr.consent_at('subject-a', 'purpose-a', 'sms', [record], NOW)
    assert not pr.consent_at('subject-a', 'purpose-b', 'sms', [record], NOW)
    withdrawn = replace(record, withdrawn_at=NOW - timedelta(days=1))
    assert not pr.consent_at('subject-a', 'purpose-a', 'sms', [withdrawn], NOW)
    assert pr.consent_at('subject-a', 'purpose-a', 'sms', [withdrawn],
                          NOW - timedelta(days=2))


def test_privacy_pseudonyms_need_external_secret_and_are_purpose_bound():
    pepper = b'X' * 32
    one = pr.pseudonymize_external_reference('subject-a', secret_pepper=pepper, purpose='service')
    two = pr.pseudonymize_external_reference('subject-a', secret_pepper=pepper, purpose='reporting')
    assert one != two and len(one) == 64
    with pytest.raises(DomainError):
        pr.pseudonymize_external_reference('subject-a', secret_pepper=b'short', purpose='service')


def test_notification_campaign_does_not_count_unverified_receivers_as_eligible():
    from water_operations import notification_campaign_audit as nc
    campaign = nc.Campaign('campaign-a', 'incident-a', 'safety-notice',
                           NOW - timedelta(hours=2), NOW + timedelta(hours=2),
                           'branch-a', 'approver-a', 'creator-a', 'routine')
    good = nc.CampaignTarget('target-a', 'campaign-a', 'customer-a', 'sms',
                             'consent-a', 'en', 'verified')
    bad = nc.CampaignTarget('target-b', 'campaign-a', 'customer-b', 'sms',
                            '', 'en', 'unverified')
    delivered = nc.DeliveryEvidence('attempt-a', 'target-a', 'provider-a',
                                    NOW - timedelta(minutes=3), NOW - timedelta(minutes=1),
                                    'delivered', 'evidence-a')
    result = nc.campaign_review(campaign, [good, bad], [delivered], as_of=NOW)
    assert result.targets == 2 and result.eligible == 1
    assert result.delivered == 1 and result.deliverability_fraction == 1
    with pytest.raises(DomainError):
        replace(campaign, independent_approver='creator-a')


def test_ot_advisory_is_flagged_not_auto_remediated():
    from water_operations import ot_asset_inventory as ot
    asset = ot.OTAsset('asset-a', 'station-a', 'plc', ot.AssetCriticality.SAFETY_CRITICAL,
                       'model-a', 'v1', 'engineer-a', date(2026, 1, 1),
                       internet_exposed=True)
    advisory = ot.FirmwareAdvisory('advisory-a', 'vendor-a', 'model-a', ('v1',),
                                   date(2026, 6, 1), 'critical', 'bulletin-a', 'review-a')
    assessment, = ot.assess_ot_exposure([asset], [advisory], [], [], as_of=TODAY)
    assert assessment.requires_review
    assert 'FIRMWARE_ADVISORY_MATCH' in assessment.warnings
    assert 'NO_CURRENT_VERIFIED_COMPENSATING_CONTROLS' in assessment.warnings
    with pytest.raises(DomainError):
        ot.PatchException('exception-a', 'asset-a', 'advisory-a', TODAY, TODAY,
                          'case-a', 'approver-a', 'approver-a')


def test_risk_review_flags_out_of_appetite_uncontrolled_risk():
    from water_operations import risk_assurance as ra
    risk = ra.Risk('risk-a', 'branch-a', ra.RiskDomain.WATER_QUALITY,
                   'Long-term service outage', date(2026, 1, 1), 4, 5,
                   'owner-a', 'hazard-a', 8)
    outcome = ra.assess_risk(risk, [], [], [], as_of=TODAY)
    assert outcome.inherent_score == 20
    assert outcome.above_appetite
    assert 'NO_RECORDED_CONTROLS' in outcome.warnings
    with pytest.raises(DomainError):
        replace(risk, likelihood=6)


def test_reliability_repeat_failures_and_independent_repairs():
    from water_operations import maintenance_reliability as mr
    policy = mr.ReliabilityPolicy('policy-a', 'pump', 30, 24, 4,
                                  NOW - timedelta(days=200))
    first = mr.FailureEvent('event-a', 'pump-a', NOW - timedelta(days=12),
                            NOW - timedelta(days=12) + timedelta(hours=6),
                            'bearing', 'service', 'log-a', 'reviewer-a')
    second = mr.FailureEvent('event-b', 'pump-a', NOW - timedelta(days=4),
                             NOW - timedelta(days=4) + timedelta(hours=5),
                             'bearing', 'service', 'log-b', 'reviewer-b')
    result = mr.failure_reliability('pump-a', [first, second], policy, as_of=NOW)
    assert result.failure_count == 2
    assert result.repeat_failures == 1
    assert result.total_downtime_hours == D('11')
    assert 'REPEATED_FAILURE_MODE' in result.findings
    with pytest.raises(DomainError):
        mr.RepairEvidence('repair-a', 'event-a', NOW, 'same', 'same', 'spare-a', 'note-a', True)


def test_operating_budget_reconciles_approved_amounts_without_posting():
    from water_operations import operating_budget as ob
    line = ob.BudgetLine('line-a', 'centre-a', date(2026, 10, 1), 'energy',
                         D('200'), 'KES', 'approver-a', 'budget-a')
    posted = ob.ActualCost('cost-a', 'centre-a', TODAY, 'energy', D('55'),
                           'KES', 'posting-a', True)
    actual, = ob.budget_variances([line], [posted], [], as_of=TODAY)
    assert actual.adjusted_budget == D('200')
    assert actual.actual_cost == D('55')
    assert actual.variance_remaining == D('145')
    with pytest.raises(DomainError):
        ob.BudgetTransfer('transfer-a', 'line-a', 'line-b', D('10'), TODAY,
                          'manager-a', 'manager-b', 'manager-b', 'approval-a')


def test_exchange_duplicate_primary_key_never_returns_valid():
    payload = b'ref,count\na,3\na,4\n'
    schema = ex.ExchangeSchema('schema-a', 1, 'system-a',
                               (ex.ExchangeField('ref','identifier',True,False),
                                ex.ExchangeField('count','integer',True,False)),
                               ('ref',), 'approval-a', date(2026, 1, 1))
    batch = ex.ExchangeBatch('batch-a', 'schema-a', 1, 'system-a',
                             NOW - timedelta(hours=1), 2, sha256(payload).hexdigest(),
                             '', 'monitoring')
    result = ex.validate_exchange(schema, batch, payload, as_of=NOW)
    assert not result.valid
    assert result.accepted_count == 1
    assert 'DUPLICATE_PRIMARY_KEY' in {x.code for x in result.violations}


def test_offline_cli_can_render_tariff_without_database(tmp_path):
    import json
    from scripts.utility_review_cli import main
    input_file = tmp_path / 'tariff.json'
    output_file = tmp_path / 'review.json'
    input_file.write_text(json.dumps({'tariff': {
        'scenario_id': 'scenario-a', 'customer_class': 'domestic', 'currency': 'KES',
        'effective_on': '2026-01-01', 'fixed_fee': '100', 'minimum_bill': '0',
        'tax_fraction': '0', 'approval_ref': 'policy-a',
        'blocks': [{'upper_volume': '10', 'price_per_m3': '20'},
                   {'upper_volume': None, 'price_per_m3': '30'}]},
        'volumes_m3': ['2', '12']}), encoding='utf-8')
    assert main(['tariff', str(input_file), '--output', str(output_file)]) == 0
    result = json.loads(output_file.read_text(encoding='utf-8'))
    assert result['quotes'][0]['bill_total'] == '140.00'
    assert result['quotes'][1]['bill_total'] == '360.00'


def test_cli_rejects_overwriting_its_input_file(tmp_path):
    import json
    from scripts.utility_review_cli import main
    input_file = tmp_path / 'same.json'
    input_file.write_text(json.dumps({'tariff': {
        'scenario_id': 'scenario-a', 'customer_class': 'domestic', 'currency': 'KES',
        'effective_on': '2026-01-01', 'fixed_fee': '0', 'minimum_bill': '0',
        'tax_fraction': '0', 'approval_ref': 'policy-a',
        'blocks': [{'upper_volume': None, 'price_per_m3': '10'}]},
        'volumes_m3': ['1']}), encoding='utf-8')
    assert main(['tariff', str(input_file), '--output', str(input_file)]) == 2
