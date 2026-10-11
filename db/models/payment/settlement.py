"""Append-only settlement and full-payment reversal audit records.

There are deliberately no CASCADE deletes: losing a bill, payment or reversal
must never quietly erase the related financial history.
"""
from datetime import datetime

from db.create import db
from db.models.base_model import BaseModel


class SettlementEntry(BaseModel, db.Model):
    __tablename__ = "settlement_entries"

    id = db.Column(db.String(60), primary_key=True)
    payment_id = db.Column(db.String(60), db.ForeignKey("payments.id"), nullable=False)
    bill_id = db.Column(db.String(60), db.ForeignKey("bills.id"), nullable=False)
    entry_type = db.Column(db.String(8), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    operation_key = db.Column(db.String(80), nullable=False, unique=True)
    reverses_entry_id = db.Column(db.String(60), db.ForeignKey("settlement_entries.id"), unique=True)
    actor_id = db.Column(db.String(60), nullable=False)
    recorded_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        db.CheckConstraint("amount > 0", name="ck_settlement_amount_positive"),
        db.CheckConstraint(
            "(entry_type = 'apply' AND reverses_entry_id IS NULL) OR "
            "(entry_type = 'reverse' AND reverses_entry_id IS NOT NULL)",
            name="ck_settlement_entry_shape",
        ),
        db.Index("ix_settlement_payment_bill", "payment_id", "bill_id"),
        db.Index("ix_settlement_bill_recorded", "bill_id", "recorded_at"),
    )


class PaymentReversal(BaseModel, db.Model):
    __tablename__ = "payment_reversals"

    id = db.Column(db.String(60), primary_key=True)
    payment_id = db.Column(db.String(60), db.ForeignKey("payments.id"), nullable=False, unique=True)
    operation_key = db.Column(db.String(80), nullable=False, unique=True)
    reason = db.Column(db.String(250), nullable=False)
    actor_id = db.Column(db.String(60), nullable=False)
    recorded_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
