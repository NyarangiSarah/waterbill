"""Durable, one-use credential recovery primitives (no Flask/production imports).

A request and the related SQL writes must run in one caller-owned transaction.
Never log/return tokens except to the private mail delivery boundary.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import re
import secrets
from urllib.parse import urlencode, urlsplit

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

TTL = timedelta(minutes=30)
WINDOW = timedelta(hours=1)
HEX64 = re.compile(r'[a-f0-9]{64}\Z', re.ASCII)
TOKEN_FORMAT = re.compile(r'[A-Za-z0-9_-]{40,64}\Z', re.ASCII)

metadata = sa.MetaData()
tokens = sa.Table(
    'account_recovery_tokens', metadata,
    sa.Column('token_digest', sa.String(64), primary_key=True),
    sa.Column('subject_kind', sa.String(12), nullable=False),
    sa.Column('subject_id', sa.String(60), nullable=False),
    sa.Column('purpose', sa.String(12), nullable=False),
    sa.Column('credential_digest', sa.String(64), nullable=False),
    sa.Column('created_at', sa.DateTime, nullable=False),
    sa.Column('expires_at', sa.DateTime, nullable=False),
    sa.Column('used_at', sa.DateTime, nullable=True),
    sa.CheckConstraint("subject_kind IN ('user', 'client')", name='ck_recovery_kind'),
    sa.CheckConstraint("purpose IN ('invite', 'reset')", name='ck_recovery_purpose'),
    sa.CheckConstraint('expires_at > created_at', name='ck_recovery_expiry'),
    sa.Index('ix_recovery_subject', 'subject_kind', 'subject_id', 'used_at'),
)
limits = sa.Table(
    'account_recovery_limits', metadata,
    sa.Column('bucket_key', sa.String(64), primary_key=True),
    sa.Column('window_started', sa.DateTime, nullable=False),
    sa.Column('hits', sa.Integer, nullable=False),
    sa.CheckConstraint('hits > 0', name='ck_recovery_hits_positive'),
)

class RecoveryRejected(ValueError):
    """Expired, replayed, unauthorized, invalid or rate-limited request."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _secret(secret: str) -> bytes:
    if not isinstance(secret, str) or len(secret) < 40 or secret.startswith(('REPLACE_', 'CHANGE_ME')):
        raise RecoveryRejected('Recovery key is not configured')
    return secret.encode('utf-8')


def keyed_digest(secret: str, purpose: str, value: str) -> str:
    return hmac.new(_secret(secret), (purpose + '\0' + value).encode(), hashlib.sha256).hexdigest()


def normalize_email(value) -> str | None:
    if not isinstance(value, str) or len(value) > 254:
        return None
    email = value.strip().lower()
    if not 3 <= len(email) <= 254 or len(email.split('@')) != 2:
        return None
    local, domain = email.split('@')
    if not 1 <= len(local) <= 64 or not domain or not re.fullmatch(r'[a-z0-9.+_-]+', local):
        return None
    if not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+', domain) or '..' in domain:
        return None
    return email


def validate_password(new_password) -> str:
    if (not isinstance(new_password, str) or not 12 <= len(new_password) <= 128
            or len(new_password.encode('utf-8')) > 512
            or any(ord(c) < 32 or ord(c) == 127 for c in new_password)
            or new_password.strip() != new_password):
        raise RecoveryRejected('Use a password between 12 and 128 characters without control characters')
    if new_password.lower() in {'password1234', '123456789012', 'letmein123456'}:
        raise RecoveryRejected('Choose a less common password')
    return new_password


def validate_base_url(url: str, *, production: bool) -> str:
    if not isinstance(url, str) or len(url) > 300 or url.endswith('/'):
        raise RecoveryRejected('Recovery public base URL must be configured')
    parsed = urlsplit(url)
    if (not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment
            or parsed.path not in {'', '/'} or parsed.hostname is None):
        raise RecoveryRejected('Invalid recovery base URL')
    if parsed.scheme == 'https':
        return url
    if (not production and parsed.scheme == 'http' and
            parsed.hostname in {'localhost', '127.0.0.1'}):
        return url
    raise RecoveryRejected('Recovery URL must be HTTPS')


def recovery_link(base_url: str, token: str, *, production: bool) -> str:
    base = validate_base_url(base_url, production=production)
    if not isinstance(token, str) or not TOKEN_FORMAT.fullmatch(token):
        raise RecoveryRejected('Invalid recovery token')
    # URL fragment is never sent to a server or placed in reverse-proxy access logs.
    return base.rstrip('/') + '/auth/recover#' + urlencode({'token': token})


def _increment_bucket(connection, *, bucket_key: str, now: datetime, ceiling: int) -> bool:
    """One atomic fixed-hour counter per HMACed identifier across workers.

    `UPDATE ... WHERE hits < ceiling` serializes on the unique row on PostgreSQL.
    Nested INSERT savepoints handle first-writer conflicts without poisoning the
    outer PostgreSQL transaction. No in-memory counters or client-supplied IDs.
    """
    cutoff = now - WINDOW
    changed = connection.execute(
        sa.update(limits).where(
            limits.c.bucket_key == bucket_key,
            sa.or_(limits.c.window_started <= cutoff, limits.c.hits < ceiling),
        ).values(
            window_started=sa.case((limits.c.window_started <= cutoff, now), else_=limits.c.window_started),
            hits=sa.case((limits.c.window_started <= cutoff, 1), else_=limits.c.hits + 1),
        )
    )
    if changed.rowcount == 1:
        return True
    try:
        with connection.begin_nested():
            connection.execute(sa.insert(limits).values(bucket_key=bucket_key, window_started=now, hits=1))
        return True
    except IntegrityError:
        changed = connection.execute(
            sa.update(limits).where(
                limits.c.bucket_key == bucket_key,
                sa.or_(limits.c.window_started <= cutoff, limits.c.hits < ceiling),
            ).values(
                window_started=sa.case((limits.c.window_started <= cutoff, now), else_=limits.c.window_started),
                hits=sa.case((limits.c.window_started <= cutoff, 1), else_=limits.c.hits + 1),
            )
        )
        return changed.rowcount == 1


def permit_recovery_attempt(connection, *, secret: str, email: str,
                            remote_ip: str, now: datetime | None = None) -> bool:
    """Limit known and unknown accounts equally (3/email and 10/IP hourly).

    IP is never trusted from X-Forwarded-For; caller passes the observed remote
    address after configuring its trusted reverse proxy.
    """
    now = now or utc_now()
    normalized = normalize_email(email)
    if not normalized or not isinstance(remote_ip, str) or len(remote_ip) > 80:
        return False
    ip_key = keyed_digest(secret, 'rate-ip', remote_ip)
    email_key = keyed_digest(secret, 'rate-email', normalized)
    ip_ok = _increment_bucket(connection, bucket_key=ip_key, now=now, ceiling=10)
    # Still charge the IP for a denied email attempt.
    email_ok = _increment_bucket(connection, bucket_key=email_key, now=now, ceiling=3) if ip_ok else False
    return ip_ok and email_ok


def issue_token(connection, *, secret: str, kind: str, subject_id: str, purpose: str,
                current_password_hash: str, now: datetime | None = None) -> str:
    if (kind not in {'user', 'client'} or purpose not in {'invite', 'reset'}
            or not isinstance(subject_id, str) or not 1 <= len(subject_id) <= 60
            or not isinstance(current_password_hash, str) or not current_password_hash):
        raise RecoveryRejected('Invalid recovery subject')
    now = now or utc_now()
    raw = secrets.token_urlsafe(32)
    connection.execute(sa.insert(tokens).values(
        token_digest=keyed_digest(secret, 'token-v1', raw),
        subject_kind=kind,
        subject_id=subject_id,
        purpose=purpose,
        credential_digest=keyed_digest(secret, 'credential-v1', current_password_hash),
        created_at=now, expires_at=now + TTL,
        used_at=None,
    ))
    return raw


def revoke_token(connection, *, secret: str, raw_token: str, now: datetime | None = None) -> None:
    if isinstance(raw_token, str) and TOKEN_FORMAT.fullmatch(raw_token):
        connection.execute(sa.update(tokens).where(
            tokens.c.token_digest == keyed_digest(secret, 'token-v1', raw_token),
            tokens.c.used_at.is_(None),
        ).values(used_at=now or utc_now()))


def find_recovery_token(connection, *, secret: str, raw_token: str,
                        now: datetime | None = None):
    now = now or utc_now()
    if not isinstance(raw_token, str) or not TOKEN_FORMAT.fullmatch(raw_token):
        raise RecoveryRejected('Invalid or expired recovery link')
    digest = keyed_digest(secret, 'token-v1', raw_token)
    row = connection.execute(sa.select(tokens).where(
        tokens.c.token_digest == digest,
        tokens.c.used_at.is_(None),
        tokens.c.expires_at > now,
    )).mappings().first()
    if row is None:
        raise RecoveryRejected('Invalid or expired recovery link')
    return row


def redeem_token(connection, *, secret: str, raw_token: str,
                 current_password_hash: str, now: datetime | None = None) -> tuple[str, str, str]:
    """Atomic redemption; caller MUST update password in the SAME transaction.

    UPDATE returning avoids stale read-write races and prevents replay across
    independent app workers. Caller first acquires account row FOR UPDATE.
    """
    now = now or utc_now()
    row = find_recovery_token(connection, secret=secret, raw_token=raw_token, now=now)
    expected = keyed_digest(secret, 'credential-v1', current_password_hash)
    if not hmac.compare_digest(row['credential_digest'], expected):
        raise RecoveryRejected('Invalid or expired recovery link')
    redeemed = connection.execute(sa.update(tokens).where(
        tokens.c.token_digest == row['token_digest'],
        tokens.c.used_at.is_(None),
        tokens.c.expires_at > now,
    ).values(used_at=now).returning(
        tokens.c.subject_kind, tokens.c.subject_id, tokens.c.purpose,
    )).first()
    if redeemed is None:
        raise RecoveryRejected('Invalid or expired recovery link')
    connection.execute(sa.update(tokens).where(
        tokens.c.subject_kind == redeemed.subject_kind,
        tokens.c.subject_id == redeemed.subject_id,
        tokens.c.used_at.is_(None),
    ).values(used_at=now))
    return tuple(redeemed)


def prune_expired_history(connection, *, now: datetime | None = None,
                          retention_days: int = 90, batch_size: int = 500) -> tuple[int, int]:
    """Bounded retention of expired token events and stale rate-limit buckets.

    Never removes a token that is not expired, or any event newer than the
    retention horizon. Caller owns the transaction and operational approval.
    """
    if not 30 <= retention_days <= 3650 or not 1 <= batch_size <= 1000:
        raise ValueError('Invalid recovery retention policy')
    now = now or utc_now()
    cutoff = now - timedelta(days=retention_days)
    expired_token_keys = sa.select(tokens.c.token_digest).where(
        tokens.c.expires_at < cutoff).order_by(tokens.c.expires_at).limit(batch_size)
    stale_bucket_keys = sa.select(limits.c.bucket_key).where(
        limits.c.window_started < cutoff).order_by(limits.c.window_started).limit(batch_size)
    old_tokens = connection.execute(sa.delete(tokens).where(
        tokens.c.token_digest.in_(expired_token_keys)))
    old_limits = connection.execute(sa.delete(limits).where(
        limits.c.bucket_key.in_(stale_bucket_keys)))
    return old_tokens.rowcount, old_limits.rowcount
