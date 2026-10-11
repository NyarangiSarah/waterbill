"""Stage 10: browser-session-anchored, staging-only read-proof issuance.

This is NOT an M-Pesa token, a new financial-write grant, a general OAuth
issuer or a production mobile authentication scheme. The actor is taken from
an existing login session and verified against current DB state. The issuer
never accepts a client-supplied operator ID or permission claim.
"""
from __future__ import annotations

import hashlib
import re
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer, MetaData, String, Table, func, insert, select
from modules.utils.mobile_read_policy import (
    READ_ENDPOINT_FLAGS, BRANCH_SCOPED_ENDPOINTS, MobileReadDenied,
    authorize_read_user, authorize_branch_customer_read, issue_read_token,
)


class IssuanceDenied(ValueError):
    """Bad session, purpose, rate or operator rights."""


meta = MetaData()
grants = Table(
    'staging_read_grant_issues', meta,
    Column('id', String(36), primary_key=True),
    Column('operator_id', String(60), ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
    Column('proof_sha256', String(64), nullable=False, unique=True),
    Column('request_sha256', String(64), nullable=False),
    Column('auth_epoch', Integer, nullable=False),
    Column('issued_at', DateTime, nullable=False),
    Column('expires_at', DateTime, nullable=False),
)
Index('ix_stage10_grants_operator_time', grants.c.operator_id, grants.c.issued_at)

FRESH_LOGIN_SECONDS = 180
GRANT_TTL_SECONDS = 60
WINDOW_SECONDS = 300
MAX_GRANTS_PER_WINDOW = 12
REQUIRED_LOGIN_KEYS = frozenset({'operator_login_at', 'operator_login_id', 'operator_login_epoch'})
_SAFE_QUERY = re.compile(r'[\x20-\x7e]{0,2048}\Z', re.ASCII)


def _stamp(at: int | None) -> int:
    if at is None:
        return int(time.time())
    if type(at) is not int:
        raise IssuanceDenied('Invalid issuer clock')
    return at


def authenticated_staff(actor, session_data, *, now: int | None = None) -> str:
    """Bind a recently password-authenticated session to a fresh DB user."""
    instant = _stamp(now)
    if (actor is None or not isinstance(getattr(actor, 'id', None), str) or
            getattr(actor, 'user_verified', None) is not True or
            getattr(actor, 'active_inactive_status', 'inactive') is not None or
            getattr(actor, 'has_reset_password', True) is not False):
        raise IssuanceDenied('Staff authentication required')
    if any(key not in session_data for key in REQUIRED_LOGIN_KEYS):
        raise IssuanceDenied('Recent password authentication required')
    logged_at = session_data['operator_login_at']
    epoch = session_data['operator_login_epoch']
    if (type(logged_at) is not int or type(epoch) is not int or
            session_data['operator_login_id'] != actor.id or
            type(getattr(actor, 'auth_epoch', None)) is not int or
            epoch != actor.auth_epoch or logged_at > instant or
            instant - logged_at > FRESH_LOGIN_SECONDS):
        raise IssuanceDenied('Recent password authentication required')
    return actor.id


def validate_issuance_request(body) -> tuple[str, str, bytes]:
    """Precisely define the GET request the issued proof will authorize."""
    if not isinstance(body, dict) or set(body) != {'endpoint', 'path', 'query'}:
        raise IssuanceDenied('Invalid read-proof request')
    endpoint, path, query = body['endpoint'], body['path'], body['query']
    if (not isinstance(endpoint, str) or endpoint not in READ_ENDPOINT_FLAGS or
            not isinstance(path, str) or not isinstance(query, str) or
            len(path) > 512 or '?' in path or '#' in path or
            not isinstance(query, str) or not _SAFE_QUERY.fullmatch(query)):
        raise IssuanceDenied('Invalid read-proof request')
    # The policy fingerprint validates path ASCII, prefix, query size and
    # endpoint inventory; the request route also checks current DB rights.
    try:
        encoded = query.encode('ascii')
        from modules.utils.mobile_read_policy import _request_fingerprint
        _request_fingerprint(endpoint, path, encoded)
    except (UnicodeError, MobileReadDenied):
        raise IssuanceDenied('Invalid read-proof request') from None
    return endpoint, path, encoded


def issue_authenticated_read_grant(conn, *, actor, session_data, signing_key: str,
                                   request_data, now: int | None = None) -> str:
    """Insert a durable audit row before the caller commits and releases proof.

    Callers MUST rollback on exceptions and MUST NOT expose the proof until
    the entire DB transaction commits. Locking the actor is caller's job;
    on PostgreSQL this serializes issuance-rate checks for the same identity.
    """
    instant = _stamp(now)
    subject = authenticated_staff(actor, session_data, now=instant)
    endpoint, path, query = validate_issuance_request(request_data)
    try:
        authorize_read_user(actor, subject, endpoint)
    except MobileReadDenied:
        if endpoint not in BRANCH_SCOPED_ENDPOINTS:
            raise IssuanceDenied('Read purpose is not permitted') from None
        try:
            authorize_branch_customer_read(actor, subject, endpoint)
        except MobileReadDenied:
            raise IssuanceDenied('Read purpose is not permitted') from None
    issued = datetime.fromtimestamp(instant, tz=timezone.utc).replace(tzinfo=None)
    lower = issued - timedelta(seconds=WINDOW_SECONDS)
    count = conn.execute(select(func.count()).select_from(grants).where(
        grants.c.operator_id == subject, grants.c.issued_at >= lower)).scalar_one()
    if count >= MAX_GRANTS_PER_WINDOW:
        raise IssuanceDenied('Read-grant issuance rate limit')
    try:
        proof = issue_read_token(subject, signing_key, endpoint=endpoint,
                                 path=path, query=query, now=instant,
                                 ttl=GRANT_TTL_SECONDS)
    except (MobileReadDenied, ValueError) as exc:
        raise IssuanceDenied('Read-proof issuer configuration unavailable') from exc
    descriptor = (endpoint + '\n' + path + '\n').encode('ascii') + query
    conn.execute(insert(grants).values(
        id=str(uuid4()), operator_id=subject,
        proof_sha256=hashlib.sha256(proof.encode('ascii')).hexdigest(),
        request_sha256=hashlib.sha256(descriptor).hexdigest(),
        auth_epoch=actor.auth_epoch, issued_at=issued,
        expires_at=issued + timedelta(seconds=GRANT_TTL_SECONDS)))
    return proof
