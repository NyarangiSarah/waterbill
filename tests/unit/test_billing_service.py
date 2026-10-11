"""Exercise the actual BillingService with a transaction-level fake session.

These tests use the real service source (not a duplicate calculation); database
schema, migrations and locking still need PostgreSQL integration tests.
"""
from datetime import date
from decimal import Decimal
import importlib.util
from pathlib import Path
import re
import sys
from types import ModuleType, SimpleNamespace
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def billing_environment(monkeypatch):
    rows = []

    class Column:
        def desc(self):
            return self

    class Bill:
        bill_date = Column()
        id = Column()

        def __init__(self, **kwargs):
            self.id = str(uuid4())
            vars(self).update(kwargs)

    class Query:
        def __init__(self, filters=None):
            self.filters = filters or {}

        def filter_by(self, **kwargs):
            return Query({**self.filters, **kwargs})

        def order_by(self, *clauses):
            return self

        def first(self):
            hits = [bill for bill in rows if all(
                getattr(bill, key, None) == value for key, value in self.filters.items()
            )]
            return max(hits, key=lambda b: (b.bill_date, b.id)) if hits else None

    Bill.query = Query()

    class Session:
        def add(self, item):
            rows.append(item)

        def flush(self):
            pass

    def stub(name, **attrs):
        item = ModuleType(name)
        for key, val in attrs.items():
            setattr(item, key, val)
        monkeypatch.setitem(sys.modules, name, item)

    # Prevent Flask/SQLAlchemy imports in this *unit* context only.
    for parent in ("db.models", "db.models.billing", "db.models.meter", "db.models.customer"):
        mod = ModuleType(parent)
        mod.__path__ = []
        monkeypatch.setitem(sys.modules, parent, mod)
    stub("db.create", db=SimpleNamespace(session=Session()))
    stub("db.models.billing.billing_cycle", Bill=Bill)
    stub("db.models.meter.meter_reading", MeterReading=object)
    stub("db.models.meter.meter_account", MeterAccount=object)
    stub("db.models.customer.customer", Customer=object)

    spec = importlib.util.spec_from_file_location(
        "_billing_service_in_isolation", ROOT / "modules/billing/billing.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.BillingService, Bill, rows


def fake_input(*, manual=None, units=Decimal("10.00"), when=date(2026, 6, 2)):
    reading = SimpleNamespace(
        id="reading-01", reading_date=when,
        current_reading=Decimal("110.00"),
        previous_reading=Decimal("100.00"),
        consumption=units, amount=manual,
        reading_method="manual" if manual is not None else "actual",
    )
    meter = SimpleNamespace(id="meter-01", meter_number="MT-001",
                            meter_serial_number="SN-001", rate=Decimal("5.55"))
    customer = SimpleNamespace(full_name="Test Customer", customer_number="C001")
    return reading, meter, customer


def test_creates_bill_with_precise_charges_and_due_date(billing_environment):
    service, Bill, rows = billing_environment
    result = service.generate_bill(*fake_input())
    assert result["current_bill"] == 55.50
    assert result["outstanding_due"] == 55.50
    assert result["billing_period"] == "JUN-2026"
    assert result["bill_date"] == "2026-06-02"
    assert result["due_date"] == "2026-07-02"
    assert rows[0].water_charges == Decimal("55.50")
    assert rows[0].outstanding_due == Decimal("55.50")


def test_manual_zero_amount_overrides_consumption(billing_environment):
    service, Bill, rows = billing_environment
    result = service.generate_bill(*fake_input(manual=Decimal("0.00")))
    assert result["current_bill"] == 0
    assert rows[0].water_charges == Decimal("0.00")


def test_bring_forward_uses_outstanding_not_original_bill_total(billing_environment):
    service, Bill, rows = billing_environment
    rows.append(Bill(
        meter_account_id="meter-01", meter_reading_id="previous-reading",
        bill_date=date(2026, 5, 2),
        total_amount=Decimal("100.00"), outstanding_due=Decimal("2.25"),
    ))
    result = service.generate_bill(*fake_input())
    assert result["amount_brought_forward"] == 2.25
    assert result["outstanding_due"] == 57.75
    assert rows[-1].total_amount == Decimal("57.75")


def test_same_reading_cannot_be_billed_twice(billing_environment):
    service, Bill, rows = billing_environment
    service.generate_bill(*fake_input())
    with pytest.raises(ValueError, match="already been billed"):
        service.generate_bill(*fake_input())
    assert len(rows) == 1


def test_bill_number_is_limited_and_not_seconds_based(billing_environment):
    service, Bill, rows = billing_environment
    refs = {service._generate_bill_number("meter-01") for _ in range(120)}
    assert len(refs) == 120
    assert all(len(value) <= 50 and re.fullmatch(r"BILL-\d{8}-[A-F0-9]{20}", value)
               for value in refs)


def test_invalid_rate_does_not_add_bill(billing_environment):
    service, Bill, rows = billing_environment
    reading, meter, customer = fake_input()
    meter.rate = Decimal("-1")
    with pytest.raises(ValueError, match="rate must be nonnegative"):
        service.generate_bill(reading, meter, customer)
    assert rows == []
