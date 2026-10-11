"""Durable throttled, single-use account recovery and session revocation.

Revision ID: 7b71c6d8e2f0
Revises: f42a0916d77c
"""
from alembic import op
import sqlalchemy as sa

revision = '7b71c6d8e2f0'
down_revision = 'f42a0916d77c'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'account_recovery_tokens',
        sa.Column('token_digest', sa.String(64), primary_key=True),
        sa.Column('subject_kind', sa.String(12), nullable=False),
        sa.Column('subject_id', sa.String(60), nullable=False),
        sa.Column('purpose', sa.String(12), nullable=False),
        sa.Column('credential_digest', sa.String(64), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('expires_at', sa.DateTime(), nullable=False),
        sa.Column('used_at', sa.DateTime(), nullable=True),
        sa.CheckConstraint("subject_kind IN ('user', 'client')", name='ck_recovery_kind'),
        sa.CheckConstraint("purpose IN ('invite', 'reset')", name='ck_recovery_purpose'),
        sa.CheckConstraint('expires_at > created_at', name='ck_recovery_expiry'),
    )
    op.create_index('ix_recovery_subject', 'account_recovery_tokens',
                    ['subject_kind', 'subject_id', 'used_at'])
    op.create_table(
        'account_recovery_limits',
        sa.Column('bucket_key', sa.String(64), primary_key=True),
        sa.Column('window_started', sa.DateTime(), nullable=False),
        sa.Column('hits', sa.Integer(), nullable=False),
        sa.CheckConstraint('hits > 0', name='ck_recovery_hits_positive'),
    )
    op.add_column('users', sa.Column('auth_epoch', sa.Integer(), nullable=False, server_default='0'))
    op.add_column('clients', sa.Column('auth_epoch', sa.Integer(), nullable=False, server_default='0'))


def downgrade():
    bind = op.get_bind()
    for table in ('account_recovery_tokens', 'account_recovery_limits'):
        if bind.execute(sa.text(f'SELECT 1 FROM {table} LIMIT 1')).first() is not None:
            raise RuntimeError('Recovery audit/throttle history exists; downgrade denied')
    for table in ('users', 'clients'):
        if bind.execute(sa.text(f'SELECT 1 FROM {table} WHERE auth_epoch <> 0 LIMIT 1')).first() is not None:
            raise RuntimeError('Password changes have invalidated sessions; downgrade denied')
    op.drop_column('clients', 'auth_epoch')
    op.drop_column('users', 'auth_epoch')
    op.drop_table('account_recovery_limits')
    op.drop_index('ix_recovery_subject', table_name='account_recovery_tokens')
    op.drop_table('account_recovery_tokens')
