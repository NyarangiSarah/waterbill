"""Regression tests using real SQLAlchemy transactions and the actual new
settlement ORM models, with an isolated SQLite schema standing in for Flask.
PostgreSQL row-lock/race behavior requires the separate integration gate.
"""
from datetime import datetime
from decimal import Decimal
from enum import Enum
import importlib.util
import os
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import (
    CheckConstraint, Column, DateTime, Enum as SAEnum, ForeignKey, Index,
    Numeric, String, UniqueConstraint, create_engine, event,
)
from sqlalchemy.orm import DeclarativeBase, scoped_session, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[2]


def test_domain_rules_are_explicit_and_refuse_fractional_money():
    from modules.payment.ledger_rules import exact_money, valid_operation_key
    assert exact_money("32.20", name="charge") == Decimal("32.20")
    for value in (float(2), "1.001", "NaN", "Infinity", "-2", "0", True, None):
        with pytest.raises(ValueError):
            exact_money(value, name="charge")
    assert valid_operation_key("waterbill-2026:request-001") == "waterbill-2026:request-001"
    for key in ("tiny", "x" * 81, "x" * 11 + " ", None):
        with pytest.raises(ValueError):
            valid_operation_key(key)


@pytest.fixture
def ledger(monkeypatch):
    class Base(DeclarativeBase):
        pass

    class BaseModel:
        def __init__(self, *args, **kwargs):
            self.id = str(uuid4())
            for key, value in kwargs.items():
                setattr(self, key, value)

    class PaymentStatus(Enum):
        PENDING = "pending"
        COMPLETED = "completed"
        FAILED = "failed"
        REVERSED = "reversed"
        CANCELLED = "cancelled"

    class MeterAccount(Base):
        __tablename__ = "meter_accounts"
        id = Column(String(60), primary_key=True)
        customer_id = Column(String(60), nullable=False)

    class Payment(Base):
        __tablename__ = "payments"
        id = Column(String(60), primary_key=True)
        meter_account_id = Column(String(60), ForeignKey("meter_accounts.id"))
        customer_id = Column(String(60))
        amount = Column(Numeric(10, 2), nullable=False)
        status = Column(SAEnum(PaymentStatus), nullable=False)
        updated_at = Column(DateTime)
        bill_id = Column(String(60), ForeignKey("bills.id"))

    class Bill(Base):
        __tablename__ = "bills"
        id = Column(String(60), primary_key=True)
        meter_account_id = Column(String(60), ForeignKey("meter_accounts.id"), nullable=False)
        bill_date = Column(DateTime, nullable=False)
        amount_brought_forward = Column(Numeric(10, 2), nullable=False)
        water_charges = Column(Numeric(10, 2), nullable=False)
        total_amount = Column(Numeric(10, 2), nullable=False)
        amount_paid = Column(Numeric(10, 2), nullable=False)
        outstanding_due = Column(Numeric(10, 2), nullable=False)
        status = Column(String(20), nullable=False)

    class PaymentAllocation(Base):
        __tablename__ = "payment_allocations"
        id = Column(String(60), primary_key=True)
        bill_id = Column(String(60), ForeignKey("bills.id"), nullable=False)

    pg_url = os.getenv("WATERBILL_TEST_DATABASE_URL")
    pg_schema = None
    admin_engine = None
    if pg_url:
        from scripts.postgres_test_safety import require_disposable_postgres
        require_disposable_postgres(pg_url)
        # One disposable isolated PostgreSQL schema per fixture. The GitHub CI
        # runner supplies a temporary local service; never point this at prod.
        admin_engine = create_engine(pg_url)
        assert admin_engine.dialect.name == "postgresql"
        pg_schema = "waterbill_test_" + uuid4().hex[:16]
        with admin_engine.begin() as connection:
            connection.execute(text(f"CREATE SCHEMA {pg_schema}"))
        engine = create_engine(pg_url, connect_args={"options": f"-csearch_path={pg_schema}"})
    else:
        engine = create_engine("sqlite+pysqlite:///:memory:",
                               connect_args={"check_same_thread": False}, poolclass=StaticPool)

        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, record):
            connection.execute("PRAGMA foreign_keys=ON")

    Session = scoped_session(sessionmaker(bind=engine, autoflush=True, expire_on_commit=False))
    session = Session
    db = SimpleNamespace(
        Model=Base, Column=Column, String=String, ForeignKey=ForeignKey,
        Numeric=Numeric, DateTime=DateTime, CheckConstraint=CheckConstraint,
        Index=Index, session=session,
    )

    def module(name, **fields):
        fake = ModuleType(name)
        fake.__path__ = []
        fake.__dict__.update(fields)
        monkeypatch.setitem(sys.modules, name, fake)
        return fake

    module("db.create", db=db)
    module("db.models.base_model", BaseModel=BaseModel)
    models = module("db.models")
    module("db.models.payment")
    spec = importlib.util.spec_from_file_location(
        "db.models.payment.settlement", ROOT / "db/models/payment/settlement.py"
    )
    ledger_models = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "db.models.payment.settlement", ledger_models)
    spec.loader.exec_module(ledger_models)
    for name, cls in {
        "Bill": Bill, "MeterAccount": MeterAccount, "Payment": Payment,
        "PaymentAllocation": PaymentAllocation, "PaymentStatus": PaymentStatus,
        "SettlementEntry": ledger_models.SettlementEntry,
        "PaymentReversal": ledger_models.PaymentReversal,
    }.items():
        setattr(models, name, cls)

    spec = importlib.util.spec_from_file_location(
        "_settlement_service_live_sqlalchemy", ROOT / "modules/payment/settlement_service.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    Base.metadata.create_all(engine)

    meter = MeterAccount(id="M-1", customer_id="C-1")
    payment = Payment(
        id="P-1", customer_id="C-1", meter_account_id="M-1",
        amount=Decimal("110.00"), status=PaymentStatus.COMPLETED,
    )
    first = Bill(
        id="B-1", meter_account_id="M-1", bill_date=datetime(2026, 1, 1),
        amount_brought_forward=Decimal("0"), water_charges=Decimal("80"),
        total_amount=Decimal("80"), outstanding_due=Decimal("80"),
        amount_paid=Decimal("0"), status="sent",
    )
    second = Bill(
        id="B-2", meter_account_id="M-1", bill_date=datetime(2026, 2, 1),
        amount_brought_forward=Decimal("80"), water_charges=Decimal("30"),
        total_amount=Decimal("110"), outstanding_due=Decimal("110"),
        amount_paid=Decimal("0"), status="sent",
    )
    session.add(meter)
    session.flush()
    session.add_all((payment, first, second))
    session.commit()
    yield SimpleNamespace(
        service=mod.SettlementService, conflict=mod.LedgerConflict,
        session=session, entry=ledger_models.SettlementEntry,
        reversal=ledger_models.PaymentReversal,
        payment=payment, first=first, second=second,
        Bill=Bill, MeterAccount=MeterAccount, Payment=Payment,
        legacy=PaymentAllocation, status=PaymentStatus,
    )
    session.remove()
    engine.dispose()
    if pg_schema:
        with admin_engine.begin() as connection:
            connection.execute(text(f"DROP SCHEMA {pg_schema} CASCADE"))
        admin_engine.dispose()


def post(l, amount="10.25", bill="B-1", key="waterbill-request-0001"):
    return l.service.apply("P-1", bill, amount, operation_key=key, actor_id="verified-service")


def reverse(l, key="waterbill-reversal-0001", reason="Gateway reversal confirmed"):
    return l.service.reverse_payment("P-1", operation_key=key,
                                     actor_id="verified-service", reason=reason)


def test_partial_credit_rolls_forward_without_mutating_original_invoices(ledger):
    l = ledger
    result = post(l)
    assert not result["duplicate"]
    assert result["entry"].id
    assert l.first.amount_paid == Decimal("10.25")
    assert l.first.outstanding_due == Decimal("69.75")
    assert l.second.outstanding_due == Decimal("99.75")
    assert l.second.total_amount == Decimal("110")
    assert l.second.amount_brought_forward == Decimal("80")
    assert l.first.status == "partial"


def test_charges_can_be_paid_once_across_billing_periods(ledger):
    l = ledger
    post(l, "80.00")
    assert l.first.outstanding_due == Decimal("0")
    assert l.second.outstanding_due == Decimal("30")
    assert l.first.status == "paid"
    post(l, "30.00", bill="B-2", key="waterbill-request-0002")
    assert l.second.outstanding_due == Decimal("0")
    assert l.second.amount_paid == Decimal("30.00")
    assert l.second.status == "paid"


def test_exact_idempotent_request_and_conflicting_key_reuse(ledger):
    l = ledger
    first = post(l)
    replay = post(l)
    assert replay["duplicate"] and replay["entry"].id == first["entry"].id
    assert l.session.query(l.entry).count() == 1
    with pytest.raises(l.conflict, match="Idempotency key reused"):
        post(l, "9.00")
    assert l.first.amount_paid == Decimal("10.25")


def test_payment_cannot_fund_two_invoices_beyond_its_balance(ledger):
    l = ledger
    l.payment.amount = Decimal("90")
    l.session.commit()
    post(l, "80")
    with pytest.raises(l.conflict, match="unallocated funds"):
        post(l, "11", bill="B-2", key="waterbill-request-0002")
    assert l.session.query(l.entry).count() == 1
    assert l.second.outstanding_due == Decimal("30")


def test_repeated_brought_forward_cannot_be_credited_as_new_debt(ledger):
    l = ledger
    with pytest.raises(l.conflict, match="unpaid new charges"):
        post(l, "31", bill="B-2")
    assert l.session.query(l.entry).count() == 0
    assert l.second.outstanding_due == Decimal("110")


@pytest.mark.parametrize("value", ["1000", "0", "-1", "0.003", "NaN", 1.25])
def test_bad_amount_rejected_without_ledger_mutation(ledger, value):
    l = ledger
    with pytest.raises(ValueError):
        post(l, value)
    assert l.session.query(l.entry).count() == 0


def test_cross_meter_settlement_blocked(ledger):
    l = ledger
    l.session.add(l.MeterAccount(id="M-2", customer_id="C-2"))
    l.session.flush()
    l.session.add(l.Bill(id="B-3", meter_account_id="M-2", bill_date=datetime(2026, 1, 1),
                         amount_brought_forward=0, water_charges=50, total_amount=50,
                         amount_paid=0, outstanding_due=50, status="sent"))
    l.session.commit()
    with pytest.raises(l.conflict, match="not part of"):
        post(l, bill="B-3")
    assert l.session.query(l.entry).count() == 0


def test_payment_customer_mismatch_rejected(ledger):
    l = ledger
    l.payment.customer_id = "C-2"
    l.session.commit()
    with pytest.raises(l.conflict, match="association changed"):
        post(l)


@pytest.mark.parametrize("bad_state", ["legacy-paid", "prior-opening", "balance-out-of-sync", "statement-mismatch"])
def test_unverifiable_legacy_balances_blocked(ledger, bad_state):
    l = ledger
    if bad_state == "legacy-paid":
        l.first.amount_paid = Decimal("1")
    elif bad_state == "prior-opening":
        l.first.amount_brought_forward = Decimal("1")
        l.first.total_amount = Decimal("81")
    elif bad_state == "balance-out-of-sync":
        l.second.outstanding_due = Decimal("109")
    else:
        l.second.total_amount = Decimal("999")
    l.session.commit()
    with pytest.raises(l.conflict):
        post(l)
    assert l.session.query(l.entry).count() == 0


def test_legacy_payment_allocations_are_not_silently_duplicated(ledger):
    l = ledger
    l.session.add(l.legacy(id="OLD", bill_id="B-1"))
    l.session.commit()
    with pytest.raises(l.conflict, match="Legacy payment allocations"):
        post(l)
    assert l.session.query(l.entry).count() == 0


def test_reversal_preserves_history_and_reopens_both_bills(ledger):
    l = ledger
    first = post(l, "80")
    second = post(l, "30", bill="B-2", key="waterbill-request-0002")
    result = reverse(l)
    assert result["reversed_entries"] == 2 and not result["duplicate"]
    assert l.payment.status == l.status.REVERSED
    assert l.session.query(l.entry).count() == 4
    assert l.session.query(l.reversal).count() == 1
    original = {first["entry"].id, second["entry"].id}
    counter = l.session.query(l.entry).filter_by(entry_type="reverse").all()
    assert {line.reverses_entry_id for line in counter} == original
    assert l.first.amount_paid == l.second.amount_paid == Decimal("0")
    assert l.first.outstanding_due == Decimal("80")
    assert l.second.outstanding_due == Decimal("110")
    assert l.second.amount_brought_forward == Decimal("80")
    assert reverse(l)["duplicate"]
    assert l.session.query(l.entry).count() == 4
    with pytest.raises(l.conflict, match="already been recorded"):
        reverse(l, key="different-reverse-request")
    with pytest.raises(l.conflict, match="Only verified"):
        post(l, "1", key="waterbill-request-0003")


def test_reversal_of_unallocated_payment_is_still_audited(ledger):
    l = ledger
    result = reverse(l)
    assert result["reversed_entries"] == 0
    assert l.payment.status == l.status.REVERSED
    assert l.session.query(l.entry).count() == 0
    assert l.session.query(l.reversal).count() == 1


def test_cannot_reverse_unverified_payment(ledger):
    l = ledger
    l.payment.status = l.status.PENDING
    l.session.commit()
    with pytest.raises(l.conflict, match="Only completed"):
        reverse(l)
    assert l.session.query(l.reversal).count() == 0


def test_reversal_reason_and_key_are_mandatory(ledger):
    l = ledger
    with pytest.raises(ValueError):
        reverse(l, reason="x")
    with pytest.raises(ValueError):
        reverse(l, key="short")
    assert l.session.query(l.reversal).count() == 0


def test_database_uniqueness_and_check_constraints_actually_enforced(ledger):
    l = ledger
    original = post(l)
    duplicate = l.entry(payment_id="P-1", bill_id="B-1", entry_type="apply",
                        amount=Decimal("1"), operation_key="waterbill-request-0001",
                        reverses_entry_id=None, actor_id="verified-service")
    l.session.add(duplicate)
    with pytest.raises(Exception, match="(?i)(unique|duplicate)"):
        l.session.commit()
    l.session.rollback()
    illegal = l.entry(payment_id="P-1", bill_id="B-1", entry_type="reverse",
                      amount=Decimal("1"), operation_key="waterbill-request-bad0",
                      reverses_entry_id=None, actor_id="verified-service")
    l.session.add(illegal)
    with pytest.raises(Exception, match="(?i)(check|violates)"):
        l.session.commit()
    l.session.rollback()
    assert original["entry"].id
    assert l.session.query(l.entry).count() == 1


def test_history_returns_applied_and_reversal_evidence(ledger):
    l = ledger
    post(l)
    reverse(l)
    history = l.service.history("P-1")
    assert {entry.entry_type for entry in history} == {"apply", "reverse"}
    with pytest.raises(Exception, match="Payment not found"):
        l.service.history("P-NOT-FOUND")


def test_old_direct_bill_link_blocks_duplicate_posting(ledger):
    l = ledger
    l.payment.bill_id = "B-1"
    l.session.commit()
    with pytest.raises(l.conflict, match="Legacy direct bill-payment links"):
        post(l)
    assert l.session.query(l.entry).count() == 0


@pytest.mark.skipif(not os.getenv("WATERBILL_TEST_DATABASE_URL"),
                    reason="PostgreSQL row-lock test requires isolated CI database")
def test_postgres_concurrent_credit_attempts_cannot_spend_twice(ledger):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    l = ledger
    barrier = Barrier(2)

    def attempt(key):
        barrier.wait(timeout=12)
        try:
            l.service.apply("P-1", "B-1", "80.00", operation_key=key,
                            actor_id="verified-service")
            return "committed"
        except l.conflict:
            return "blocked"
        finally:
            l.session.remove()

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(attempt, "concurrent-request-one")
        b = pool.submit(attempt, "concurrent-request-two")
        outcomes = [a.result(timeout=20), b.result(timeout=20)]
    assert sorted(outcomes) == ["blocked", "committed"]
    l.session.expire_all()
    assert l.session.query(l.entry).count() == 1
    assert l.session.get(l.Bill, "B-1").outstanding_due == Decimal("0")
