"""Executable billing invariants. No Flask or production database required."""
from decimal import Decimal

import pytest

from modules.billing.rules import (
    calculate_water_charges,
    consumption_for,
    decimal_value,
    stored_decimal,
    total_outstanding,
    validate_reading_request,
)


@pytest.mark.parametrize("current,previous,expected", [
    ("0", "0", "0.00"),
    ("100.00", "100.00", "0.00"),
    ("101.01", "100.98", "0.03"),
    ("100.005", "99.995", "0.01"),
    ("99999999.99", "99999999.98", "0.01"),
])
def test_consumption_exact_delta(current, previous, expected):
    assert consumption_for(current, previous) == Decimal(expected)


@pytest.mark.parametrize("current,previous", [
    ("0", "0.01"), ("100", "100.01"), ("-1", "0"),
    ("NaN", "1"), ("Infinity", "1"), (None, "0"),
])
def test_consumption_rejects_invalid_values(current, previous):
    with pytest.raises(ValueError):
        consumption_for(current, previous)


@pytest.mark.parametrize("value", [None, True, False, [], {}, "", "x", "NaN", "+Inf", float("inf")])
def test_invalid_decimal_inputs(value):
    with pytest.raises(ValueError):
        decimal_value(value, name="value")


@pytest.mark.parametrize("amount,expected", [
    ("0", "0.00"),
    ("1.004", "1.00"),
    ("1.005", "1.01"),
    ("1.015", "1.02"),
    ("0.005", "0.01"),
    ("99999999.99", "99999999.99"),
])
def test_money_rounds_at_storage_boundary(amount, expected):
    assert stored_decimal(amount, name="amount") == Decimal(expected)


@pytest.mark.parametrize("amount", ["99999999.995", "100000000", "-0.01", "-Infinity"])
def test_rejects_out_of_range_amounts(amount):
    with pytest.raises(ValueError):
        stored_decimal(amount, name="amount")


def test_negative_or_under_cent_positive_payment_rejected():
    for value in ["-1", "0", "0.004", "0.00", "NaN"]:
        with pytest.raises(ValueError):
            stored_decimal(value, name="payment", strictly_positive=True)


@pytest.mark.parametrize("consumption,rate,expected", [
    ("10.00", "5.50", "55.00"),
    ("0.00", "100.00", "0.00"),
    ("0.01", "0.5", "0.01"),
    ("0.03", "0.15", "0.00"),
    ("0.03", "0.50", "0.02"),
])
def test_water_charge_money_rounding(consumption, rate, expected):
    result = calculate_water_charges(consumption=consumption, rate=rate)
    assert result == Decimal(expected)


def test_manual_zero_amount_is_not_dropped():
    assert calculate_water_charges(
        consumption="50", rate="500", manual_amount="0"
    ) == Decimal("0.00")


def test_manual_charge_takes_precedence():
    assert calculate_water_charges(
        consumption="50", rate="100", manual_amount="7.995"
    ) == Decimal("8.00")


@pytest.mark.parametrize("rate", ["-1", "NaN", "Infinity", "1000000"])
def test_invalid_meter_rate_rejected(rate):
    with pytest.raises(ValueError):
        calculate_water_charges(consumption="1", rate=rate)


def test_missing_amount_and_consumption_rejected():
    with pytest.raises(ValueError):
        calculate_water_charges(consumption=None, rate="1")


def test_carry_forward_paid_off_balance_and_new_charge():
    assert total_outstanding(brought_forward="0", water_charges="99.99") == Decimal("99.99")
    assert total_outstanding(brought_forward="100.01", water_charges="1.01") == Decimal("101.02")


def test_balance_overflow_rejected():
    with pytest.raises(ValueError):
        total_outstanding(brought_forward="99999999.99", water_charges="0.01")


@pytest.mark.parametrize("reading,manual,method", [
    ("0", None, "actual"),
    ("0", "0", "estimated"),
    (None, "0", "manual"),
    ("3.25", None, "estimated"),
])
def test_valid_reading_requests(reading, manual, method):
    validate_reading_request(current_reading=reading, manual_amount=manual, reading_method=method)


@pytest.mark.parametrize("reading,manual,method", [
    (None, None, "actual"),
    (None, None, "manual"),
    ("10", None, "manual"),
    ("0", None, "unknown"),
    ("-1", None, "actual"),
    ("nan", None, "estimated"),
])
def test_invalid_reading_requests(reading, manual, method):
    with pytest.raises(ValueError):
        validate_reading_request(current_reading=reading, manual_amount=manual, reading_method=method)
