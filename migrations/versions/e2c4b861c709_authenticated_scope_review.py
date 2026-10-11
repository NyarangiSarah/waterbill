"""Stage 10: auditable independent approval workflow, default empty."""
from alembic import op
import sqlalchemy as sa

revision = 'e2c4b861c709'
down_revision = 'b942ae8139c1'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'scope_review_requests',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('vending_point_id', sa.String(60), sa.ForeignKey('vending_points.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('branch_id', sa.Integer, sa.ForeignKey('branches.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('evidence_sha256', sa.String(64), nullable=False),
        sa.Column('requested_by', sa.String(60), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('requested_at', sa.DateTime, nullable=False),
        sa.Column('status', sa.String(10), nullable=False),
        sa.Column('reviewed_by', sa.String(60), sa.ForeignKey('users.id', ondelete='RESTRICT')),
        sa.Column('reviewed_at', sa.DateTime),
        sa.CheckConstraint("status IN ('pending','approved','rejected','revoked')", name='ck_scope_review_status'),
        sa.CheckConstraint('branch_id > 0', name='ck_scope_review_positive_branch'),
        sa.CheckConstraint('length(evidence_sha256) = 64', name='ck_scope_review_evidence'),
        sa.CheckConstraint('reviewed_by IS NULL OR reviewed_by <> requested_by', name='ck_scope_review_independence'),
        sa.CheckConstraint("(status = 'pending' AND reviewed_by IS NULL AND reviewed_at IS NULL) OR "
                           "(status <> 'pending' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)",
                           name='ck_scope_review_decision'),
    )
    op.create_index('ux_scope_one_pending_per_point', 'scope_review_requests', ['vending_point_id'],
                    unique=True, postgresql_where=sa.text("status = 'pending'"),
                    sqlite_where=sa.text("status = 'pending'"))
    op.create_index('ix_scope_review_status_requested', 'scope_review_requests', ['status', 'requested_at'])
    op.create_table(
        'scope_review_events',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('review_id', sa.String(36), sa.ForeignKey('scope_review_requests.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('action', sa.String(12), nullable=False),
        sa.Column('actor_id', sa.String(60), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('occurred_at', sa.DateTime, nullable=False),
        sa.CheckConstraint("action IN ('submitted','approved','rejected','revoked')", name='ck_scope_event_action'),
    )
    op.create_index('ix_scope_event_review_time', 'scope_review_events', ['review_id', 'occurred_at'])
    op.create_table(
        'staging_read_grant_issues',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('operator_id', sa.String(60), sa.ForeignKey('users.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('proof_sha256', sa.String(64), nullable=False, unique=True),
        sa.Column('request_sha256', sa.String(64), nullable=False),
        sa.Column('auth_epoch', sa.Integer, nullable=False),
        sa.Column('issued_at', sa.DateTime, nullable=False),
        sa.Column('expires_at', sa.DateTime, nullable=False),
    )
    op.create_index('ix_stage10_grants_operator_time', 'staging_read_grant_issues', ['operator_id', 'issued_at'])


def downgrade():
    bind = op.get_bind()
    if bind.execute(sa.text('SELECT 1 FROM staging_read_grant_issues LIMIT 1')).first() is not None:
        raise RuntimeError('Cannot discard staging issuance evidence')
    if bind.execute(sa.text('SELECT 1 FROM scope_review_requests LIMIT 1')).first() is not None:
        raise RuntimeError('Cannot discard audited ownership reviews')
    if bind.execute(sa.text('SELECT 1 FROM scope_review_events LIMIT 1')).first() is not None:
        raise RuntimeError('Cannot discard ownership review audit events')
    op.drop_index('ix_stage10_grants_operator_time', table_name='staging_read_grant_issues')
    op.drop_table('staging_read_grant_issues')
    op.drop_index('ix_scope_event_review_time', table_name='scope_review_events')
    op.drop_table('scope_review_events')
    op.drop_index('ix_scope_review_status_requested', table_name='scope_review_requests')
    op.drop_index('ux_scope_one_pending_per_point', table_name='scope_review_requests')
    op.drop_table('scope_review_requests')
