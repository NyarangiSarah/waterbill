"""ORM mirror of the Stage 5 signed-operation replay register."""
from db.create import db


class StagingOperatorProofUse(db.Model):
    __tablename__ = 'staging_operator_proof_uses'
    fingerprint = db.Column(db.String(64), primary_key=True)
    operator_id = db.Column(db.String(60), nullable=False)
    action = db.Column(db.String(32), nullable=False)
    used_at = db.Column(db.DateTime, nullable=False, server_default=db.func.current_timestamp())
    __table_args__ = (
        db.CheckConstraint('length(fingerprint) = 64', name='ck_staging_proof_fingerprint'),
        db.CheckConstraint("action IN ('allocate_payment', 'apply_settlement')",
                           name='ck_staging_proof_action'),
        db.Index('ix_staging_proof_operator_used', 'operator_id', 'used_at'),
    )
