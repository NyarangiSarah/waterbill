"""Offline functional regression tests for new utility-domain modules."""
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
import pytest

from water_operations.common import DomainError, money, volume
from water_operations.tariffs import TariffBand, TariffPlan, rate_usage, select_plan
from water_operations.meter_quality import Reading, check_reading_chain, detect_daily_outliers
from water_operations.water_balance import calculate_balance
from water_operations.payment_matching import BankLine, LedgerReceipt, reconcile
from water_operations.customer_cases import CustomerCase, CaseStatus, advance_case
from water_operations.import_validation import METER_READINGS, validate_csv

UTC = timezone.utc

@pytest.mark.parametrize('value', [None, True, 'NaN', 'Infinity', '-4', 'broken'])
def test_money_rejects_invalid(value):
    with pytest.raises(DomainError):
        money(value)

@pytest.mark.parametrize('value,expected', [('1.234','1.234'), ('1.2351','1.235'), ('0','0.000')])
def test_volume_quantization(value, expected):
    assert volume(value) == Decimal(expected)

def sample_tariff():
    return TariffPlan('RESIDENTIAL', date(2026, 1, 1),
                      (TariffBand(Decimal('10'), Decimal('2')),
                       TariffBand(None, Decimal('3'))), Decimal('5'),
                      Decimal('0'), Decimal('0.1'))

@pytest.mark.parametrize('quantity,total', [('0','5.50'), ('5','16.50'), ('10','27.50'), ('11','30.80')])
def test_tariff_amounts(quantity, total):
    assert rate_usage(sample_tariff(), Decimal(quantity)).total == Decimal(total)

def test_duplicate_tariff_dates_rejected():
    with pytest.raises(DomainError):
        select_plan([sample_tariff(), sample_tariff()], 'RESIDENTIAL', date(2026, 7, 1))

def test_invalid_tariff_cap_rejected():
    with pytest.raises(DomainError):
        TariffPlan('R', date(2026, 1, 1), (TariffBand(10,1), TariffBand(9,2), TariffBand(None,3)))

def reading(day, count, evidence):
    return Reading('M1', datetime(2026, 1, day, tzinfo=UTC), Decimal(count), 'manual', evidence)

def test_negative_reading_is_not_billed():
    interval = check_reading_chain([reading(1, 10, 'R1'), reading(3, 9, 'R2')])[0]
    assert interval.used is None
    assert 'COUNTER_REGRESSION' in [f.code for f in interval.flags]

def test_meter_rollover_is_only_a_flag():
    interval = check_reading_chain([reading(1, 99, 'R1'), reading(3, 2, 'R2')], counter_limit=100)[0]
    assert interval.used == Decimal('3')
    assert 'POSSIBLE_ROLLOVER' in [f.code for f in interval.flags]

def test_balance_reconciles():
    b = calculate_balance(input_volume=100, billed_metered=70, unbilled_authorized=10,
                          apparent_losses=5)
    assert b.real_losses == 15
    assert b.non_revenue_water == 30
    assert b.residual == 0

def test_balance_rejects_overallocation():
    with pytest.raises(DomainError):
        calculate_balance(input_volume=10, billed_metered=20)

def test_payment_exact_match():
    bank = [BankLine('B1', 'RC1', date(2026,1,2), 100, 'A1')]
    ledger = [LedgerReceipt('L1', 'RC1', date(2026,1,1), 100, 'A1')]
    result = reconcile(bank, ledger)
    assert result.matched_total == 100
    assert not result.findings

def test_payment_mismatch_is_not_match():
    bank = [BankLine('B1', 'RC1', date(2026,1,2), 100, 'A1')]
    ledger = [LedgerReceipt('L1', 'RC1', date(2026,1,1), 105, 'A1')]
    result = reconcile(bank, ledger)
    assert not result.matched
    assert result.findings[0].code == 'AMOUNT_MISMATCH'

def test_case_transition_and_replay():
    start = datetime(2026,1,1,tzinfo=UTC)
    case = CustomerCase('C1', 'CU1', 'billing', 'normal', start)
    progressed = advance_case(case, event_id='E1', actor='STAFF1', at=start,
                              new_status=CaseStatus.TRIAGED, explanation='Reviewed')
    assert progressed.status == CaseStatus.TRIAGED
    with pytest.raises(DomainError):
        advance_case(progressed, event_id='E1', actor='STAFF1', at=start,
                     new_status=CaseStatus.INVESTIGATING, explanation='Repeated event')

def test_csv_preflight_rejects_invalid_without_writing():
    rows = 'reading_id,meter_id,date,counter\nR1,M1,2026-01-01,1.2\nR2,M1,2026-01-02,-3\n'
    outcome = validate_csv(rows, METER_READINGS)
    assert len(outcome.accepted) == 1
    assert len(outcome.rejected) == 1

from water_operations.service_orders import WorkOrder, JobState, JobEvidence, move, assign, add_evidence
from water_operations.demand_forecast import DailyUsage, forecast_moving_median, evaluate_forecast

def test_work_order_independent_verification():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    order = WorkOrder('J1', 'ACC1', 'repair', 'REQUESTER')
    order = move(order, event_id='E1', actor='MANAGER', at=now,
                 to_state=JobState.APPROVED, reason='Reviewed')
    order = assign(order, 'TECH1')
    order = move(order, event_id='E2', actor='MANAGER', at=now,
                 to_state=JobState.SCHEDULED, reason='Scheduled')
    order = move(order, event_id='E3', actor='TECH1', at=now,
                 to_state=JobState.IN_PROGRESS, reason='Arrived')
    order = add_evidence(order, JobEvidence('PHOTO1', 'photo_digest', 'abc', now, 'TECH1'))
    order = move(order, event_id='E4', actor='TECH1', at=now,
                 to_state=JobState.SUBMITTED, reason='Completed')
    with pytest.raises(DomainError):
        move(order, event_id='E5', actor='TECH1', at=now,
             to_state=JobState.VERIFIED, reason='Self-review')
    verified = move(order, event_id='E6', actor='AUDITOR', at=now,
                    to_state=JobState.VERIFIED, reason='Independently checked')
    assert verified.state == JobState.VERIFIED

def test_forecast_and_evaluation():
    history = [DailyUsage(date(2026,1,i), Decimal(i)) for i in range(1,6)]
    forecast = forecast_moving_median(history, horizon=2)
    assert len(forecast.points) == 2
    metrics = evaluate_forecast(forecast, [DailyUsage(date(2026,1,6), 4)])
    assert metrics['observations'] == 1

@pytest.mark.parametrize('horizon', [0,-1,367,1.5])
def test_invalid_forecast_horizon(horizon):
    rows = [DailyUsage(date(2026,1,i), 2) for i in range(1,5)]
    with pytest.raises(DomainError):
        forecast_moving_median(rows, horizon=horizon)
