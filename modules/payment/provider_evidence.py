"""Untrusted M-Pesa C2B notices and *candidate-only* reconciliation.

Safaricom Daraja's Transaction Status API is asynchronous. A C2B webhook,
client-supplied receipt or locally supplied status JSON is not independently
verified payment evidence. Nothing in this module changes a Payment's status
or creates financial ledger entries. A production adapter must initiate and
correlate the API request with authenticated provider responses *and* the
merchant's bank/provider settlement ledger before funds are credited.

Official API background:
https://developer.safaricom.co.ke/apis/TransactionStatus
https://developer.safaricom.co.ke/apis/CustomerToBusiness
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re
from typing import Any, Mapping


class EvidenceError(ValueError):
    """Invalid or contradictory payment evidence; avoid logging PII."""


RECEIPT = re.compile(r"[A-Za-z0-9]{8,25}\Z", re.ASCII)
SHORTCODE = re.compile(r"[0-9]{5,9}\Z", re.ASCII)
PHONE = re.compile(r"254[17][0-9]{8}\Z", re.ASCII)
REFERENCE = re.compile(r"[A-Za-z0-9._/-]{1,50}\Z", re.ASCII)


def _money(value: Any) -> Decimal:
    if isinstance(value, (float, bool)) or value is None:
        raise EvidenceError("Invalid amount")
    if not isinstance(value, (Decimal, str, int)):
        raise EvidenceError("Invalid amount")
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise EvidenceError("Invalid amount") from None
    if (not amount.is_finite() or amount <= 0 or amount.as_tuple().exponent < -2
            or amount > Decimal("99999999.99")):
        raise EvidenceError("Invalid amount")
    return amount.quantize(Decimal(".01"))


def _str_field(record: Mapping, name: str, pattern: re.Pattern) -> str:
    value = record.get(name)
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise EvidenceError("Invalid " + name)
    return value


@dataclass(frozen=True)
class C2BObservation:
    """Unverified callback data; this does NOT attest money was received."""
    receipt: str
    amount: Decimal
    shortcode: str
    phone: str
    account_reference: str
    timestamp: datetime


@dataclass(frozen=True)
class CandidateMatch:
    # No public API turns this into an independently verified settlement.
    candidate: bool
    issues: tuple[str, ...]
    financial_posting_permitted: bool = False


def parse_c2b_observation(payload: Mapping, *, merchant_shortcode: str) -> C2BObservation:
    """Validate an untrusted callback's shape and declared merchant/paybill.

    Never accept additional provider/HTTP fields as authentication evidence.
    The callback timestamp is parsed but is NOT a trusted receipt time.
    """
    if not isinstance(payload, Mapping):
        raise EvidenceError("C2B notice must be an object")
    if not isinstance(merchant_shortcode, str) or not SHORTCODE.fullmatch(merchant_shortcode):
        raise EvidenceError("Merchant shortcode not configured")
    receipt = _str_field(payload, "TransID", RECEIPT)
    shortcode = _str_field(payload, "BusinessShortCode", SHORTCODE)
    if shortcode != merchant_shortcode:
        raise EvidenceError("Unexpected merchant shortcode")
    phone = _str_field(payload, "MSISDN", PHONE)
    reference = _str_field(payload, "BillRefNumber", REFERENCE)
    when = _str_field(payload, "TransTime", re.compile(r"[0-9]{14}\Z", re.ASCII))
    try:
        received = datetime.strptime(when, "%Y%m%d%H%M%S")
    except ValueError:
        raise EvidenceError("Invalid transaction timestamp") from None
    amount = _money(payload.get("TransAmount"))
    return C2BObservation(receipt, amount, shortcode, phone, reference, received)


def compare_observation_to_candidate(
    observation: C2BObservation,
    *, receipt: str, amount: Any, merchant_shortcode: str,
    phone: str, account_reference: str, status: str,
) -> CandidateMatch:
    """Independent data comparison, NOT trusted attestation.

    A forged callback and an equally forged status response could satisfy all
    comparisons: therefore even a clean match may NEVER post a payment. The
    authenticated asynchronous provider request/callback chain, event replay
    store, refunds and actual bank settlement still need implementation.
    """
    issues = []
    if status != "completed":
        issues.append("provider_status_not_completed")
    if receipt != observation.receipt:
        issues.append("receipt_mismatch")
    try:
        parsed_amount = _money(amount)
    except EvidenceError:
        parsed_amount = None
    if parsed_amount != observation.amount:
        issues.append("amount_mismatch")
    if merchant_shortcode != observation.shortcode:
        issues.append("merchant_mismatch")
    if phone != observation.phone:
        issues.append("phone_mismatch")
    if account_reference != observation.account_reference:
        issues.append("account_reference_mismatch")
    return CandidateMatch(not issues, tuple(issues), financial_posting_permitted=False)
