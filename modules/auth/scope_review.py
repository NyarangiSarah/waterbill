"""Stage 10: independently authorised, durable ownership-review workflow.

Only the authenticated Flask adapter chooses the acting database user. This
service accepts a fresh database-loaded actor (never caller-selected IDs).
It never infers resource ownership or auto-imports associations. A proposal
requires independent approval before the existing Stage 9 read scope is added.

Each function operates inside the CALLER'S database transaction. Callers MUST
commit the mapping, review status and append-only event together, or rollback
all changes. PostgreSQL row locks and database uniqueness are part of this
contract; SQLite fixtures exercise deterministic sequential behavior only.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from sqlalchemy import (
    CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, MetaData,
    String, Table, and_, insert, select, text, update,
)
from modules.auth.admin_policy import active_admin_actor
from modules.auth.branch_scope import branch_scopes


class ReviewDenied(ValueError):
    """Denied or conflicted operation; do not expose person or record details."""


meta = MetaData()
requests = Table(
    'scope_review_requests', meta,
    Column('id', String(36), primary_key=True),
    Column('vending_point_id', String(60), ForeignKey('vending_points.id', ondelete='RESTRICT'), nullable=False),
    Column('branch_id', Integer, ForeignKey('branches.id', ondelete='RESTRICT'), nullable=False),
    Column('evidence_sha256', String(64), nullable=False),
    Column('requested_by', String(60), ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
    Column('requested_at', DateTime, nullable=False),
    Column('status', String(10), nullable=False),
    Column('reviewed_by', String(60), ForeignKey('users.id', ondelete='RESTRICT')),
    Column('reviewed_at', DateTime),
    CheckConstraint("status IN ('pending','approved','rejected','revoked')", name='ck_scope_review_status'),
    CheckConstraint('branch_id > 0', name='ck_scope_review_positive_branch'),
    CheckConstraint('length(evidence_sha256) = 64', name='ck_scope_review_evidence'),
    CheckConstraint('reviewed_by IS NULL OR reviewed_by <> requested_by', name='ck_scope_review_independence'),
    CheckConstraint("(status = 'pending' AND reviewed_by IS NULL AND reviewed_at IS NULL) OR "
                    "(status <> 'pending' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)",
                    name='ck_scope_review_decision'),
)
Index('ux_scope_one_pending_per_point', requests.c.vending_point_id, unique=True,
      sqlite_where=text("status = 'pending'"),
      postgresql_where=text("status = 'pending'"))
Index('ix_scope_review_status_requested', requests.c.status, requests.c.requested_at)
events = Table(
    'scope_review_events', meta,
    Column('id', String(36), primary_key=True),
    Column('review_id', String(36), ForeignKey('scope_review_requests.id', ondelete='RESTRICT'), nullable=False),
    Column('action', String(12), nullable=False),
    Column('actor_id', String(60), ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
    Column('occurred_at', DateTime, nullable=False),
    CheckConstraint("action IN ('submitted','approved','rejected','revoked')", name='ck_scope_event_action'),
)
Index('ix_scope_event_review_time', events.c.review_id, events.c.occurred_at)

REVIEW_TTL = timedelta(days=7)
_DIGEST = re.compile(r'[a-f0-9]{64}\Z', re.ASCII)
_IDENT = re.compile(r'[A-Za-z0-9_-]{1,60}\Z', re.ASCII)
RIGHTS = {
    'submit': ('admin_page', 'branches_clusters', 'system_privileges', 'all_branches_data'),
    'approve': ('admin_page', 'update_permissions', 'system_privileges', 'all_branches_data'),
    'reject': ('admin_page', 'update_permissions', 'system_privileges', 'all_branches_data'),
    'revoke': ('admin_page', 'branches_clusters', 'system_privileges', 'all_branches_data'),
}


def _utc(value: datetime | None = None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc).replace(tzinfo=None)
    if not isinstance(value, datetime):
        raise ReviewDenied('Invalid review time')
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def require_reviewer(actor, action: str) -> str:
    flags = RIGHTS.get(action)
    if not flags or not active_admin_actor(actor):
        raise ReviewDenied('Review permission denied')
    grants = getattr(actor, 'permissions', None)
    if grants is None or any(getattr(grants, flag, None) is not True for flag in flags):
        raise ReviewDenied('Review permission denied')
    return actor.id


def _event(conn, review_id: str, action: str, actor_id: str, when: datetime) -> None:
    conn.execute(insert(events).values(id=str(uuid4()), review_id=review_id,
                                       action=action, actor_id=actor_id, occurred_at=when))


def propose_scope(conn, *, actor, vending_point_id: str, branch_id: int,
                  evidence_sha256: str, now: datetime | None = None) -> str:
    subject = require_reviewer(actor, 'submit')
    if (not isinstance(vending_point_id, str) or not _IDENT.fullmatch(vending_point_id)
            or type(branch_id) is not int or branch_id <= 0
            or not isinstance(evidence_sha256, str) or not _DIGEST.fullmatch(evidence_sha256)):
        raise ReviewDenied('Invalid scope proposal')
    when = _utc(now)
    # Previously approved and subsequently revoked scopes cannot be silently
    # reassigned: full reassignment and historical proof require another review.
    if conn.execute(select(branch_scopes.c.vending_point_id).where(
            branch_scopes.c.vending_point_id == vending_point_id)).first():
        raise ReviewDenied('Mapping already exists; reassignment is disabled')
    review_id = str(uuid4())
    conn.execute(insert(requests).values(
        id=review_id, vending_point_id=vending_point_id, branch_id=branch_id,
        evidence_sha256=evidence_sha256, requested_by=subject,
        requested_at=when, status='pending'))
    _event(conn, review_id, 'submitted', subject, when)
    return review_id


def _pending_locked(conn, review_id: str, actor_id: str, at: datetime, *,
                    require_fresh: bool):
    if not isinstance(review_id, str) or len(review_id) != 36:
        raise ReviewDenied('Invalid review identifier')
    item = conn.execute(select(requests).where(requests.c.id == review_id).with_for_update()).mappings().one_or_none()
    if (item is None or item['status'] != 'pending' or
            item['requested_by'] == actor_id or item['requested_at'] > at or
            (require_fresh and at - item['requested_at'] > REVIEW_TTL)):
        raise ReviewDenied('Review is unavailable or requires an independent reviewer')
    return item


def decide_scope(conn, *, actor, review_id: str, approve: bool,
                 now: datetime | None = None) -> None:
    subject = require_reviewer(actor, 'approve' if approve else 'reject')
    when = _utc(now)
    item = _pending_locked(conn, review_id, subject, when, require_fresh=approve)
    state = 'approved' if approve else 'rejected'
    updated = conn.execute(update(requests).where(and_(requests.c.id == review_id,
                                                       requests.c.status == 'pending'))
                           .values(status=state, reviewed_by=subject, reviewed_at=when))
    if updated.rowcount != 1:
        raise ReviewDenied('Review was already decided')
    if approve:
        # Primary key and FKs enforce exactly one mapping, including against
        # concurrent approvers. This INSERT is part of the SAME transaction.
        conn.execute(insert(branch_scopes).values(
            vending_point_id=item['vending_point_id'], branch_id=item['branch_id'],
            evidence_sha256=item['evidence_sha256'], verified_by=item['requested_by'],
            approved_by=subject, approved_at=when, revoked_at=None))
    _event(conn, review_id, state, subject, when)


def revoke_scope(conn, *, actor, review_id: str, now: datetime | None = None) -> None:
    subject = require_reviewer(actor, 'revoke')
    when = _utc(now)
    if not isinstance(review_id, str) or len(review_id) != 36:
        raise ReviewDenied('Invalid review identifier')
    item = conn.execute(select(requests).where(requests.c.id == review_id).with_for_update()).mappings().one_or_none()
    if item is None or item['status'] != 'approved' or item['reviewed_at'] > when:
        raise ReviewDenied('Approved mapping required')
    changed = conn.execute(update(branch_scopes).where(and_(
        branch_scopes.c.vending_point_id == item['vending_point_id'],
        branch_scopes.c.branch_id == item['branch_id'],
        branch_scopes.c.revoked_at.is_(None),
        branch_scopes.c.approved_by == item['reviewed_by']))
        .values(revoked_at=when))
    if changed.rowcount != 1:
        raise ReviewDenied('Mapping already revoked or changed')
    changed = conn.execute(update(requests).where(and_(requests.c.id == review_id,
                                                        requests.c.status == 'approved'))
                           .values(status='revoked'))
    if changed.rowcount != 1:
        raise ReviewDenied('Mapping review changed concurrently')
    _event(conn, review_id, 'revoked', subject, when)


def review_integrity_errors(conn) -> list[str]:
    """Read-only inconsistency checks; never repair or disclose personal data."""
    conditions = (
        ('Ownership mapping lacks a recorded independent review',
         "SELECT 1 FROM vending_point_branch_scopes s LEFT JOIN scope_review_requests r "
         "ON r.vending_point_id=s.vending_point_id AND r.branch_id=s.branch_id "
         "AND r.evidence_sha256=s.evidence_sha256 AND r.requested_by=s.verified_by "
         "AND r.reviewed_by=s.approved_by AND r.status IN ('approved','revoked') "
         "WHERE r.id IS NULL LIMIT 1"),
        ('Approved reviews missing matching ownership rows',
         "SELECT 1 FROM scope_review_requests r LEFT JOIN vending_point_branch_scopes s "
         "ON s.vending_point_id=r.vending_point_id AND s.branch_id=r.branch_id "
         "AND s.verified_by=r.requested_by AND s.approved_by=r.reviewed_by "
         "WHERE r.status IN ('approved','revoked') AND s.vending_point_id IS NULL LIMIT 1"),
        ('Ownership rows do not reflect review revocation',
         "SELECT 1 FROM scope_review_requests r JOIN vending_point_branch_scopes s "
         "ON s.vending_point_id=r.vending_point_id AND s.branch_id=r.branch_id "
         "WHERE (r.status='revoked' AND s.revoked_at IS NULL) OR "
         "(r.status='approved' AND s.revoked_at IS NOT NULL) LIMIT 1"),
        ('Ownership proposals have missing audit events',
         "SELECT 1 FROM scope_review_requests r LEFT JOIN scope_review_events e "
         "ON e.review_id=r.id AND e.action='submitted' AND e.actor_id=r.requested_by "
         "WHERE e.id IS NULL LIMIT 1"),
        ('Review decisions have missing audit events',
         "SELECT 1 FROM scope_review_requests r LEFT JOIN scope_review_events e "
         "ON e.review_id=r.id AND e.action=r.status "
         "WHERE r.status IN ('approved','rejected','revoked') AND e.id IS NULL LIMIT 1"),
    )
    problems = []
    for message, query in conditions:
        if conn.execute(text(query)).first() is not None:
            problems.append(message)
    return problems
