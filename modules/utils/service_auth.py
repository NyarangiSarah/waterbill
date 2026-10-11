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
