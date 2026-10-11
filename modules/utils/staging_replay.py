"""Durable, single-use redemption of staging financial request proofs.

Signature/endpoint/permission validation MUST precede this call. The unique
primary key guarantees at-most-one successful redemption across processes on
both PostgreSQL and SQLite. Consume before invoking the financial service:
invalid business requests burn a proof; they do not authorize a retry or
allow a credential to be reused across resource records.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


class ReplayRejected(ValueError):
    """This staging authorization proof has already been used."""


_HEX = re.compile(r'[a-f0-9]{64}\Z', re.ASCII)
_USER = re.compile(r'[A-Za-z0-9_-]{1,60}\Z', re.ASCII)
_ACTIONS = {'allocate_payment', 'apply_settlement'}


def redeem_proof(session, *, fingerprint: str, operator_id: str,
                 action: str, now: datetime | None = None) -> None:
    """Commit redemption before the financial mutation; uniqueness is atomic.

    The caller must not retry the financial mutation on a duplicate proof. A
    failure of the redemption database is *never* treated as authorization.
    """
    if (not isinstance(fingerprint, str) or not _HEX.fullmatch(fingerprint) or
            not isinstance(operator_id, str) or not _USER.fullmatch(operator_id) or
            action not in _ACTIONS):
        raise ValueError('Invalid proof redemption attributes')
    if now is None:
        at = datetime.now(timezone.utc).replace(tzinfo=None)
    elif isinstance(now, datetime) and now.tzinfo is None:
        at = now
    else:
        raise ValueError('Redemption timestamp must be naive UTC')
    try:
        session.execute(text(
            'INSERT INTO staging_operator_proof_uses '
            '(fingerprint, operator_id, action, used_at) '
            'VALUES (:fingerprint, :operator_id, :action, :used_at)'),
            {'fingerprint': fingerprint, 'operator_id': operator_id,
             'action': action, 'used_at': at})
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        # A duplicate PK is the expected replay case. For other integrity
        # failures the route still fails closed; never authorize the request.
        raise ReplayRejected('Staging proof rejected or already used') from exc
    except Exception:
        session.rollback()
        raise
