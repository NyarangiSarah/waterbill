"""Staging-only authorization for legacy mobile API reads (Stage 8).

A shared service bearer identifies a backend, not the person requesting data.
For customer/finance reads require an additional narrowly bound, short-lived
proof from a separate trusted issuer and CURRENT database permission checks.
No token issuer HTTP route is provided: issuance is disabled until an audited
operator login/integration is available. No branch-scoped listing is allowed
until a verified resource-to-branch mapping exists in the database.

This module is independent of Flask and ORM and can be regression-tested in
isolation. Production legacy reads are intentionally disabled.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from types import MappingProxyType
from typing import Any


class MobileReadDenied(ValueError):
    """Only generic, non-sensitive authorization errors should be exposed."""


AUDIENCE = 'waterbill-staging-mobile-read'
ISSUER = 'waterbill-trusted-internal-read-issuer'
PREFIX = 'wbr1'
MAX_AGE_SECONDS = 120
CLOCK_SKEW = 10
SUBJECT_RE = re.compile(r'[A-Za-z0-9_-]{1,60}\Z', re.ASCII)
NONCE_RE = re.compile(r'[A-Za-z0-9_-]{20,80}\Z', re.ASCII)
CANONICAL_B64 = re.compile(r'[A-Za-z0-9_-]+\Z', re.ASCII)

# Explicit inventory of **every** GET endpoint that exposes customer,
# finance, metering, or vending-point data. An unlisted endpoint is denied,
# including if someone adds a new Flask route but forgets to review this map.
# System-level and cross-branch permissions are both required because the
# application has no defensible branch/customer ownership relationship.
READ_ENDPOINT_FLAGS = MappingProxyType({
    'mobile_customer_bp.get_customers': ('accounts_module', 'all_branches_data', 'system_privileges'),
    'mobile_customer_bp.get_customer': ('accounts_module', 'all_branches_data', 'system_privileges'),
    'mobile_vending_bp.get_vending_points': ('accounts_module', 'all_branches_data', 'system_privileges'),
    'mobile_vending_bp.get_vending_point': ('accounts_module', 'all_branches_data', 'system_privileges'),
    'mobile_meter_reading_bp.get_meter_readings': ('accounts_module', 'all_branches_data', 'system_privileges'),
    'mobile_meter_reading_bp.get_bill_by_reading': ('accounts_module', 'all_branches_data', 'system_privileges'),
    'mobile_meter_reading_bp.get_customer_meter_accounts': ('accounts_module', 'all_branches_data', 'system_privileges'),
    'mobile_payment_bp.get_payments': ('accounts_module', 'all_branches_data', 'system_privileges'),
    'mobile_payment_bp.get_payment': ('accounts_module', 'all_branches_data', 'system_privileges'),
    'mobile_payment_bp.get_pending_payments': ('accounts_module', 'all_branches_data', 'system_privileges'),
    'mobile_payment_bp.payments_report': ('accounts_module', 'all_branches_data', 'system_privileges'),
    'mobile_payment_bp.payment_settlement_history': ('accounts_module', 'all_branches_data', 'system_privileges'),
})


def _key(secret: str | None) -> bytes:
    if (not isinstance(secret, str) or len(secret) < 40 or
            secret.startswith(('REPLACE_', 'CHANGE_ME')) or len(set(secret)) < 12):
        raise MobileReadDenied('Read authentication unavailable')
    return secret.encode('utf-8')


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode('ascii').rstrip('=')


def _b64decode(value: str) -> bytes:
    if not isinstance(value, str) or not CANONICAL_B64.fullmatch(value):
        raise MobileReadDenied('Invalid read authorization')
    try:
        decoded = base64.b64decode(value + '=' * (-len(value) % 4), altchars=b'-_', validate=True)
    except (ValueError, base64.binascii.Error):
        raise MobileReadDenied('Invalid read authorization') from None
    if _b64encode(decoded) != value:
        raise MobileReadDenied('Invalid read authorization')
    return decoded


def _no_duplicates(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise MobileReadDenied('Invalid read authorization')
        result[name] = value
    return result


def _request_fingerprint(endpoint: str, path: str, query: bytes) -> str:
    if endpoint not in READ_ENDPOINT_FLAGS:
        raise MobileReadDenied('Read endpoint not approved')
    if (not isinstance(path, str) or len(path) > 512 or
            not path.startswith('/api/mobile/') or '?' in path or '#' in path or
            any(ord(c) < 32 or ord(c) > 126 for c in path)):
        raise MobileReadDenied('Invalid read request')
    if not isinstance(query, bytes) or len(query) > 2048:
        raise MobileReadDenied('Invalid read request')
    body = (b'waterbill-read-v1\nGET\n' + endpoint.encode('ascii') + b'\n' +
            path.encode('ascii') + b'\n' + query)
    return hashlib.sha256(body).hexdigest()


def issue_read_token(subject: str, secret: str, *, endpoint: str, path: str,
                     query: bytes = b'', now: int | None = None, ttl: int = 90) -> str:
    """Internal issuer helper ONLY; caller must separately authenticate subject.

    Never expose this function as a public API or accept client-supplied IDs.
    This alone doesn't prove rights: every request reloads the database user.
    """
    key = _key(secret)
    if not isinstance(subject, str) or not SUBJECT_RE.fullmatch(subject):
        raise ValueError('Invalid operator ID')
    if type(ttl) is not int or not 1 <= ttl <= MAX_AGE_SECONDS:
        raise ValueError('Invalid token lifetime')
    if now is not None and type(now) is not int:
        raise ValueError('Invalid issuance time')
    stamp = int(time.time()) if now is None else now
    fingerprint = _request_fingerprint(endpoint, path, query)
    claims = {
        'aud': AUDIENCE, 'iss': ISSUER, 'sub': subject,
        'iat': stamp, 'exp': stamp + ttl, 'nonce': secrets.token_urlsafe(18),
        'req': fingerprint,
    }
    payload = _b64encode(json.dumps(claims, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=True).encode('ascii'))
    signed = (PREFIX + '.' + payload).encode('ascii')
    return PREFIX + '.' + payload + '.' + _b64encode(hmac.new(key, signed, hashlib.sha256).digest())


def verify_read_token(token: str | None, secret: str | None, *,
                      endpoint: str, path: str, query: bytes = b'',
                      now: int | None = None) -> str:
    """Verify narrow audience, independent key and exact endpoint/path/query."""
    key = _key(secret)
    expected_req = _request_fingerprint(endpoint, path, query)
    if not isinstance(token, str) or len(token) > 2048:
        raise MobileReadDenied('Invalid read authorization')
    parts = token.split('.')
    if len(parts) != 3 or parts[0] != PREFIX:
        raise MobileReadDenied('Invalid read authorization')
    signature = _b64decode(parts[2])
    payload = _b64decode(parts[1])
    if len(signature) != 32 or len(payload) > 512:
        raise MobileReadDenied('Invalid read authorization')
    signed = (PREFIX + '.' + parts[1]).encode('ascii')
    if not hmac.compare_digest(signature, hmac.new(key, signed, hashlib.sha256).digest()):
        raise MobileReadDenied('Invalid read authorization')
    try:
        claims = json.loads(payload.decode('ascii'), object_pairs_hook=_no_duplicates,
                            parse_constant=lambda _v: (_ for _ in ()).throw(ValueError()))
    except (ValueError, TypeError, UnicodeError):
        raise MobileReadDenied('Invalid read authorization') from None
    if not isinstance(claims, dict) or set(claims) != {
            'aud', 'iss', 'sub', 'iat', 'exp', 'nonce', 'req'}:
        raise MobileReadDenied('Invalid read authorization')
    if claims['aud'] != AUDIENCE or claims['iss'] != ISSUER:
        raise MobileReadDenied('Invalid read authorization')
    if not isinstance(claims['sub'], str) or not SUBJECT_RE.fullmatch(claims['sub']):
        raise MobileReadDenied('Invalid read authorization')
    if not isinstance(claims['nonce'], str) or not NONCE_RE.fullmatch(claims['nonce']):
        raise MobileReadDenied('Invalid read authorization')
    if not isinstance(claims['req'], str) or not hmac.compare_digest(claims['req'], expected_req):
        raise MobileReadDenied('Invalid read authorization')
    stamp = int(time.time()) if now is None else now
    if now is not None and type(now) is not int:
        raise ValueError('Invalid verifier time')
    iat, exp = claims['iat'], claims['exp']
    if (type(iat) is not int or type(exp) is not int or exp <= iat or
            exp - iat > MAX_AGE_SECONDS or iat > stamp + CLOCK_SKEW or
            stamp >= exp or iat < stamp - MAX_AGE_SECONDS - CLOCK_SKEW):
        raise MobileReadDenied('Read authorization expired or invalid')
    return claims['sub']


def authorize_read_user(user: Any, subject: str, endpoint: str) -> str:
    """Authorization depends on CURRENT database status and global rights."""
    required = READ_ENDPOINT_FLAGS.get(endpoint)
    if required is None or not isinstance(subject, str):
        raise MobileReadDenied('Read endpoint not approved')
    if (user is None or getattr(user, 'id', None) != subject or
            getattr(user, 'user_verified', None) is not True or
            getattr(user, 'active_inactive_status', 'inactive') is not None or
            getattr(user, 'has_reset_password', True) is not False):
        raise MobileReadDenied('Read operator is inactive or unverified')
    flags = getattr(user, 'permissions', None)
    if flags is None or any(getattr(flags, name, None) is not True for name in required):
        raise MobileReadDenied('Operator lacks verified global read privileges')
    return subject


# Until these specific routes are changed to query within a *single SQL
# statement*, no other legacy endpoint may issue branch-restricted data.
BRANCH_SCOPED_ENDPOINTS = frozenset({
    'mobile_customer_bp.get_customer',
})


def authorize_branch_customer_read(user: Any, subject: str, endpoint: str) -> int:
    """Authorize a *single customer* read, never a customer list or finance row.

    Tenant mapping is checked separately INSIDE the SQL query. A user
    belonging to branch N cannot select arbitrary vending points for branch N.
    """
    if endpoint not in BRANCH_SCOPED_ENDPOINTS or not isinstance(subject, str):
        raise MobileReadDenied('Branch read endpoint not approved')
    if (user is None or getattr(user, 'id', None) != subject or
            getattr(user, 'user_verified', None) is not True or
            getattr(user, 'active_inactive_status', 'inactive') is not None or
            getattr(user, 'has_reset_password', True) is not False):
        raise MobileReadDenied('Read operator is inactive or unverified')
    grants = getattr(user, 'permissions', None)
    if (grants is None or getattr(grants, 'accounts_module', None) is not True or
            getattr(grants, 'system_privileges', None) is not True):
        raise MobileReadDenied('Branch read permission denied')
    # A branch-only grant must be explicitly boolean false for global access;
    # malformed truthy values are never treated as legitimate branch grants.
    if getattr(grants, 'all_branches_data', None) is not False:
        raise MobileReadDenied('Branch read permission denied')
    branch = getattr(user, 'branch_id', None)
    if type(branch) is not int or branch <= 0:
        raise MobileReadDenied('Operator has no verified branch')
    return branch
