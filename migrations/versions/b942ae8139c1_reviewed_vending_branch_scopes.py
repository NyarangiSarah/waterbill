"""Empty, evidence-backed, two-person-approved vending-point branch scopes.

Revision ID: b942ae8139c1
Revises: 7b71c6d8e2f0

No records are populated or inferred by this migration. A separate authorized
human data-mapping review is mandatory before branch-scoped reads can work.
"""
from alembic import op
import sqlalchemy as sa

revision = 'b942ae8139c1'
down_revision = '7b71c6d8e2f0'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'vending_point_branch_scopes',
        sa.Column('vending_point_id', sa.String(60),
                  sa.ForeignKey('vending_points.id', ondelete='RESTRICT'), primary_key=True),
        sa.Column('branch_id', sa.Integer(),
                  sa.ForeignKey('branches.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('evidence_sha256', sa.String(64), nullable=False),
        sa.Column('verified_by', sa.String(60),
                  sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('approved_by', sa.String(60),
                  sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('approved_at', sa.DateTime(), nullable=False),
        sa.Column('revoked_at', sa.DateTime(), nullable=True),
        sa.CheckConstraint('verified_by <> approved_by', name='ck_scope_independent_approval'),
        sa.CheckConstraint('branch_id > 0', name='ck_scope_positive_branch'),
        sa.CheckConstraint('length(evidence_sha256) = 64', name='ck_scope_evidence_digest'),
        sa.CheckConstraint('revoked_at IS NULL OR revoked_at >= approved_at',
                           name='ck_scope_revocation_order'),
    )
    op.create_index('ix_scope_branch_active', 'vending_point_branch_scopes',
                    ['branch_id', 'revoked_at'])


def downgrade():
    # Destructive downgrades can remove the only durable ownership audit.
    bind = op.get_bind()
    if bind.execute(sa.text('SELECT 1 FROM vending_point_branch_scopes LIMIT 1')).first() is not None:
        raise RuntimeError('Cannot discard reviewed branch ownership mappings')
    op.drop_index('ix_scope_branch_active', table_name='vending_point_branch_scopes')
    op.drop_table('vending_point_branch_scopes')
