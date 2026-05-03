"""
Payment model and schema for BillAPP - Updated with consistent enum approach
"""

import uuid
import enum
from datetime import datetime
from marshmallow import fields, validates_schema, ValidationError, EXCLUDE
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from sqlalchemy import Enum, Index, CheckConstraint, UniqueConstraint
from db.models.base_model import BaseModel
from db.create import db


class PaymentStatus(enum.Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    REVERSED = "reversed"
    CANCELLED = "cancelled"


class AllocationStatus(enum.Enum):
    AUTO_ALLOCATED = "auto_allocated"
    PENDING_MANUAL = "pending_manual"
    MANUALLY_ALLOCATED = "manually_allocated"


class Payment(BaseModel, db.Model):
    """
    Payment class for recording customer payments via M-Pesa paybill 4037977
    """
    __tablename__ = 'payments'
    id = db.Column(db.String(60), primary_key=True)  # Also make this consistent
    payment_reference = db.Column(db.String(50), unique=True, nullable=False, index=True)
    
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    payment_date = db.Column(db.DateTime, nullable=False, default=db.func.current_timestamp())
    
    status = db.Column(
    Enum(PaymentStatus, name="paymentstatus"),  # ✅ add name
    nullable=False,
    default=PaymentStatus.PENDING,
    index=True
    )
    
    mpesa_transaction_id = db.Column(db.String(50), nullable=True, index=True)
    mpesa_phone_number = db.Column(db.String(15), nullable=False, index=True)
    account_reference = db.Column(db.String(50), nullable=True)
    paybill_number = db.Column(db.String(10), nullable=False, default='4037977')

    customer_id = db.Column(db.String(60), db.ForeignKey('customers.id'), nullable=True, index=True)
    meter_account_id = db.Column(db.String(60), db.ForeignKey('meter_accounts.id'), nullable=True, index=True)
    bill_id = db.Column(db.String(60), db.ForeignKey('bills.id'), nullable=True)

    allocation_status = db.Column(
    Enum(AllocationStatus, name="allocationstatus"),  # ✅ add name
    nullable=False,
    default=AllocationStatus.PENDING_MANUAL,
    index=True
    )
    allocation_date = db.Column(db.DateTime, nullable=True)
    
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow,
                           onupdate=datetime.utcnow)

    __table_args__ = (
        # Indexes
        Index('idx_payment_mpesa_phone', 'mpesa_phone_number'),
        Index('idx_payment_date_status', 'payment_date', 'status'),
        Index('idx_payment_allocation', 'allocation_status', 'allocation_date'),
        Index('idx_payment_customer_date', 'customer_id', 'payment_date'),
        Index('idx_payment_meter_account', 'meter_account_id', 'payment_date'),
        
        # Constraints
        CheckConstraint('amount > 0', name='check_payment_amount_positive'),
        UniqueConstraint('mpesa_transaction_id', 'status', 
                         name='uq_mpesa_txn_status')
    )

    def __init__(self, *args, **kwargs):
        """
        Initialize Payment class
        """
        if not kwargs.get("payment_reference"):
            kwargs["payment_reference"] = f"PAY-{uuid.uuid4().hex[:8].upper()}"
        super().__init__(*args, **kwargs)


class PaymentSchema(SQLAlchemyAutoSchema):
    """
    PaymentSchema class for serializing and deserializing
    """
    class Meta:
        model = Payment
        load_instance = True
        include_fk = True
        unknown = EXCLUDE

    payment_reference = fields.String(required=False)
    customer_name = fields.Method("get_customer_name")
    meter_number = fields.Method("get_meter_number")
    status = fields.Method("get_status", deserialize="load_status")
    allocation_status = fields.Method("get_allocation_status", deserialize="load_allocation_status")

    def get_customer_name(self, obj):
        return obj.customer.full_name if obj.customer else None

    def get_meter_number(self, obj):
        return obj.meter_account.meter_number if obj.meter_account else obj.account_reference

    def get_status(self, obj):
        return obj.status.value if obj.status else None

    def load_status(self, value):
        if isinstance(value, str):
            return PaymentStatus(value)
        return value

    def get_allocation_status(self, obj):
        return obj.allocation_status.value if obj.allocation_status else None

    def load_allocation_status(self, value):
        if isinstance(value, str):
            return AllocationStatus(value)
        return value

    @validates_schema
    def validate_mpesa_fields(self, data, **kwargs):
        if 'paybill_number' in data and data['paybill_number'] != '4037977':
            raise ValidationError("Invalid paybill number. Must be 4037977 for BillAPP")


class PaymentCreateSchema(PaymentSchema):
    class Meta(PaymentSchema.Meta):
        exclude = ['id', 'created_at', 'updated_at', 'allocation_date']


class PaymentUpdateSchema(PaymentSchema):
    class Meta(PaymentSchema.Meta):
        exclude = ['id', 'payment_reference', 'mpesa_transaction_id', 'created_at']


class PaymentListSchema(PaymentSchema):
    class Meta(PaymentSchema.Meta):
        fields = [
            'id', 'payment_reference', 'amount', 'payment_date', 'status',
            'mpesa_phone_number', 'allocation_status', 'customer_name', 'meter_number'
        ]


# Schema singletons for quick use
Payment.schema = PaymentSchema()
Payment.create_schema = PaymentCreateSchema()
Payment.update_schema = PaymentUpdateSchema()
Payment.list_schema = PaymentListSchema()

# Add relationships after the Payment class definition
Payment.customer = db.relationship('Customer', backref='payments', lazy=True)
Payment.meter_account = db.relationship('MeterAccount', backref='payments', lazy=True)
Payment.bill = db.relationship('Bill', backref='payments', lazy=True)