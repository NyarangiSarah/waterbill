"""Restrict post-login redirects to local absolute paths.

A malicious `?next=https://...` or protocol-relative `//...` must not be
honored after a user authenticates. No external site may receive an authenticated
user via the login route's next parameter.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit, unquote

ENCODED_SEPARATOR = re.compile(r'%(?:2f|5c|00|0d|0a|25)', re.IGNORECASE)


def safe_login_next(candidate: str | None) -> str | None:
    """Return a safe same-origin absolute path or None (dashboard fallback)."""
    if not isinstance(candidate, str) or not candidate.startswith('/') or len(candidate) > 512:
        return None
    if (candidate.startswith('//') or '\\' in candidate or ENCODED_SEPARATOR.search(candidate)
            or any(ord(char) < 32 or ord(char) == 127 for char in candidate)):
        return None
    try:
        parts = urlsplit(candidate)
        decoded = unquote(candidate, errors='strict')
    except (ValueError, UnicodeError):
        return None
    if (parts.scheme or parts.netloc or not parts.path.startswith('/') or
            decoded.startswith('//') or '\\' in decoded):
        return None
    return candidate
