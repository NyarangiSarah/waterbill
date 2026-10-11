"""Explicit sandbox status query + durable acknowledgement (never posts funds)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from modules.payment.daraja_status_sandbox import (
    SandboxStatusConfig, SandboxStatusError, request_status,
)
from modules.payment.status_quarantine import register_ack


@dataclass(frozen=True)
class SandboxPendingReview:
    query_id: str
    request_accepted: bool = True
    payment_verified: bool = False
    financial_posting_permitted: bool = False


def query_status_for_manual_review(config: SandboxStatusConfig, *, receipt: str,
                                   engine, transport=None,
                                   now: datetime | None = None) -> SandboxPendingReview:
    """No implicit retries; transport or audit-DB failure returns no success.

    A very early callback may precede persistence of the accepted request;
    such unmatched callbacks are rejected, not used to settle a payment.
    """
    accepted = request_status(config, receipt=receipt, transport=transport)
    # A failed insert is NOT silently downgraded to an accepted observation.
    query_id = register_ack(engine, accepted, now=now)
    return SandboxPendingReview(query_id=query_id)
