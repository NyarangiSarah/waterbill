"""Stage 12: retain untrusted Daraja status events without posting payments.

Status callbacks are neither signed by Safaricom nor evidence of cash
settlement. Two strictly append-only audit tables support manual reconciliation.
"""
from alembic import op
import sqlalchemy as sa

revision = 'a12f0b6c9e21'
down_revision = 'e2c4b861c709'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'daraja_status_queries',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('receipt_sha256', sa.String(64), nullable=False),
        sa.Column('merchant_shortcode', sa.String(9), nullable=False),
        sa.Column('originator_conversation_id', sa.String(160), nullable=False, unique=True),
        sa.Column('conversation_id', sa.String(160), nullable=False, unique=True),
        sa.Column('created_at', sa.DateTime, nullable=False),
        sa.Column('expires_at', sa.DateTime, nullable=False),
        sa.Column('state', sa.String(16), nullable=False),
        sa.CheckConstraint("state IN ('pending','result_seen','timeout_seen','conflicted')", name='ck_daraja_query_state'),
        sa.CheckConstraint('expires_at > created_at', name='ck_daraja_query_expiration'),
        sa.CheckConstraint('length(receipt_sha256) = 64', name='ck_daraja_receipt_digest'),
        sa.CheckConstraint('length(merchant_shortcode) >= 5 AND length(merchant_shortcode) <= 9', name='ck_daraja_query_merchant'),
    )
    op.create_index('ix_daraja_query_expiry', 'daraja_status_queries', ['expires_at', 'state'])
    op.create_table(
        'daraja_status_events',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('query_id', sa.String(36), sa.ForeignKey('daraja_status_queries.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('event_kind', sa.String(7), nullable=False),
        sa.Column('payload_sha256', sa.String(64), nullable=False),
        sa.Column('reported_result_code', sa.String(40), nullable=False),
        sa.Column('receipt_sha256', sa.String(64), nullable=False),
        sa.Column('observed_at', sa.DateTime, nullable=False),
        sa.Column('trust_level', sa.String(9), nullable=False, server_default='untrusted'),
        sa.UniqueConstraint('query_id', 'event_kind', 'payload_sha256', name='uq_daraja_query_event_digest'),
        sa.CheckConstraint("event_kind IN ('result','timeout')", name='ck_daraja_event_kind'),
        sa.CheckConstraint("trust_level = 'untrusted'", name='ck_daraja_event_untrusted'),
        sa.CheckConstraint('length(payload_sha256) = 64 AND length(receipt_sha256) = 64', name='ck_daraja_event_hashes'),
    )
    op.create_index('ix_daraja_event_query_time', 'daraja_status_events', ['query_id', 'observed_at'])
    # Provider callback observations are irreversible evidence. Prevent UPDATE
    # and DELETE even if application code accidentally attempts them. Query
    # state is deliberately mutable; event rows are not.
    dialect = op.get_bind().dialect.name
    if dialect == 'sqlite':
        op.execute(sa.text('''CREATE TRIGGER tr_daraja_events_immutable_update
             BEFORE UPDATE ON daraja_status_events BEGIN
             SELECT RAISE(ABORT, 'Daraja audit events are immutable'); END'''))
        op.execute(sa.text('''CREATE TRIGGER tr_daraja_events_immutable_delete
             BEFORE DELETE ON daraja_status_events BEGIN
             SELECT RAISE(ABORT, 'Daraja audit events are immutable'); END'''))
    elif dialect == 'postgresql':
        op.execute(sa.text('''CREATE FUNCTION waterbill_daraja_immutable_event()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'Daraja audit events are immutable'; END
            $$'''))
        op.execute(sa.text('''CREATE TRIGGER tr_daraja_events_immutable_update
            BEFORE UPDATE ON daraja_status_events FOR EACH ROW
            EXECUTE FUNCTION waterbill_daraja_immutable_event()'''))
        op.execute(sa.text('''CREATE TRIGGER tr_daraja_events_immutable_delete
            BEFORE DELETE ON daraja_status_events FOR EACH ROW
            EXECUTE FUNCTION waterbill_daraja_immutable_event()'''))
    else:
        raise RuntimeError('Unsupported database type for immutable Daraja audit')


def downgrade():
    bind = op.get_bind()
    # Audit history may not be silently thrown away by rolling back the app.
    for table in ('daraja_status_events', 'daraja_status_queries'):
        if bind.execute(sa.text('SELECT 1 FROM ' + table + ' LIMIT 1')).first() is not None:
            raise RuntimeError('Cannot discard Daraja status reconciliation audit')
    op.drop_index('ix_daraja_event_query_time', table_name='daraja_status_events')
    op.execute(sa.text('DROP TRIGGER tr_daraja_events_immutable_update ON daraja_status_events'
                       if bind.dialect.name == 'postgresql' else
                       'DROP TRIGGER tr_daraja_events_immutable_update'))
    op.execute(sa.text('DROP TRIGGER tr_daraja_events_immutable_delete ON daraja_status_events'
                       if bind.dialect.name == 'postgresql' else
                       'DROP TRIGGER tr_daraja_events_immutable_delete'))
    op.drop_table('daraja_status_events')
    if bind.dialect.name == 'postgresql':
        op.execute(sa.text('DROP FUNCTION waterbill_daraja_immutable_event()'))
    op.drop_index('ix_daraja_query_expiry', table_name='daraja_status_queries')
    op.drop_table('daraja_status_queries')
