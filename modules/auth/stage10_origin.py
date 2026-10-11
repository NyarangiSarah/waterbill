"""Stage 10: exact configured HTTPS origin for privileged staging JSON POSTs."""
from __future__ import annotations

import hmac
from urllib.parse import urlsplit


def trusted_staging_origin(configured: str | None, origin: str | None,
                           host_url: str | None, is_secure: bool) -> bool:
    """Reject Host-header rewriting, DNS rebinding and reverse-proxy mistakes."""
    if not is_secure or not isinstance(configured, str) or not isinstance(origin, str):
        return False
    if len(configured) > 253 or len(origin) > 253 or not isinstance(host_url, str):
        return False
    try:
        parts = urlsplit(configured)
        if (parts.scheme != 'https' or not parts.hostname or parts.username or
                parts.password or parts.path or parts.query or parts.fragment or
                any(ord(c) < 33 or ord(c) > 126 for c in configured)):
            return False
        # host_url is derived by the server/framework from a verified Host
        # (never X-Forwarded-Host blindly). The exact configured origin is
        # trusted, while the request headers alone are not.
        return hmac.compare_digest(configured, origin) and hmac.compare_digest(
            configured, host_url.rstrip('/'))
    except (ValueError, TypeError):
        return False
