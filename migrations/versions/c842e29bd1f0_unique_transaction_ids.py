"""Enforce payment transaction idempotency across status transitions.

Revision ID: c842e29bd1f0
Revises: 3cf0a788b0b8

PREDEPLOYMENT: Take a database backup and resolve all duplicate non-NULL
mpesa_transaction_id values. This migration fails if duplicates are present;
it never silently deletes or merges financial transaction records.
"""

from alembic import op
import sqlalchemy as sa

revision = "c842e29bd1f0"
down_revision = "3cf0a788b0b8"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    duplicates = connection.execute(sa.text(
        "SELECT mpesa_transaction_id, COUNT(*) AS n FROM payments "
        "WHERE mpesa_transaction_id IS NOT NULL "
        "GROUP BY mpesa_transaction_id HAVING COUNT(*) > 1 LIMIT 1"
    )).first()
    if duplicates is not None:
        raise RuntimeError(
            "Resolve duplicate M-Pesa transaction IDs before applying this migration"
        )
    with op.batch_alter_table("payments") as batch_op:
        batch_op.drop_constraint("uq_mpesa_txn_status", type_="unique")
        batch_op.create_unique_constraint("uq_mpesa_transaction_id", ["mpesa_transaction_id"])


def downgrade():
    with op.batch_alter_table("payments") as batch_op:
        batch_op.drop_constraint("uq_mpesa_transaction_id", type_="unique")
        batch_op.create_unique_constraint(
            "uq_mpesa_txn_status", ["mpesa_transaction_id", "status"]
        )
