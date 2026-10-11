"""Add append-only payment-to-bill ledger and payment reversal audit events.

Revision ID: d591e367a442
Revises: c842e29bd1f0

Predeploy: Back up the database. Existing payments, bills and the older
payment_allocations table remain unchanged. The service rejects any account
whose historical balances cannot be accounted for by the new ledger; you must
perform a separately reviewed, evidence-backed migration for such accounts.
Do NOT insert synthetic settlement rows to force a balance match.
"""
from alembic import op
import sqlalchemy as sa

revision = "d591e367a442"
down_revision = "c842e29bd1f0"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "settlement_entries",
        sa.Column("id", sa.String(length=60), primary_key=True),
        sa.Column("payment_id", sa.String(length=60),
                  sa.ForeignKey("payments.id"), nullable=False),
        sa.Column("bill_id", sa.String(length=60), sa.ForeignKey("bills.id"), nullable=False),
        sa.Column("entry_type", sa.String(length=8), nullable=False),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False),
        sa.Column("operation_key", sa.String(length=80), nullable=False, unique=True),
        sa.Column("reverses_entry_id", sa.String(length=60),
                  sa.ForeignKey("settlement_entries.id"), nullable=True, unique=True),
        sa.Column("actor_id", sa.String(length=60), nullable=False),
        sa.Column("recorded_at", sa.DateTime(), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.CheckConstraint("amount > 0", name="ck_settlement_amount_positive"),
        sa.CheckConstraint(
            "(entry_type = 'apply' AND reverses_entry_id IS NULL) OR "
            "(entry_type = 'reverse' AND reverses_entry_id IS NOT NULL)",
            name="ck_settlement_entry_shape"),
    )
    op.create_index("ix_settlement_payment_bill", "settlement_entries",
                    ["payment_id", "bill_id"])
    op.create_index("ix_settlement_bill_recorded", "settlement_entries",
                    ["bill_id", "recorded_at"])
    op.create_table(
        "payment_reversals",
        sa.Column("id", sa.String(length=60), primary_key=True),
        sa.Column("payment_id", sa.String(length=60),
                  sa.ForeignKey("payments.id"), nullable=False, unique=True),
        sa.Column("operation_key", sa.String(length=80), nullable=False, unique=True),
        sa.Column("reason", sa.String(length=250), nullable=False),
        sa.Column("actor_id", sa.String(length=60), nullable=False),
        sa.Column("recorded_at", sa.DateTime(), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP")),
    )


def downgrade():
    connection = op.get_bind()
    for table in ("settlement_entries", "payment_reversals"):
        count = connection.execute(sa.text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
        if count:
            raise RuntimeError("Financial audit records exist; refusing destructive downgrade")
    op.drop_table("payment_reversals")
    op.drop_index("ix_settlement_bill_recorded", table_name="settlement_entries")
    op.drop_index("ix_settlement_payment_bill", table_name="settlement_entries")
    op.drop_table("settlement_entries")
