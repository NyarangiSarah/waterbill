"""Daraja Transaction Status **untrusted** callback quarantine (Stage 12).

No functions in this module read or mutate Payment, Bills or settlement tables.
Safaricom's Transaction Status result is asynchronous and not an authenticated
bank statement. An ingress gateway HMAC proves only delivery by *our gateway*,
not that Safaricom originated the payload. Never use these audit rows to post
or verify payments automatically.

Data minimization: no raw response bodies, phone numbers or OAuth credentials
are persisted; only correlation IDs, receipt hashes, safe result codes and a
hash of the incoming JSON are retained for independent human investigation.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import re
from typing import Any
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from modules.payment.daraja_status_sandbox import SandboxStatusRequestPending, CONVERSATION
from modules.payment.provider_evidence import RECEIPT, SHORTCODE

MAX_CALLBACK_BYTES = 16_384
MAX_EVENTS_PER_QUERY = 4
QUERY_LIFETIME = timedelta(minutes=30)
INGRESS_CLOCK_SKEW_SECONDS = 180
_DIGEST = re.compile(r'[0-9a-f]{64}\Z', re.ASCII)
_REPORTED_CODE = re.compile(r'[A-Za-z0-9_./-]{1,40}\Z', re.ASCII)
_STATES = frozenset(('pending', 'result_seen', 'timeout_seen', 'conflicted'))
_metadata = sa.MetaData()

queries = sa.Table(
    'daraja_status_queries', _metadata,
    sa.Column('id', sa.String(36), primary_key=True),
    sa.Column('receipt_sha256', sa.String(64), nullable=False),
    sa.Column('merchant_shortcode', sa.String(9), nullable=False),
    sa.Column('originator_conversation_id', sa.String(160), nullable=False, unique=True),
    sa.Column('conversation_id', sa.String(160), nullable=False, unique=True),
    sa.Column('created_at', sa.DateTime, nullable=False),
    sa.Column('expires_at', sa.DateTime, nullable=False),
    sa.Column('state', sa.String(16), nullable=False),
)
events = sa.Table(
    'daraja_status_events', _metadata,
    sa.Column('id', sa.String(36), primary_key=True),
    sa.Column('query_id', sa.String(36), nullable=False),
    sa.Column('event_kind', sa.String(7), nullable=False),
    sa.Column('payload_sha256', sa.String(64), nullable=False),
    sa.Column('reported_result_code', sa.String(40), nullable=False),
    sa.Column('receipt_sha256', sa.String(64), nullable=False),
    sa.Column('observed_at', sa.DateTime, nullable=False),
    sa.Column('trust_level', sa.String(9), nullable=False),
)


class QuarantineError(ValueError):
    """Safe error category; never contains raw HTTP/provider content."""


def _now_utc(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc).replace(tzinfo=None)
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise QuarantineError('UTC timestamp required')
    return now.astimezone(timezone.utc).replace(tzinfo=None)


def _sha(text: str | bytes) -> str:
    return hashlib.sha256(text.encode('ascii') if isinstance(text, str) else text).hexdigest()


@dataclass(frozen=True)
class QuarantinedEvent:
    query_id: str
    state: str
    duplicate: bool
    # These audit events NEVER represent a verified settlement.
    payment_verified: bool = False
    financial_posting_permitted: bool = False


def register_ack(engine, pending: SandboxStatusRequestPending, *, now: datetime | None = None) -> str:
    """Durably register the outbound provider request's *acknowledgment*.

    Must be called after request_status returned an accepted asynchronous
    request. If the database insert fails, callers must NOT treat that query
    as eligible for automatic settlement/reconciliation.
    """
    if not isinstance(pending, SandboxStatusRequestPending) or not pending.request_accepted or \
            pending.payment_verified or pending.financial_posting_permitted:
        raise QuarantineError('Invalid unverified sandbox acknowledgment')
    if (not isinstance(pending.receipt, str) or not RECEIPT.fullmatch(pending.receipt) or
            not isinstance(pending.shortcode, str) or not SHORTCODE.fullmatch(pending.shortcode) or
            not isinstance(pending.originator_conversation_id, str) or
            not CONVERSATION.fullmatch(pending.originator_conversation_id) or
            not isinstance(pending.conversation_id, str) or
            not CONVERSATION.fullmatch(pending.conversation_id)):
        raise QuarantineError('Malformed sandbox conversation')
    recorded = _now_utc(now)
    query_id = str(uuid4())
    try:
        with engine.begin() as connection:
            connection.execute(sa.insert(queries).values(
                id=query_id, receipt_sha256=_sha(pending.receipt),
                merchant_shortcode=pending.shortcode,
                originator_conversation_id=pending.originator_conversation_id,
                conversation_id=pending.conversation_id,
                created_at=recorded, expires_at=recorded + QUERY_LIFETIME,
                state='pending',
            ))
    except IntegrityError:
        raise QuarantineError('Conversation already registered') from None
    return query_id


def _parse_callback(body: bytes, kind: str) -> tuple[dict[str, Any], str]:
    if kind not in ('result', 'timeout'):
        raise QuarantineError('Invalid callback kind')
    if not isinstance(body, bytes) or not 0 < len(body) <= MAX_CALLBACK_BYTES:
        raise QuarantineError('Invalid callback size')
    try:
        # Reject NaN/Infinity/non-UTF8, which Python's default JSON accepts.
        def no_constants(_):
            raise ValueError('non-standard JSON literal')
        def no_duplicate_keys(pairs):
            record = {}
            for key, value in pairs:
                if key in record:
                    raise ValueError('duplicate JSON key')
                record[key] = value
            return record
        obj = json.loads(body.decode('utf-8'), parse_constant=no_constants,
                         object_pairs_hook=no_duplicate_keys)
        result = obj['Result']
        if not isinstance(obj, dict) or not isinstance(result, dict):
            raise ValueError('Expected an object')
        originator = result['OriginatorConversationID']
        conversation = result['ConversationID']
        receipt = result['TransactionID']
        code = result['ResultCode']
        # Do not accept booleans masquerading as 0/1.
        if isinstance(code, int) and not isinstance(code, bool):
            code = str(code)
        if (not isinstance(originator, str) or not CONVERSATION.fullmatch(originator) or
                not isinstance(conversation, str) or not CONVERSATION.fullmatch(conversation) or
                not isinstance(receipt, str) or not RECEIPT.fullmatch(receipt) or
                not isinstance(code, str) or not _REPORTED_CODE.fullmatch(code)):
            raise ValueError('Malformed callback correlation')
        canonical = json.dumps(obj, sort_keys=True, separators=(',', ':'),
                               ensure_ascii=True, allow_nan=False).encode('ascii')
    except (ValueError, TypeError, KeyError, UnicodeDecodeError, RecursionError, OverflowError):
        raise QuarantineError('Malformed untrusted status callback') from None
    return {'originator': originator, 'conversation': conversation,
            'receipt_sha256': _sha(receipt), 'code': code}, _sha(canonical)


def record_untrusted_callback(engine, body: bytes, *, kind: str,
                              now: datetime | None = None) -> QuarantinedEvent:
    """Append an observation ONLY when both conversation IDs and receipt match.

    Row-locking serializes concurrent PostgreSQL workers; the unique database
    constraint deduplicates events even when the payload is whitespace-varied.
    SQLite behavior is tested separately but is not proof of PG concurrency.
    Callbacks never change actual Payment/settlement/accounting status.
    """
    data, fingerprint = _parse_callback(body, kind)
    received_at = _now_utc(now)
    with engine.begin() as connection:
        query = connection.execute(sa.select(queries).where(
            queries.c.originator_conversation_id == data['originator'],
        ).with_for_update()).mappings().first()
        if query is None or query['conversation_id'] != data['conversation']:
            raise QuarantineError('Unregistered status callback')
        if not hmac.compare_digest(query['receipt_sha256'], data['receipt_sha256']):
            raise QuarantineError('Status callback receipt mismatch')
        if query['state'] not in _STATES or received_at > query['expires_at'] or received_at < query['created_at']:
            raise QuarantineError('Status callback is outside its permitted window')
        # Dedupe must run before capacity rejection, so repeat delivery returns
        # the existing observation instead of creating new financial evidence.
        prior = connection.execute(sa.select(events.c.id).where(
            events.c.query_id == query['id'],
            events.c.event_kind == kind,
            events.c.payload_sha256 == fingerprint,
        )).first()
        if prior is not None:
            return QuarantinedEvent(query['id'], query['state'], True)
        num = connection.execute(sa.select(sa.func.count()).select_from(events).where(
            events.c.query_id == query['id'])).scalar_one()
        if num >= MAX_EVENTS_PER_QUERY:
            raise QuarantineError('Status callback observation limit exceeded')
        next_state = ('result_seen' if kind == 'result' else 'timeout_seen')
        if query['state'] != 'pending':
            next_state = 'conflicted'
        connection.execute(sa.insert(events).values(
            id=str(uuid4()), query_id=query['id'],
            event_kind=kind, payload_sha256=fingerprint,
            reported_result_code=data['code'],
            receipt_sha256=data['receipt_sha256'], observed_at=received_at,
            trust_level='untrusted',
        ))
        connection.execute(sa.update(queries).where(queries.c.id == query['id']).values(state=next_state))
    return QuarantinedEvent(query['id'], next_state, False)


def _ingress_key(secret: str, *, other_secrets: tuple[str, ...] = ()) -> bytes:
    if (not isinstance(secret, str) or len(secret) < 48 or len(set(secret)) < 12 or
            secret.startswith(('REPLACE_', 'CHANGE_ME')) or
            secret in other_secrets):
        raise QuarantineError('Independent ingress secret is not configured')
    try:
        return secret.encode('ascii')
    except UnicodeEncodeError:
        raise QuarantineError('Invalid ingress signing key') from None


def sign_ingress(secret: str, *, kind: str, body: bytes, timestamp: int) -> str:
    """Signature format for an *operator-controlled ingress proxy only*.

    Signing a callback here does not authenticate Safaricom's origin. Never
    expose this secret to mobile browsers or to the upstream M-Pesa request.
    """
    key = _ingress_key(secret)
    if kind not in ('result', 'timeout') or not isinstance(body, bytes) or not 0 < len(body) <= MAX_CALLBACK_BYTES:
        raise QuarantineError('Invalid ingress body')
    if isinstance(timestamp, bool) or not isinstance(timestamp, int) or timestamp < 0:
        raise QuarantineError('Invalid ingress timestamp')
    message = b'waterbill-daraja-intake-v1\n' + kind.encode('ascii') + b'\n' + str(timestamp).encode('ascii') + b'\n' + body
    return 'sha256=' + hmac.new(key, message, hashlib.sha256).hexdigest()


def verify_ingress(secret: str, *, kind: str, body: bytes,
                   timestamp: str, signature: str, now: datetime | None = None,
                   other_secrets: tuple[str, ...] = ()) -> None:
    """Reject missing, expired, tampered or unsigned staging ingress requests.

    An HMAC here authenticates only our *own forwarding gateway*, not a
    payment provider. It must never authorize payment/ledger modifications.
    """
    _ingress_key(secret, other_secrets=other_secrets)
    if (not isinstance(timestamp, str) or not re.fullmatch(r'[0-9]{10}', timestamp) or
            not isinstance(signature, str) or not re.fullmatch(r'sha256=[0-9a-f]{64}', signature)):
        raise QuarantineError('Signed ingress authentication required')
    observed = int(_now_utc(now).replace(tzinfo=timezone.utc).timestamp())
    epoch = int(timestamp)
    if abs(epoch - observed) > INGRESS_CLOCK_SKEW_SECONDS:
        raise QuarantineError('Expired ingress request')
    expected = sign_ingress(secret, kind=kind, body=body, timestamp=epoch)
    if not hmac.compare_digest(expected, signature):
        raise QuarantineError('Invalid ingress signature')


def ingest_signed_callback(engine, *, body: bytes, kind: str, timestamp: str,
                           signature: str, secret: str, deployment: str,
                           enabled: bool, now: datetime | None = None,
                           other_secrets: tuple[str, ...] = ()) -> QuarantinedEvent:
    """Only an explicit isolated staging gateway can call this operation."""
    if deployment != 'staging' or enabled is not True:
        raise QuarantineError('Status intake is disabled')
    verify_ingress(secret, kind=kind, body=body, timestamp=timestamp,
                   signature=signature, now=now, other_secrets=other_secrets)
    return record_untrusted_callback(engine, body, kind=kind, now=now)
