"""Exact-decimal, database-independent rules for water consumption and billing.

This module intentionally imports only the standard library. It can be tested
without connecting to the production billing database. All persisted meter
readings and monetary amounts use two decimal places (SQL NUMERIC(10, 2)).
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

CENTS = Decimal("0.01")
# Numeric(10, 2) permits eight integer digits; never silently overflow it.
MAX_STORED_VALUE = Decimal("99999999.99")


def decimal_value(value: object, *, name: str) -> Decimal:
    """Parse a finite decimal, without converting through binary float first."""
    if value is None or isinstance(value, bool) or isinstance(value, (dict, list, tuple)):
        raise ValueError(f"{name} must be a finite number")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{name} must be a finite number") from None
    if not parsed.is_finite():
        raise ValueError(f"{name} must be a finite number")
    return parsed


def stored_decimal(value: object, *, name: str, strictly_positive: bool = False) -> Decimal:
    """Validate a nonnegative NUMERIC(10,2), rounding once, half-up."""
    amount = decimal_value(value, name=name)
    if amount < 0 or (strictly_positive and amount <= 0):
        raise ValueError(f"{name} must be {'positive' if strictly_positive else 'nonnegative'}")
    # Reject overflow before rounding, and catch an overflow caused by rounding.
    if amount > MAX_STORED_VALUE:
        raise ValueError(f"{name} is outside the supported numeric range")
    try:
        amount = amount.quantize(CENTS, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        raise ValueError(f"{name} is outside the supported numeric range") from None
    if amount > MAX_STORED_VALUE:
        raise ValueError(f"{name} is outside the supported numeric range")
    if strictly_positive and amount == 0:
        raise ValueError(f"{name} must be at least 0.01")
    return amount


def consumption_for(current_reading: object, previous_reading: object) -> Decimal:
    """Compute a nonnegative reading delta, allowing a genuine zero reading."""
    current = stored_decimal(current_reading, name="current_reading")
    previous = stored_decimal(previous_reading, name="previous_reading")
    if current < previous:
        raise ValueError("current_reading cannot be less than previous_reading")
    return current - previous


def calculate_water_charges(
    *, consumption: object | None, rate: object, manual_amount: object | None = None
) -> Decimal:
    """Use a supplied manual charge, including zero, or a metered charge."""
    if manual_amount is not None:
        return stored_decimal(manual_amount, name="manual_amount")
    if consumption is None:
        raise ValueError("consumption or manual_amount is required")
    units = stored_decimal(consumption, name="consumption")
    unit_rate = decimal_value(rate, name="rate")
    if unit_rate < 0:
        raise ValueError("rate must be nonnegative")
    # Numeric(10,4) on MeterAccount.rate
    if unit_rate > Decimal("999999.9999"):
        raise ValueError("rate is outside the supported numeric range")
    return stored_decimal(units * unit_rate, name="water_charges")


def total_outstanding(*, brought_forward: object, water_charges: object) -> Decimal:
    previous = stored_decimal(brought_forward, name="brought_forward")
    charge = stored_decimal(water_charges, name="water_charges")
    return stored_decimal(previous + charge, name="total_amount")


def validate_reading_request(
    *, current_reading: object | None, manual_amount: object | None, reading_method: str
) -> None:
    """Validate input before any database writes are attempted."""
    if reading_method not in {"actual", "estimated", "manual"}:
        raise ValueError("reading_method must be actual, estimated or manual")
    if current_reading is None and manual_amount is None:
        raise ValueError("current_reading or manual_amount is required")
    if current_reading is not None:
        stored_decimal(current_reading, name="current_reading")
    if manual_amount is not None:
        stored_decimal(manual_amount, name="manual_amount")
    if reading_method == "manual" and manual_amount is None:
        raise ValueError("manual reading_method requires manual_amount")
