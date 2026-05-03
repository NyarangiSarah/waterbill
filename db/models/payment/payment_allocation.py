"""
Module contains the PaymentAllocation model definition and schema
"""

import enum
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from db.create import db
from db.models.base_model import BaseModel


class AllocationType(enum.Enum):
    BILL_PAYMENT = "bill_payment"
    ADVANCE_PAYMENT = "advance_payment"
    DEPOSIT = "deposit"
    PENALTY = "penalty"
    RECONNECTION_FEE = "reconnection_fee"


class PaymentAllocation(BaseModel, db.Model):
    """
    PaymentAllocation class for allocating payments to bills
    """
    __tablename__ = 'payment_allocations'

    id = db.Column(db.String(60), primary_key=True)  # Also make this consistent
    
    allocation_type = db.Column(db.Enum(AllocationType), nullable=False)
    allocated_amount = db.Column(db.Numeric(10, 2), nullable=False)
    allocation_date = db.Column(db.DateTime, nullable=False, default=db.func.current_timestamp())

    payment_id = db.Column(db.String(60), db.ForeignKey('payments.id'), nullable=True)
    bill_id = db.Column(db.String(60), db.ForeignKey('bills.id'), nullable=False)
    meter_account_id = db.Column(db.String(60), db.ForeignKey('meter_accounts.id'), nullable=True)

    def __init__(self, *args, **kwargs):
        """
        Initialize PaymentAllocation class
        """
        super().__init__(*args, **kwargs)


class PaymentAllocationSchema(SQLAlchemyAutoSchema):
    """
    PaymentAllocationSchema class for serializing and deserializing
    """
    class Meta:
        model = PaymentAllocation
        load_instance = True


PaymentAllocation.schema = PaymentAllocationSchema()
