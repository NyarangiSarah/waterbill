"""Transaction-oriented tests of the real MeterReadingService.

A fake row lock/session lets us test zero, manual and rollback paths without
requiring a real PostgreSQL instance; SQL locking remains integration work.
"""
from datetime import date
from decimal import Decimal
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def meter_environment(monkeypatch):
    rows = []
    meter = SimpleNamespace(
        id="M-001", customer_id="C-001", status="active",
        current_reading=Decimal("100.00"), last_reading_date=None,
    )
    customer = SimpleNamespace(id="C-001")
    state = SimpleNamespace(commits=0, rollbacks=0, bill_calls=0)

    class Query:
        def __init__(self, records, filters=None):
            self.records = records
            self.filters = filters or {}

        def filter_by(self, **kw):
            return Query(self.records, {**self.filters, **kw})

        def with_for_update(self):
            return self

        def first(self):
            return next((row for row in self.records if all(
                getattr(row, k, None) == v for k, v in self.filters.items()
            )), None)

    class Reading:
        query = Query(rows)

        def __init__(self, **kw):
            self.id = str(uuid4())
            vars(self).update(kw)

    class MeterAccount:
        query = Query([meter])

    class Customer:
        query = SimpleNamespace(get=lambda id: customer if id == "C-001" else None)

    class Bill:
        query = Query([])

    class Session:
        pending = []

        def add(self, object):
            self.pending.append(object)

        def flush(self):
            pass

        def commit(self):
            rows.extend(self.pending)
            self.pending.clear()
            state.commits += 1

        def rollback(self):
            self.pending.clear()
            state.rollbacks += 1

    def generate_bill(meter_reading, meter_account, customer):
        state.bill_calls += 1
        return {"bill_number": "BILL-TEST", "meter_account_id": meter_account.id}

    for parent in ("db.models", "db.models.meter", "db.models.billing", "db.models.customer"):
        mod = ModuleType(parent)
        mod.__path__ = []
        monkeypatch.setitem(sys.modules, parent, mod)
    for name, attributes in {
        "db.create": {"db": SimpleNamespace(session=Session())},
        "db.models.meter.meter_reading": {"MeterReading": Reading},
        "db.models.meter.meter_account": {"MeterAccount": MeterAccount},
        "db.models.customer.customer": {"Customer": Customer},
        "db.models.billing.billing_cycle": {"Bill": Bill},
        "modules.billing.billing": {"BillingService": SimpleNamespace(generate_bill=generate_bill)},
    }.items():
        module = ModuleType(name)
        for key, val in attributes.items():
            setattr(module, key, val)
        monkeypatch.setitem(sys.modules, name, module)

    spec = importlib.util.spec_from_file_location(
        "_meter_service_in_isolation", ROOT / "modules/meter_reading/meter_reading.py"
    )
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return SimpleNamespace(service=loaded.MeterReadingService, meter=meter,
                           customer=customer, rows=rows, state=state)


def test_successful_reading_updates_account_and_commits(meter_environment):
    e = meter_environment
    result = e.service.process_meter_reading("M-001", "115.20", reading_date=date(2026, 6, 1))
    assert result["success"]
    assert result["meter_reading"]["consumption"] == 15.20
    assert e.meter.current_reading == Decimal("115.20")
    assert e.meter.last_reading_date == date(2026, 6, 1)
    assert e.state.commits == 1 and e.state.bill_calls == 1
    assert len(e.rows) == 1


def test_same_zero_initial_meter_reading_is_valid(meter_environment):
    e = meter_environment
    e.meter.current_reading = Decimal("0")
    result = e.service.process_meter_reading("M-001", "0", reading_date=date(2026, 6, 1))
    assert result["success"] and result["meter_reading"]["consumption"] == 0.0
    assert result["meter_reading"]["current_reading"] == 0.0
    assert e.meter.current_reading == 0


def test_manual_zero_charge_keeps_physical_meter_value(meter_environment):
    e = meter_environment
    result = e.service.process_meter_reading(
        "M-001", manual_amount="0", reading_method="manual", reading_date=date(2026, 6, 1)
    )
    assert result["success"]
    assert result["meter_reading"]["amount"] == 0
    assert result["meter_reading"]["consumption"] is None
    assert e.meter.current_reading == Decimal("100.00")
    assert e.meter.last_reading_date is None


def test_negative_consumption_rolls_back_without_bill(meter_environment):
    e = meter_environment
    result = e.service.process_meter_reading("M-001", "99.99")
    assert not result["success"]
    assert e.state.commits == 0 and e.state.rollbacks == 1
    assert e.state.bill_calls == 0 and len(e.rows) == 0
    assert e.meter.current_reading == Decimal("100.00")


def test_unsupported_reading_method_rolls_back(meter_environment):
    e = meter_environment
    result = e.service.process_meter_reading("M-001", "101", reading_method="fake")
    assert not result["success"] and e.state.rollbacks == 1
    assert e.state.bill_calls == 0


def test_stale_backdated_reading_rejected(meter_environment):
    e = meter_environment
    e.meter.last_reading_date = date(2026, 6, 2)
    result = e.service.process_meter_reading(
        "M-001", "101", reading_date=date(2026, 6, 1)
    )
    assert not result["success"] and "precedes" in result["error"]
    assert not e.rows


def test_unknown_meter_rolls_back(meter_environment):
    e = meter_environment
    result = e.service.process_meter_reading("unknown", "110")
    assert not result["success"]
    assert e.state.bill_calls == 0


def test_baseline_cannot_be_overwritten_after_a_reading(meter_environment):
    e = meter_environment
    e.service.process_meter_reading("M-001", "101", reading_date=date(2026, 6, 1))
    result = e.service.set_initial_meter_reading("M-001", "0")
    assert not result["success"] and "cannot be changed" in result["error"]
    assert e.meter.current_reading == Decimal("101.00")


def test_initial_baseline_setup_succeeds_when_uninitialized(meter_environment):
    e = meter_environment
    result = e.service.set_initial_meter_reading("M-001", "500.256")
    assert result["success"]
    assert result["initial_reading"] == 500.26
    assert e.meter.current_reading == Decimal("500.26")
    assert e.state.commits == 1


def test_meter_with_negative_initial_value_does_not_commit(meter_environment):
    e = meter_environment
    result = e.service.set_initial_meter_reading("M-001", "-0.01")
    assert not result["success"] and e.state.commits == 0
