"""Single-request staging proof bound to a signed operator identity.

A proof is not an operator login. A trusted INTERNAL issuer must first verify
who requested the operation and must issue the v1 identity and its companion
proof. There is intentionally no public proof-issuance API.

The proof authenticates the exact HTTP method, Flask endpoint, decoded path,
request body bytes and idempotency key. A durable database redemption record
is *also mandatory*: signature verification alone cannot prevent replays.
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

from modules.utils.operator_policy import (
    OperatorAuthError, NONCE, STAGING_FINANCIAL_ACTIONS, _safe_key,
    verify_staging_token,
)

PROOF_PREFIX = 'wbpr1'
PROOF_AUDIENCE = 'waterbill-staging-single-financial-request'
PROOF_ISSUER = 'waterbill-internal-staging'
MAX_PROOF_TTL = 90
MAX_BODY_BYTES = 65536
MAX_PROOF_BYTES = 2600
PATHS = {
    'mobile_payment_bp.allocate_payment': re.compile(
        r'/api/mobile/payments/[A-Za-z0-9_-]{1,60}/allocate\Z', re.ASCII),
    'mobile_payment_bp.apply_bill_settlement': re.compile(
        r'/api/mobile/payments/[A-Za-z0-9_-]{1,60}/settlements\Z', re.ASCII),
}
IDEMPOTENCY = re.compile(r'[A-Za-z0-9:_.\-]{12,80}\Z', re.ASCII)
DIGEST = re.compile(r'[a-f0-9]{64}\Z', re.ASCII)


@dataclass(frozen=True)
class VerifiedActionProof:
    """Public-safe metadata, NOT permission to post financial transactions."""
    fingerprint: str
    action: str
    expires_at: int


def _fail():
    raise OperatorAuthError('Invalid or unbound staging operation proof')


def _request_fields(endpoint: str, method: str, path: str, body: bytes,
                    operation_key: str | None) -> dict[str, str]:
    if endpoint not in STAGING_FINANCIAL_ACTIONS or endpoint not in PATHS:
        _fail()
    if method != 'POST' or not isinstance(path, str) or not PATHS[endpoint].fullmatch(path):
        _fail()
    if not isinstance(body, bytes) or not 0 < len(body) <= MAX_BODY_BYTES:
        _fail()
    if operation_key is None and endpoint == 'mobile_payment_bp.allocate_payment':
        operation_key = ''
    if not isinstance(operation_key, str) or (operation_key and
            not IDEMPOTENCY.fullmatch(operation_key)):
        _fail()
    if endpoint == 'mobile_payment_bp.apply_bill_settlement' and not operation_key:
        _fail()
    return {'end': endpoint, 'm': method, 'path': path,
            'body': hashlib.sha256(body).hexdigest(), 'ik': operation_key}


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode('ascii').rstrip('=')


def _decode(value: str) -> bytes:
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', value, re.ASCII):
        _fail()
    try:
        raw = base64.b64decode(value + '=' * (-len(value) % 4),
                               altchars=b'-_', validate=True)
    except (ValueError, base64.binascii.Error):
        _fail()
    if _encode(raw) != value:
        _fail()
    return raw


def _unique_pairs(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            _fail()
        obj[key] = value
    return obj


def _proof_key(secret: str) -> bytes:
    # Domain separation means signed identity envelopes cannot be reused as
    # financial request proofs (despite sharing the internal staging key).
    return hmac.new(_safe_key(secret), b'waterbill-stage5-action-proof-v1',
                    hashlib.sha256).digest()


def issue_action_proof(operator_token: str, secret: str, *, endpoint: str,
                       method: str, path: str, body: bytes,
                       operation_key: str | None = None,
                       now: int | None = None, ttl: int = 60) -> str:
    """For a separately authenticated INTERNAL issuer, never an HTTP route.

    Merely knowing an operator ID is not adequate identity verification. A
    production issuer would require MFA/SSO, resource scoping and audit review.
    """
    if type(ttl) is not int or ttl < 1 or ttl > MAX_PROOF_TTL:
        raise ValueError('Invalid action proof lifetime')
    if now is not None and type(now) is not int:
        raise ValueError('Invalid clock')
    at = int(time.time()) if now is None else now
    verify_staging_token(operator_token, secret, now=at)
    fields = _request_fields(endpoint, method, path, body, operation_key)
    claims = {
        'aud': PROOF_AUDIENCE, 'iss': PROOF_ISSUER,
        'iat': at, 'exp': at + ttl, 'nonce': secrets.token_urlsafe(24),
        'auth': hashlib.sha256(operator_token.encode('ascii')).hexdigest(),
        **fields,
    }
    payload = _encode(json.dumps(claims, sort_keys=True, separators=(',', ':'),
                                 ensure_ascii=True).encode('utf-8'))
    header = PROOF_PREFIX + '.' + payload
    mac = hmac.new(_proof_key(secret), header.encode('ascii'), hashlib.sha256).digest()
    return header + '.' + _encode(mac)


def verify_action_proof(proof: str | None, operator_token: str, secret: str,
                        *, endpoint: str, method: str, path: str, body: bytes,
                        operation_key: str | None = None,
                        now: int | None = None) -> VerifiedActionProof:
    """Verify proof binding; caller must atomically redeem its fingerprint."""
    if now is not None and type(now) is not int:
        raise ValueError('Invalid clock')
    at = int(time.time()) if now is None else now
    verify_staging_token(operator_token, secret, now=at)
    expected_fields = _request_fields(endpoint, method, path, body, operation_key)
    if not isinstance(proof, str) or len(proof) > MAX_PROOF_BYTES:
        _fail()
    parts = proof.split('.')
    if len(parts) != 3 or parts[0] != PROOF_PREFIX:
        _fail()
    _, payload, signature = parts
    decoded, mac = _decode(payload), _decode(signature)
    if len(decoded) > 1200 or len(mac) != 32:
        _fail()
    compare = hmac.new(_proof_key(secret), (PROOF_PREFIX + '.' + payload).encode('ascii'),
                       hashlib.sha256).digest()
    if not hmac.compare_digest(mac, compare):
        _fail()
    try:
        claims = json.loads(decoded.decode('utf-8'), object_pairs_hook=_unique_pairs)
    except (ValueError, UnicodeError, TypeError):
        _fail()
    if not isinstance(claims, dict) or set(claims) != {
        'aud', 'iss', 'iat', 'exp', 'nonce', 'auth', 'end', 'm', 'path', 'body', 'ik',
    }:
        _fail()
    if claims['aud'] != PROOF_AUDIENCE or claims['iss'] != PROOF_ISSUER:
        _fail()
    if not isinstance(claims['nonce'], str) or not NONCE.fullmatch(claims['nonce']):
        _fail()
    iat, exp = claims['iat'], claims['exp']
    if (type(iat) is not int or type(exp) is not int or exp <= iat or
            exp - iat > MAX_PROOF_TTL or iat > at + 10 or at >= exp or
            iat < at - MAX_PROOF_TTL - 10):
        _fail()
    hash_identity = hashlib.sha256(operator_token.encode('ascii')).hexdigest()
    if (not isinstance(claims['auth'], str) or
            not DIGEST.fullmatch(claims['auth']) or
            not hmac.compare_digest(hash_identity, claims['auth'])):
        _fail()
    if any(claims[key] != value for key, value in expected_fields.items()):
        _fail()
    return VerifiedActionProof(
        fingerprint=hashlib.sha256(proof.encode('ascii')).hexdigest(),
        action=STAGING_FINANCIAL_ACTIONS[endpoint], expires_at=exp,
    )
