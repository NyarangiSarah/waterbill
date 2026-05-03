"""
Module contains the Bill model definition and schema
"""

from datetime import date
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from db.create import db
from db.models.base_model import BaseModel


class Bill(BaseModel, db.Model):
    """
    Bill class for water bills
    """
    __tablename__ = 'bills'

    id = db.Column(db.String(60), primary_key=True)
    bill_number = db.Column(db.String(50), unique=True, nullable=False)
    billing_period = db.Column(db.String(50), nullable=False)
    bill_type = db.Column(db.String(20), nullable=False)

    previous_reading = db.Column(db.Numeric(10, 2), nullable=False)
    current_reading = db.Column(db.Numeric(10, 2), nullable=False)
    consumption = db.Column(db.Numeric(10, 2), nullable=False)

    amount_brought_forward = db.Column(db.Numeric(10, 2), nullable=False, default=0.00)
    water_charges = db.Column(db.Numeric(10, 2), nullable=False)
    total_amount = db.Column(db.Numeric(10, 2), nullable=False)

    amount_paid = db.Column(db.Numeric(10, 2), nullable=False, default=0.00)
    outstanding_due = db.Column(db.Numeric(10, 2), nullable=False, default=0.00)

    bill_date = db.Column(db.Date, nullable=False, default=date.today)
    status = db.Column(db.String(20), nullable=False, default='sent')

    meter_account_id = db.Column(db.String(60), db.ForeignKey('meter_accounts.id'), nullable=False)
    meter_reading_id = db.Column(db.String(60), db.ForeignKey('meter_readings.id'), nullable=False)

    # created_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)

    def __init__(self, *args, **kwargs):
        """
        Initialize Bill class
        """
        super().__init__(*args, **kwargs)


class BillSchema(SQLAlchemyAutoSchema):
    """
    BillSchema class for serializing and deserializing
    """
    class Meta:
        model = Bill
        load_instance = True


Bill.schema = BillSchema()
