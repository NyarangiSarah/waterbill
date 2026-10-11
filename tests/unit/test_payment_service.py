"""Isolated payment workflow tests against the real service implementation.

The fake persistence layer models ID lookup, commits and transaction reuse;
PostgreSQL uniqueness/concurrency still require end-to-end verification.
"""
from decimal import Decimal
from enum import Enum
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from uuid import uuid4

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def payment_environment(monkeypatch):
    rows = []
    customers = {"C001": SimpleNamespace(id="C001")}
    meters = {"M001": SimpleNamespace(id="M001", customer_id="C001")}
    counters = {"commits": 0, "rollbacks": 0}

    class PaymentStatus(Enum):
        PENDING = "pending"
        COMPLETED = "completed"
        FAILED = "failed"
        REVERSED = "reversed"
        CANCELLED = "cancelled"

    class AllocationStatus(Enum):
        AUTO_ALLOCATED = "auto_allocated"
        PENDING_MANUAL = "pending_manual"
        MANUALLY_ALLOCATED = "manually_allocated"

    class Payment:
        def __init__(self, **attrs):
            self.id = str(uuid4())
            vars(self).update(attrs)

    class Query:
        def __init__(self, filters=None):
            self.filters = filters or {}

        def filter_by(self, **kwargs):
            return Query({**self.filters, **kwargs})

        def first(self):
            return next((p for p in rows if all(getattr(p, k, None) == v
                         for k, v in self.filters.items())), None)

        def get(self, id):
            return next((p for p in rows if p.id == id), None)

    Payment.query = Query()

    class Column:
        def in_(self, values):
            return values

    class Customer:
        primary_phone = Column()
        query = SimpleNamespace(get=lambda id: customers.get(id))

    class MeterAccount:
        query = SimpleNamespace(get=lambda id: meters.get(id))

    class Session:
        def add(self, payment):
            rows.append(payment)

        def commit(self):
            counters["commits"] += 1

        def rollback(self):
            counters["rollbacks"] += 1

    fake_db = ModuleType("db.create")
    fake_db.db = SimpleNamespace(session=Session())
    monkeypatch.setitem(sys.modules, "db.create", fake_db)
    fake_models = ModuleType("db.models")
    fake_models.__path__ = []
    for key, val in {
        "Payment": Payment, "PaymentStatus": PaymentStatus,
        "AllocationStatus": AllocationStatus,
        "Customer": Customer, "MeterAccount": MeterAccount,
    }.items():
        setattr(fake_models, key, val)
    monkeypatch.setitem(sys.modules, "db.models", fake_models)

    spec = importlib.util.spec_from_file_location(
        "_payment_service_in_isolation", ROOT / "modules/payment/payment.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return SimpleNamespace(
        service=module.PaymentService, rows=rows, customers=customers, meters=meters,
        session=counters, PaymentStatus=PaymentStatus, AllocationStatus=AllocationStatus,
    )


def sample_payment(**overrides):
    data = dict(
        amount="12.25", mpesa_transaction_id="TX-100",
        mpesa_phone_number="254701111111", customer_id="C001",
        meter_account_id="M001",
    )
    data.update(overrides)
    return data


def test_authenticated_source_data_records_verified_payment(payment_environment):
    e = payment_environment
    result = e.service.create_payment(sample_payment())
    assert result["success"] and not result["duplicate"]
    assert result["allocation_details"]["auto_allocated"]
    assert result["payment"].status == e.PaymentStatus.COMPLETED
    assert result["payment"].allocation_status == e.AllocationStatus.AUTO_ALLOCATED
    assert result["payment"].amount == Decimal("12.25")
    assert len(e.rows) == 1 and e.session["commits"] == 1


def test_replayed_transaction_does_not_create_or_commit_twice(payment_environment):
    e = payment_environment
    e.service.create_payment(sample_payment())
    replay = e.service.create_payment(sample_payment())
    assert replay["success"] and replay["duplicate"]
    assert len(e.rows) == 1 and e.session["commits"] == 1


@pytest.mark.parametrize("change", [
    {"amount": "999"}, {"mpesa_phone_number": "254711111111"},
])
def test_conflicting_transaction_replay_rejected(payment_environment, change):
    e = payment_environment
    e.service.create_payment(sample_payment())
    altered = e.service.create_payment(sample_payment(**change))
    assert altered["success"] is False
    assert "Conflicting duplicate" in altered["message"]
    assert len(e.rows) == 1


@pytest.mark.parametrize("change", [
    {"amount": "-1"}, {"amount": "0"},
    {"amount": "0.004"}, {"amount": "NaN"},
    {"mpesa_transaction_id": ""}, {"mpesa_transaction_id": "A" * 51},
    {"mpesa_phone_number": ""},
])
def test_invalid_gateway_event_rejected_before_database_write(payment_environment, change):
    e = payment_environment
    with pytest.raises(ValueError):
        e.service.create_payment(sample_payment(**change))
    assert e.rows == [] and e.session["commits"] == 0


def test_meter_customer_mismatch_rejected(payment_environment):
    e = payment_environment
    e.meters["M001"].customer_id = "OTHER"
    result = e.service.create_payment(sample_payment())
    assert not result["success"]
    assert len(e.rows) == 0


def test_unknown_customer_not_silently_allocated(payment_environment):
    e = payment_environment
    result = e.service.create_payment(sample_payment(customer_id="missing"))
    assert not result["success"] and "Customer not found" in result["message"]
    assert e.session["commits"] == 0


def test_unmatched_verified_payment_stays_pending_manual_allocation(payment_environment, monkeypatch):
    e = payment_environment
    monkeypatch.setattr(e.service, "_find_customer_by_phone", staticmethod(lambda number: None))
    data = sample_payment()
    data.pop("customer_id")
    data.pop("meter_account_id")
    result = e.service.create_payment(data)
    assert result["success"]
    assert result["payment"].status == e.PaymentStatus.COMPLETED
    assert result["payment"].allocation_status == e.AllocationStatus.PENDING_MANUAL
    assert result["payment"].customer_id is None


def test_cannot_manually_allocate_already_allocated_payment(payment_environment):
    e = payment_environment
    payment = e.service.create_payment(sample_payment())["payment"]
    result = e.service.allocate_payment(payment.id, "C001", "M001")
    assert not result["success"] and "already been allocated" in result["message"]


def test_cannot_manually_allocate_reversed_payment(payment_environment):
    e = payment_environment
    payment = e.service.create_payment(sample_payment())["payment"]
    payment.status = e.PaymentStatus.REVERSED
    payment.allocation_status = e.AllocationStatus.PENDING_MANUAL
    result = e.service.allocate_payment(payment.id, "C001", "M001")
    assert not result["success"] and "Only completed" in result["message"]


def test_payments_cannot_be_destroyed(payment_environment):
    e = payment_environment
    payment = e.service.create_payment(sample_payment())["payment"]
    result = e.service.delete_payment(payment.id)
    assert not result["success"] and len(e.rows) == 1


def test_direct_status_change_cannot_create_verified_funds(payment_environment):
    e = payment_environment
    payment = e.service.create_payment(sample_payment())["payment"]
    result = e.service.update_status(payment.id, e.PaymentStatus.REVERSED)
    assert result["success"] is False
    assert payment.status == e.PaymentStatus.COMPLETED
    assert e.session["commits"] == 1


def test_legacy_status_change_cannot_revive_reversed_payment(payment_environment):
    e = payment_environment
    payment = e.service.create_payment(sample_payment())["payment"]
    payment.status = e.PaymentStatus.REVERSED
    result = e.service.update_status(payment.id, e.PaymentStatus.COMPLETED)
    assert not result["success"] and payment.status == e.PaymentStatus.REVERSED


def test_report_tracks_reversed_payments_separately(payment_environment, monkeypatch):
    from datetime import date
    e = payment_environment
    Payment = e.rows.__class__  # List runtime type is immaterial to the report.
    first = SimpleNamespace(amount=Decimal("21.10"), status=e.PaymentStatus.COMPLETED,
                            allocation_status=e.AllocationStatus.AUTO_ALLOCATED)
    second = SimpleNamespace(amount=Decimal("9.00"), status=e.PaymentStatus.REVERSED,
                             allocation_status=e.AllocationStatus.PENDING_MANUAL)
    third = SimpleNamespace(amount=Decimal("3.50"), status=e.PaymentStatus.PENDING,
                            allocation_status=e.AllocationStatus.PENDING_MANUAL)
    for item in (first, second, third):
        item.schema = SimpleNamespace(dump=lambda p: {"amount": str(p.amount)})
    monkeypatch.setattr(e.service, "list_payments", staticmethod(
        lambda **kwargs: [first, second, third]))
    report = e.service.generate_payments_report(date(2026, 1, 1), date(2026, 2, 1))
    summary = report["summary"]
    assert summary["gross_recorded_amount_decimal"] == "33.60"
    assert summary["net_completed_amount_decimal"] == "21.10"
    assert summary["reversed_amount_decimal"] == "9.00"
    assert summary["reversed_count"] == 1
    assert summary["pending_allocation_count"] == 0


def test_manual_allocation_requires_customer_and_meter_not_only_customer(payment_environment):
    e = payment_environment
    payment = e.service.create_payment(sample_payment())["payment"]
    payment.allocation_status = e.AllocationStatus.PENDING_MANUAL
    result = e.service.allocate_payment(payment.id, "C001", None)
    assert not result["success"]
    assert e.session["commits"] == 1
    assert payment.allocation_status == e.AllocationStatus.PENDING_MANUAL


def test_manual_allocation_refuses_to_reassign_known_customer(payment_environment):
    e = payment_environment
    payment = e.service.create_payment(sample_payment())["payment"]
    payment.allocation_status = e.AllocationStatus.PENDING_MANUAL
    e.customers["C002"] = SimpleNamespace(id="C002")
    e.meters["M002"] = SimpleNamespace(id="M002", customer_id="C002")
    result = e.service.allocate_payment(payment.id, "C002", "M002")
    assert not result["success"]
    assert "customer association" in result["message"]
    assert payment.customer_id == "C001"


def test_manual_allocation_refuses_to_reassign_known_meter(payment_environment):
    e = payment_environment
    payment = e.service.create_payment(sample_payment())["payment"]
    payment.allocation_status = e.AllocationStatus.PENDING_MANUAL
    e.meters["M002"] = SimpleNamespace(id="M002", customer_id="C001")
    result = e.service.allocate_payment(payment.id, "C001", "M002")
    assert not result["success"]
    assert "meter association" in result["message"]
    assert payment.meter_account_id == "M001"


def test_manual_allocation_can_assign_only_previously_unmatched_verified_funds(payment_environment):
    e = payment_environment
    payment = e.service.create_payment(sample_payment())["payment"]
    payment.allocation_status = e.AllocationStatus.PENDING_MANUAL
    payment.customer_id = None
    payment.meter_account_id = None
    result = e.service.allocate_payment(payment.id, "C001", "M001")
    assert result["success"]
    assert payment.customer_id == "C001" and payment.meter_account_id == "M001"
    assert payment.allocation_status == e.AllocationStatus.MANUALLY_ALLOCATED
