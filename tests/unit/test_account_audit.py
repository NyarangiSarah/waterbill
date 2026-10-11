"""Forensic account-audit fixtures; no payment gateways or live DB needed."""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace as N

import pytest

from modules.payment.account_audit import audit_account


def account():
    bills = [
        N(id="B1", meter_account_id="M1", bill_date=datetime(2026, 1, 1),
          amount_brought_forward=Decimal("0.00"), water_charges=Decimal("80.00"),
          total_amount=Decimal("80.00"), amount_paid=Decimal("20.00"),
          outstanding_due=Decimal("60.00")),
        N(id="B2", meter_account_id="M1", bill_date=datetime(2026, 2, 1),
          amount_brought_forward=Decimal("80.00"), water_charges=Decimal("30.00"),
          total_amount=Decimal("110.00"), amount_paid=Decimal("0.00"),
          outstanding_due=Decimal("90.00")),
    ]
    payments = [N(id="P1", customer_id="C1", meter_account_id="M1", bill_id=None,
                  status="completed", amount=Decimal("20.00"))]
    entries = [N(id="E1", payment_id="P1", bill_id="B1", entry_type="apply",
                 amount=Decimal("20.00"), reverses_entry_id=None,
                 operation_key="test-payment-000001")]
    return dict(meter_id="M1", customer_id="C1", bills=bills, payments=payments,
                entries=entries, reversal_events=[], legacy_allocations=[])


def audit(data):
    return audit_account(**data)


def test_happy_path_audits_both_bills_and_returns_redacted_totals():
    report = audit(account())
    assert report.ok and not report.issue_codes
    assert report.as_dict()["totals"] == {
        "new_charges": "110.00", "net_credits": "20.00", "account_outstanding": "90.00"}
    assert "C1" not in str(report.as_dict())
    assert "M1" not in str(report.as_dict())


def test_dictionary_input_matches_object_input():
    data = account()
    data["bills"] = [vars(b) for b in data["bills"]]
    data["payments"] = [vars(p) for p in data["payments"]]
    data["entries"] = [vars(e) for e in data["entries"]]
    assert audit(data).ok


@pytest.mark.parametrize("modification,issue", [
    (lambda a: a["bills"].clear(), "NO_BILLS"),
    (lambda a: a["bills"].append(deepcopy(a["bills"][0])), "DUPLICATE_BILL_IDS"),
    (lambda a: setattr(a["bills"][0], "meter_account_id", "M2"), "FOREIGN_METER_BILL"),
    (lambda a: setattr(a["payments"][0], "meter_account_id", "M2"), "FOREIGN_METER_PAYMENT"),
    (lambda a: setattr(a["payments"][0], "customer_id", "C2"), "PAYMENT_CUSTOMER_MISMATCH"),
    (lambda a: setattr(a["payments"][0], "bill_id", "B1"), "LEGACY_DIRECT_PAYMENT_LINK"),
    (lambda a: a["legacy_allocations"].append(N(id="L1", bill_id="B1")), "LEGACY_ALLOCATION_EVIDENCE"),
    (lambda a: setattr(a["entries"][0], "payment_id", "MISSING"), "MISSING_PAYMENT_FOR_ENTRY"),
    (lambda a: setattr(a["entries"][0], "bill_id", "B2-FOREIGN"), "ENTRY_TO_FOREIGN_BILL"),
    (lambda a: setattr(a["entries"][0], "amount", Decimal("-1")), "BROKEN_SETTLEMENT_JOURNAL"),
    (lambda a: a["entries"].append(deepcopy(a["entries"][0])), "DUPLICATE_OPERATION_KEYS"),
    (lambda a: setattr(a["payments"][0], "amount", "broken"), "INVALID_PAYMENT_AMOUNT"),
    (lambda a: setattr(a["payments"][0], "amount", Decimal("1")), "PAYMENT_OVERALLOCATED"),
    (lambda a: setattr(a["payments"][0], "status", "pending"), "UNVERIFIED_PAYMENT_HAS_CREDITS"),
    (lambda a: setattr(a["bills"][1], "outstanding_due", Decimal("91")), "ACCOUNT_BALANCES_INCONSISTENT"),
    (lambda a: a["reversal_events"].append(N(id="R1", payment_id="NOT-FOUND", operation_key="reverse-operation-01")), "ORPHAN_REVERSAL_EVENT"),
    (lambda a: setattr(a["payments"][0], "status", "reversed"), "PAYMENT_REVERSAL_STATUS_MISMATCH"),
])
def test_adversarial_records_flag_correct_issue(modification, issue):
    data = account()
    modification(data)
    report = audit(data)
    assert not report.ok, issue
    assert issue in report.issue_codes


def test_full_reversal_preserves_invoice_history_and_reports_zero_credits():
    data = account()
    data["payments"][0].status = "reversed"
    data["entries"].append(N(id="E2", payment_id="P1", bill_id="B1",
                             entry_type="reverse", amount=Decimal("20"),
                             reverses_entry_id="E1", operation_key="reversal-00000001"))
    data["reversal_events"].append(N(id="R1", payment_id="P1",
                                     operation_key="reverse-payment-00001"))
    data["bills"][0].amount_paid = Decimal("0")
    data["bills"][0].outstanding_due = Decimal("80")
    data["bills"][1].outstanding_due = Decimal("110")
    result = audit(data)
    assert result.ok and result.net_credits == "0.00"
    assert result.account_outstanding == "110.00"


def test_reversal_entry_without_event_fails_closed():
    data = account()
    data["entries"].append(N(id="E2", payment_id="P1", bill_id="B1",
                             entry_type="reverse", amount=Decimal("20"),
                             reverses_entry_id="E1", operation_key="reversal-00000001"))
    result = audit(data)
    assert "REVERSE_ENTRY_MISSING_EVENT" in result.issue_codes


def test_reversal_event_without_status_update_is_flagged():
    data = account()
    data["reversal_events"] = [N(id="R1", payment_id="P1", operation_key="reverse-payment-00001")]
    assert "PAYMENT_REVERSAL_STATUS_MISMATCH" in audit(data).issue_codes


def test_unknown_ledger_entry_type_is_not_silently_counted():
    data = account()
    data["entries"][0].entry_type = "rebate"
    assert "BROKEN_SETTLEMENT_JOURNAL" in audit(data).issue_codes
