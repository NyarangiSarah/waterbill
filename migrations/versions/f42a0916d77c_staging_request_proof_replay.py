"""Add durable staging request-proof replay protection.

Revision ID: f42a0916d77c
Revises: d591e367a442

This table stores no raw bearer or operator secrets. Its primary key is the
SHA-256 digest of a signed, operation-bound staging proof. No historical rows
are synthesized or attributed to new users.
"""
from alembic import op
import sqlalchemy as sa

revision = 'f42a0916d77c'
down_revision = 'd591e367a442'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'staging_operator_proof_uses',
        sa.Column('fingerprint', sa.String(length=64), primary_key=True),
        sa.Column('operator_id', sa.String(length=60), nullable=False),
        sa.Column('action', sa.String(length=32), nullable=False),
        sa.Column('used_at', sa.DateTime(), nullable=False,
                  server_default=sa.text('CURRENT_TIMESTAMP')),
        sa.CheckConstraint('length(fingerprint) = 64', name='ck_staging_proof_fingerprint'),
        sa.CheckConstraint("action IN ('allocate_payment', 'apply_settlement')",
                           name='ck_staging_proof_action'),
    )
    op.create_index('ix_staging_proof_operator_used', 'staging_operator_proof_uses',
                    ['operator_id', 'used_at'])


def downgrade():
    connection = op.get_bind()
    if connection.execute(sa.text(
            'SELECT 1 FROM staging_operator_proof_uses LIMIT 1')).first() is not None:
        raise RuntimeError('Recorded staging authorizations exist; refusing audit deletion')
    op.drop_index('ix_staging_proof_operator_used', table_name='staging_operator_proof_uses')
    op.drop_table('staging_operator_proof_uses')
