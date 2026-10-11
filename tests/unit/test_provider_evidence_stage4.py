"""Provider callback mismatch cases never create an invented verified receipt."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from modules.payment.provider_evidence import (
    CandidateMatch, EvidenceError, parse_c2b_observation,
    compare_observation_to_candidate,
)

ROOT = Path(__file__).resolve().parents[2]
NOTICE = {
    "TransID": "NMG123ABC2", "TransTime": "20261010111111",
    "BusinessShortCode": "600000", "MSISDN": "254712345678",
    "BillRefNumber": "WB-10001", "TransAmount": "140.20",
}
CANDIDATE = {
    "receipt": "NMG123ABC2", "amount": "140.20",
    "merchant_shortcode": "600000", "phone": "254712345678",
    "account_reference": "WB-10001", "status": "completed",
}


def test_parse_untrusted_provider_notice_never_confirms_payment():
    item = parse_c2b_observation(NOTICE, merchant_shortcode="600000")
    assert item.receipt == "NMG123ABC2"
    assert str(item.amount) == "140.20"
    assert not hasattr(item, "verified")
    assert item.timestamp.year == 2026


@pytest.mark.parametrize("change", [
    {"TransID": ""}, {"TransID": "bad<script>"}, {"TransID": None},
    {"BusinessShortCode": "999999"}, {"BusinessShortCode": "6000000"},
    {"TransTime": "20260230000000"}, {"TransTime": "abc"},
    {"MSISDN": "0712345678"}, {"MSISDN": "2547123456789"},
    {"BillRefNumber": ""}, {"BillRefNumber": "bad reference"},
    {"TransAmount": "-1"}, {"TransAmount": "0"},
    {"TransAmount": "1.001"}, {"TransAmount": "NaN"},
    {"TransAmount": "Infinity"}, {"TransAmount": "100000000000.01"},
    {"TransAmount": 0.5}, {"TransAmount": True},
])
def test_notice_validation_rejects_malformed_fields(change):
    with pytest.raises(EvidenceError):
        parse_c2b_observation({**NOTICE, **change}, merchant_shortcode="600000")


@pytest.mark.parametrize("merchant", [None, "", "600000 ", "123", "600001"])
def test_callback_does_not_choose_paybill_from_untrusted_payload(merchant):
    with pytest.raises(EvidenceError):
        parse_c2b_observation(NOTICE, merchant_shortcode=merchant)


def test_perfectly_matching_untrusted_files_are_not_provider_verification():
    observation = parse_c2b_observation(NOTICE, merchant_shortcode="600000")
    result = compare_observation_to_candidate(observation, **CANDIDATE)
    assert isinstance(result, CandidateMatch)
    assert result.candidate and result.issues == ()
    assert result.financial_posting_permitted is False


@pytest.mark.parametrize("change, expected", [
    ({"receipt": "OTHER9991"}, "receipt_mismatch"),
    ({"amount": "140.21"}, "amount_mismatch"),
    ({"amount": "1000000000000"}, "amount_mismatch"),
    ({"merchant_shortcode": "600001"}, "merchant_mismatch"),
    ({"phone": "254700000001"}, "phone_mismatch"),
    ({"account_reference": "WB-10002"}, "account_reference_mismatch"),
    ({"status": "pending"}, "provider_status_not_completed"),
    ({"status": "failed"}, "provider_status_not_completed"),
    ({"status": 0}, "provider_status_not_completed"),
])
def test_callback_status_candidate_mismatches_trigger_review(change, expected):
    observation = parse_c2b_observation(NOTICE, merchant_shortcode="600000")
    result = compare_observation_to_candidate(observation, **{**CANDIDATE, **change})
    assert not result.candidate
    assert expected in result.issues
    assert not result.financial_posting_permitted


def test_multiple_disagreements_are_all_retained_without_leaking_identity():
    observation = parse_c2b_observation(NOTICE, merchant_shortcode="600000")
    result = compare_observation_to_candidate(observation, **{
        **CANDIDATE, "amount": "bad", "phone": "oops", "receipt": "wrong",
        "merchant_shortcode": "0", "status": "unknown",
    })
    assert len(result.issues) == 5
    assert "254712345678" not in repr(result.issues)


def test_offline_cli_reports_candidate_but_never_verified_or_posted(tmp_path):
    notice = tmp_path / "notice.json"
    notice.write_text(json.dumps(NOTICE))
    candidate = tmp_path / "candidate.json"
    candidate.write_text(json.dumps(CANDIDATE))
    result = subprocess.run([
        sys.executable, str(ROOT / "scripts/compare_mpesa_evidence.py"),
        "--notice", str(notice), "--candidate", str(candidate),
        "--shortcode", "600000",
    ], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    message = json.loads(result.stdout)
    assert message == {"candidate": True, "posting_permitted": False, "issues": []}
    assert "NMG123ABC2" not in result.stdout
    assert "254712345678" not in result.stdout


def test_cli_rejects_large_untrusted_input_and_hides_raw_contents(tmp_path):
    notice = tmp_path / "notice.json"
    notice.write_text("SECRET-DO-NOT-REPRINT" * 2000)
    candidate = tmp_path / "candidate.json"
    candidate.write_text(json.dumps(CANDIDATE))
    result = subprocess.run([
        sys.executable, str(ROOT / "scripts/compare_mpesa_evidence.py"),
        "--notice", str(notice), "--candidate", str(candidate),
        "--shortcode", "600000",
    ], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 2
    assert "SECRET" not in result.stdout
    assert not json.loads(result.stdout)["posting_permitted"]
