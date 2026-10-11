"""Stage 9: approved vending-point/branch relationships for *one-record* reads.

Nothing in this module infers ownership from address, name, phone, or client
input. Only a separately reviewed mapping in the database permits a scoped
lookup. The mapping is deliberately empty after migration. Customer listing,
finance/reporting and ALL write routes remain on their existing strict gates.

The SQL statement holds the branch condition and customer selection together;
callers must not first check branch ownership then do an unrestricted fetch.
"""
from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, and_, select


class ScopeDenied(ValueError):
    """Invalid or unauthorized resource request (never expose tenant details)."""


# Kept as SQLAlchemy Core to avoid importing the Flask application to build
# a read-only scope query. The Alembic revision owns the actual constraints.
branch_scopes = Table(
    'vending_point_branch_scopes', MetaData(),
    Column('vending_point_id', String(60), primary_key=True),
    Column('branch_id', Integer, nullable=False),
    Column('evidence_sha256', String(64), nullable=False),
    Column('verified_by', String(60), nullable=False),
    Column('approved_by', String(60), nullable=False),
    Column('approved_at', DateTime, nullable=False),
    Column('revoked_at', DateTime, nullable=True),
)


def _utc_naive(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc).replace(tzinfo=None)
    if not isinstance(value, datetime):
        raise ScopeDenied('Invalid scope clock')
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def scoped_customer_ids(customer_table: Table, *, branch_id: int,
                        customer_number: str, at: datetime | None = None):
    """A *single SELECT* for customer IDs within a two-person-approved branch.

    All conditions live inside the SQL query, not in a post-fetch Python check.
    A branch-less user or missing/revoked/expired/future mapping returns no
    customer rows. Only use this with a verified operator (separate gate).
    """
    if type(branch_id) is not int or branch_id <= 0:
        raise ScopeDenied('Verified operator branch required')
    if (not isinstance(customer_number, str) or
            not 1 <= len(customer_number) <= 60 or
            customer_number != customer_number.strip() or
            any(ord(ch) < 32 for ch in customer_number)):
        raise ScopeDenied('Invalid customer identifier')
    instant = _utc_naive(at)
    c, s = customer_table.c, branch_scopes.c
    return (select(c.id)
            .select_from(customer_table.join(branch_scopes,
                       c.vending_point_id == s.vending_point_id))
            .where(and_(c.customer_number == customer_number,
                        s.branch_id == branch_id,
                        s.approved_at <= instant,
                        s.revoked_at.is_(None),
                        s.verified_by != s.approved_by)))


def scope_integrity_errors(connection) -> list[str]:
    """Read-only audit: never repair ownership evidence automatically."""
    from sqlalchemy import text
    problems = []
    # Existence/column/index/FK checks belong to deploy_preflight. These SELECTs
    # detect corrupt or manually imported data even if constraints were disabled.
    statements = (
        ('A branch ownership approval is self-reviewed',
         'SELECT 1 FROM vending_point_branch_scopes '
         'WHERE verified_by = approved_by LIMIT 1'),
        ('A branch ownership approval has missing audit evidence',
         'SELECT 1 FROM vending_point_branch_scopes '
         'WHERE evidence_sha256 IS NULL OR length(evidence_sha256) <> 64 '
         'OR approved_at IS NULL LIMIT 1'),
        ('A branch ownership approval has inconsistent revocation time',
         'SELECT 1 FROM vending_point_branch_scopes '
         'WHERE revoked_at IS NOT NULL AND revoked_at < approved_at LIMIT 1'),
        ('A branch ownership approval references an unknown vending point',
         'SELECT 1 FROM vending_point_branch_scopes s LEFT JOIN vending_points v '
         'ON v.id = s.vending_point_id WHERE v.id IS NULL LIMIT 1'),
        ('A branch ownership approval references an unknown branch',
         'SELECT 1 FROM vending_point_branch_scopes s LEFT JOIN branches b '
         'ON b.id = s.branch_id WHERE b.id IS NULL LIMIT 1'),
    )
    for message, query in statements:
        if connection.execute(text(query)).first() is not None:
            problems.append(message)
    return problems
