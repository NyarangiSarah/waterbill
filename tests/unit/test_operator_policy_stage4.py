"""Stage 4 adversarial identity tests; no Flask or live database required."""
import base64
import hashlib
import hmac
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from modules.utils.operator_policy import (
    AUDIENCE, ISSUER, OperatorAuthError,
    issue_staging_token, verify_staging_token, parse_operator_bearer,
    financial_action_for_endpoint, validate_operator_user,
)

SECRET = "A95staging-operator-key-different-from-your-prod-4x4qQ0z!"
NOW = 1800000000


def sign_payload(payload):
    """Privileged attacker fixture: valid HMAC with invalid claims."""
    body = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    unsigned = "wbop1." + body
    sig = hmac.new(SECRET.encode(), unsigned.encode(), hashlib.sha256).digest()
    return unsigned + "." + base64.urlsafe_b64encode(sig).decode().rstrip("=")


def issue(now=NOW, **extra):
    return issue_staging_token("operator-123", SECRET, now=now, **extra)


def claim_data(**overrides):
    data = {
        "sub": "operator-123", "aud": AUDIENCE, "iss": ISSUER,
        "iat": NOW, "exp": NOW + 100, "nonce": "abcD0efghIJKlmnopqrs1234",
    }
    data.update(overrides)
    return json.dumps(data, separators=(",", ":")).encode()


def user(*, id="operator-123", active=True, verified=True, password_reset=False,
         permissions=None, **flags):
    props = {"accounts_module": True, "pay_allocations": True,
             "create_allocations": True, "all_branches_data": True}
    props.update(flags)
    return SimpleNamespace(
        id=id, user_verified=verified,
        active_inactive_status=None if active else "yes",
        has_reset_password=password_reset,
        permissions=permissions if permissions is not None else SimpleNamespace(**props),
    )


def test_signed_individual_token_grants_identity_but_no_roles():
    token = issue()
    assert token.startswith("wbop1.")
    assert verify_staging_token(token, SECRET, now=NOW) == "operator-123"
    assert "operator-123" not in token
    assert verify_staging_token(parse_operator_bearer("Bearer " + token), SECRET,
                                now=NOW) == "operator-123"


def test_token_reissue_nonce_changes_even_with_same_time_and_operator():
    assert issue() != issue()


@pytest.mark.parametrize("token", [None, "", "x", "wbop1.a.b", "wbop2.a.b",
                                  "wbop1.a.b.c", "wbop1...", "wbop1.@@.abc",
                                  "wbop1.a.a=", "a" * 2100])
def test_token_malformed_or_missing_rejected(token):
    with pytest.raises(OperatorAuthError):
        verify_staging_token(token, SECRET, now=NOW)


def test_signed_content_mutations_and_wrong_key_are_rejected():
    token = issue()
    p, data, mac = token.split(".")
    with pytest.raises(OperatorAuthError):
        verify_staging_token(f"{p}.{data[:-1]}{'A' if data[-1] != 'A' else 'B'}.{mac}", SECRET, now=NOW)
    with pytest.raises(OperatorAuthError):
        verify_staging_token(token, SECRET + "x", now=NOW)
    with pytest.raises(OperatorAuthError):
        verify_staging_token(f"{p}.{data}.{mac[:-1]}{'A' if mac[-1] != 'A' else 'B'}", SECRET, now=NOW)


@pytest.mark.parametrize("secret", [None, "", "x" * 40, "REPLACE_" + "x" * 60,
                                     "CHANGE_ME" + "x" * 50, "ShortIsBad"])
def test_missing_placeholder_or_weak_key_fails_closed(secret):
    with pytest.raises(OperatorAuthError):
        verify_staging_token(issue(), secret, now=NOW)


@pytest.mark.parametrize("modified", [
    {"aud": "other-audience"}, {"iss": "outside-service"},
    {"sub": ""}, {"sub": "hello world"}, {"sub": "x" * 61},
    {"nonce": "short"}, {"iat": True}, {"exp": False},
    {"iat": NOW + 100}, {"iat": NOW - 500},
    {"exp": NOW}, {"exp": NOW - 1}, {"exp": NOW + 600},
    {"exp": "1800000100"}, {"iat": 1800000000.5},
    {"scopes": ["super_admin"]},
])
def test_even_correctly_signed_unauthorized_claims_are_rejected(modified):
    with pytest.raises(OperatorAuthError):
        verify_staging_token(sign_payload(claim_data(**modified)), SECRET, now=NOW)


def test_duplicates_in_signed_json_are_rejected_not_last_claim_wins():
    raw = (b'{"aud":"' + AUDIENCE.encode() + b'","aud":"' + AUDIENCE.encode()
           + b'","iss":"' + ISSUER.encode()
           + b'","sub":"operator-123","iat":1800000000,"exp":1800000080,'
           + b'"nonce":"abcD0efghIJKlmnopqrs1234"}')
    with pytest.raises(OperatorAuthError):
        verify_staging_token(sign_payload(raw), SECRET, now=NOW)


def test_clock_skew_and_short_lifetime():
    with pytest.raises(OperatorAuthError):
        verify_staging_token(issue(), SECRET, now=NOW + 300)
    assert verify_staging_token(issue(), SECRET, now=NOW + 179) == "operator-123"
    assert verify_staging_token(issue_staging_token("operator-123", SECRET, now=NOW + 10),
                                SECRET, now=NOW) == "operator-123"


@pytest.mark.parametrize("ttl", [0, -1, 301, True, 20.1])
def test_token_ttl_cannot_exceed_five_minutes(ttl):
    with pytest.raises(ValueError):
        issue(now=NOW, ttl=ttl)


@pytest.mark.parametrize("header", [None, "", "Basic abc", "Bearer ",
                                    "Bearer x y", "Bearer abc ",
                                    "Bearer abc\n", "Bearer\tabc"])
def test_operator_bearer_is_strict(header):
    with pytest.raises(OperatorAuthError):
        parse_operator_bearer(header)


@pytest.mark.parametrize("endpoint, expected", [
    ("mobile_payment_bp.allocate_payment", "allocate_payment"),
    ("mobile_payment_bp.apply_bill_settlement", "apply_settlement"),
])
def test_allowlisted_staging_payment_operations(endpoint, expected):
    assert financial_action_for_endpoint(endpoint) == expected


@pytest.mark.parametrize("endpoint", [None, "mobile_payment_bp.create_payment",
                                      "mobile_payment_bp.reverse_recorded_payment",
                                      "mobile_payment_bp.update_payment_status",
                                      "mobile_payment_bp.delete_payment",
                                      "mobile_customer_bp.create_customer",
                                      "mobile_meter_reading_bp.create_meter_reading",
                                      "app_views.login", "anything.unknown"])
def test_unreviewed_endpoint_never_accepts_a_valid_operator_token(endpoint):
    with pytest.raises(OperatorAuthError):
        financial_action_for_endpoint(endpoint)


@pytest.mark.parametrize("action", ["allocate_payment", "apply_settlement"])
def test_verified_active_cross_branch_payment_officer_authorized(action):
    assert validate_operator_user(user(), "operator-123", action) == "operator-123"


@pytest.mark.parametrize("kwargs", [
    {"id": "different"}, {"active": False}, {"verified": False},
    {"password_reset": True}, {"all_branches_data": False},
    {"all_branches_data": None}, {"accounts_module": False},
    {"accounts_module": None}, {"pay_allocations": False},
])
def test_operator_is_verified_against_current_account_and_permissions(kwargs):
    # All test flags are used for the settlement privilege.
    with pytest.raises(OperatorAuthError):
        validate_operator_user(user(**kwargs), "operator-123", "apply_settlement")


def test_allocating_and_settling_require_different_permissions():
    can_allocate = user(pay_allocations=False, create_allocations=True)
    assert validate_operator_user(can_allocate, "operator-123", "allocate_payment")
    with pytest.raises(OperatorAuthError):
        validate_operator_user(can_allocate, "operator-123", "apply_settlement")
    can_settle = user(pay_allocations=True, create_allocations=False)
    assert validate_operator_user(can_settle, "operator-123", "apply_settlement")
    with pytest.raises(OperatorAuthError):
        validate_operator_user(can_settle, "operator-123", "allocate_payment")


def test_wrong_user_or_missing_permission_record_cannot_bypass_policy():
    for denied in (None, object(), SimpleNamespace(id="operator-123"),
                   user(permissions=SimpleNamespace())):
        with pytest.raises(OperatorAuthError):
            validate_operator_user(denied, "operator-123", "apply_settlement")


def test_no_role_claim_or_shared_actor_fallback_is_used_by_payment_route():
    source = (Path(__file__).resolve().parents[2] / "views/api2/payment.py").read_text()
    assert 'operator_id = getattr(g, "operator_id", None)' in source
    assert 'return current_app.config.get("MOBILE_SERVICE_ACTOR"' not in source
    main_app = (Path(__file__).resolve().parents[2] / "app.py").read_text()
    assert "verify_staging_token(" in main_app
    assert "validate_operator_user(operator, operator_id, action)" in main_app
    assert "financial_action_for_endpoint(request.endpoint)" in main_app
