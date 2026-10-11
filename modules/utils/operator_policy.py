"""Stage 4: fail-closed *staging-only* individual operator authorization.

Financial mutations require the original confidential server bearer AND an
independently signed, short-lived individual operator token. Token possession
never grants a permission: each request reloads the verified user's current
permission and active status from the database.

The token envelope is an internal HMAC-SHA256 credential, not a Daraja token,
customer token or JWT. No HTTP minting endpoint exists. It is intentionally
DISABLED for production: a deployed identity provider, audited issuance and
replay controls must be installed and verified before release.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from dataclasses import dataclass
from typing import Any


class OperatorAuthError(ValueError):
    """Invalid identity or insufficient rights; never include private values."""


AUDIENCE = "waterbill-staging-financial-write"
ISSUER = "waterbill-internal-staging"
PREFIX = "wbop1"
MAX_TTL_SECONDS = 300
MAX_SKEW_SECONDS = 10
IDENTIFIER = re.compile(r"[a-zA-Z0-9_-]{1,60}\Z", re.ASCII)
NONCE = re.compile(r"[a-zA-Z0-9_-]{20,60}\Z", re.ASCII)
# Do not expand without a matching reviewed branch/customer authorization path.
STAGING_FINANCIAL_ACTIONS = {
    "mobile_payment_bp.allocate_payment": "allocate_payment",
    "mobile_payment_bp.apply_bill_settlement": "apply_settlement",
}
REQUIRED_PERMISSION_FLAGS = {
    "allocate_payment": ("accounts_module", "create_allocations", "all_branches_data"),
    "apply_settlement": ("accounts_module", "pay_allocations", "all_branches_data"),
}


def _b64_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64_decode(data: str) -> bytes:
    if not data or not re.fullmatch(r"[A-Za-z0-9_-]+", data, re.ASCII):
        raise OperatorAuthError("Invalid operator credential")
    try:
        result = base64.b64decode(data + "=" * (-len(data) % 4),
                                  altchars=b"-_", validate=True)
    except (ValueError, base64.binascii.Error):
        raise OperatorAuthError("Invalid operator credential") from None
    if _b64_encode(result) != data:
        raise OperatorAuthError("Invalid operator credential")
    return result


def _safe_key(secret: str | None) -> bytes:
    if (not isinstance(secret, str) or len(secret) < 40 or
            secret.startswith(("REPLACE_", "CHANGE_ME")) or
            len(set(secret)) < 12):
        raise OperatorAuthError("Operator authentication is not configured")
    return secret.encode("utf-8")


def _unique_json(pairs):
    output = {}
    for key, value in pairs:
        if key in output:
            raise OperatorAuthError("Invalid operator credential")
        output[key] = value
    return output


def _parse_body(payload: bytes, now: int) -> dict[str, Any]:
    try:
        claims = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_json)
    except (UnicodeError, ValueError, TypeError, json.JSONDecodeError):
        raise OperatorAuthError("Invalid operator credential") from None
    if not isinstance(claims, dict) or set(claims) != {
            "aud", "exp", "iat", "iss", "nonce", "sub"}:
        raise OperatorAuthError("Invalid operator credential")
    if claims["aud"] != AUDIENCE or claims["iss"] != ISSUER:
        raise OperatorAuthError("Invalid operator credential")
    if not isinstance(claims["sub"], str) or not IDENTIFIER.fullmatch(claims["sub"]):
        raise OperatorAuthError("Invalid operator credential")
    if not isinstance(claims["nonce"], str) or not NONCE.fullmatch(claims["nonce"]):
        raise OperatorAuthError("Invalid operator credential")
    iat, exp = claims["iat"], claims["exp"]
    if (type(iat) is not int or type(exp) is not int or
            exp <= iat or exp - iat > MAX_TTL_SECONDS or
            iat > now + MAX_SKEW_SECONDS or now >= exp or
            iat < now - MAX_TTL_SECONDS - MAX_SKEW_SECONDS):
        raise OperatorAuthError("Invalid or expired operator credential")
    return claims


def verify_staging_token(token: str | None, secret: str | None, *, now: int | None = None) -> str:
    """Verify signature and narrow claims; return ID only, never user rights."""
    key = _safe_key(secret)
    if not isinstance(token, str) or len(token) > 2048:
        raise OperatorAuthError("Invalid operator credential")
    components = token.split(".")
    if len(components) != 3 or components[0] != PREFIX:
        raise OperatorAuthError("Invalid operator credential")
    _, encoded_payload, encoded_signature = components
    payload, signature = _b64_decode(encoded_payload), _b64_decode(encoded_signature)
    if len(payload) > 512 or len(signature) != hashlib.sha256().digest_size:
        raise OperatorAuthError("Invalid operator credential")
    expected = hmac.new(key, (PREFIX + "." + encoded_payload).encode("ascii"),
                        hashlib.sha256).digest()
    if not hmac.compare_digest(signature, expected):
        raise OperatorAuthError("Invalid operator credential")
    if now is not None and type(now) is not int:
        raise ValueError("now must be an integer timestamp")
    claims = _parse_body(payload, int(time.time()) if now is None else now)
    return claims["sub"]


def issue_staging_token(operator_id: str, secret: str, *, now: int | None = None,
                        ttl: int = 180) -> str:
    """Only for a separately authenticated INTERNAL issuer; no minting route.

    An operator ID is not proof of operator identity. External callers must
    never be able to call this function with a freely selected operator ID.
    """
    _safe_key(secret)
    if not isinstance(operator_id, str) or not IDENTIFIER.fullmatch(operator_id):
        raise ValueError("Valid operator ID required")
    if type(ttl) is not int or ttl < 1 or ttl > MAX_TTL_SECONDS:
        raise ValueError("TTL must be between 1 and 300 seconds")
    if now is not None and type(now) is not int:
        raise ValueError("now must be an integer timestamp")
    issued_at = int(time.time()) if now is None else now
    claims = {
        "aud": AUDIENCE, "exp": issued_at + ttl, "iat": issued_at,
        "iss": ISSUER, "nonce": secrets.token_urlsafe(18), "sub": operator_id,
    }
    body = _b64_encode(json.dumps(claims, sort_keys=True, separators=(",", ":"),
                                  ensure_ascii=True).encode("utf-8"))
    data = PREFIX + "." + body
    digest = hmac.new(secret.encode("utf-8"), data.encode("ascii"), hashlib.sha256).digest()
    return data + "." + _b64_encode(digest)


def parse_operator_bearer(value: str | None) -> str:
    """A separate credential from the legacy X-service Authorization bearer."""
    if not isinstance(value, str):
        raise OperatorAuthError("Operator authentication required")
    scheme, separator, credential = value.partition(" ")
    if (scheme.lower() != "bearer" or not separator or not credential or
            credential.strip() != credential or any(c.isspace() for c in credential)):
        raise OperatorAuthError("Operator authentication required")
    return credential


def validate_operator_user(user: Any, subject: str, action: str) -> str:
    """Apply CURRENT database permissions; no trust in token-stated roles.

    Current customer/vending-point tables have no verified user-branch mapping.
    Therefore only explicitly cross-branch-authorized operators can mutate
    financial data. All branch-restricted operators are denied until a schema
    and a reviewed tenant-resource ownership check have been added.
    """
    required = REQUIRED_PERMISSION_FLAGS.get(action)
    if required is None:
        raise OperatorAuthError("Financial operation is disabled")
    if (user is None or getattr(user, "id", None) != subject or
            getattr(user, "user_verified", None) is not True or
            getattr(user, "active_inactive_status", "suspended") is not None or
            getattr(user, "has_reset_password", True) is not False):
        raise OperatorAuthError("Operator is inactive or unverified")
    permissions = getattr(user, "permissions", None)
    if permissions is None or any(getattr(permissions, flag, None) is not True
                                  for flag in required):
        raise OperatorAuthError("Operator lacks permission or resource scope")
    return subject


def financial_action_for_endpoint(endpoint: str | None) -> str:
    if not isinstance(endpoint, str) or endpoint not in STAGING_FINANCIAL_ACTIONS:
        raise OperatorAuthError("Financial operation is disabled")
    return STAGING_FINANCIAL_ACTIONS[endpoint]
