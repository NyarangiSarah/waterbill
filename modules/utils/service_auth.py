"""Temporary server-to-server access gate for legacy mobile API routes.

Do not distribute this shared token in an end-user mobile application. Replace
with scoped, per-user authentication before exposing these APIs publicly.
"""
from __future__ import annotations

import hmac


def valid_service_bearer(authorization: str | None, configured_token: str | None) -> bool:
    """Fail closed when unconfigured; avoid timing-dependent token comparison."""
    if (not configured_token or len(configured_token) < 32
            or configured_token.startswith(("REPLACE_", "CHANGE_ME"))):
        return False
    if not isinstance(authorization, str):
        return False
    scheme, separator, value = authorization.partition(" ")
    if scheme.lower() != "bearer" or not separator or not value:
        return False
    if value.strip() != value or any(char.isspace() for char in value):
        return False
    return hmac.compare_digest(configured_token, value)


def mobile_write_block_reason(
    *, deployment: str, blueprint: str | None, method: str,
    staging_payment_enabled: bool,
) -> str | None:
    """Return a fail-closed explanation for *legacy* mutable API requests.

    A bearer token only identifies one backend integration, not the operator or
    customer. Until individual identities and per-record authorization exist,
    *all* legacy mobile writes are disabled in production. Payment changes,
    including allocations and status transitions, additionally require an
    explicit opt-in in non-production environments.
    """
    managed = {
        "mobile_customer_bp", "mobile_vending_bp",
        "mobile_meter_reading_bp", "mobile_payment_bp",
    }
    if blueprint not in managed or method.upper() in {"GET", "HEAD", "OPTIONS"}:
        return None
    if deployment.lower() == "production":
        return "Legacy mobile writes require operator authentication and RBAC"
    if blueprint == "mobile_payment_bp" and not staging_payment_enabled:
        return "Payment operations disabled pending verified provider integration"
    return None
