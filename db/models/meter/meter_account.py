"""
Module contains the MeterAccount model definition and schema
"""

from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from db.create import db
from datetime import datetime

from db.models.base_model import BaseModel


class MeterAccount(BaseModel, db.Model):
    """
    MeterAccount class for water meters
    """
    __tablename__ = 'meter_accounts'

    
    id = db.Column(db.String(60), primary_key=True)
    meter_number = db.Column(db.String(50), unique=True, nullable=False)
    meter_serial_number = db.Column(db.String(50), unique=True, nullable=False)
    installation_date = db.Column(db.Date, nullable=False)
    billing_start_date = db.Column(db.Date, nullable=False, default=datetime.utcnow)
    rate = db.Column(db.Numeric(10, 4), nullable=False, default=0.0000)
    status = db.Column(db.String(20), nullable=False, default='active')
    current_reading = db.Column(db.Numeric(10, 2), nullable=False, default=0.00)
    last_reading = db.Column(db.Numeric(10, 2), nullable=False, default=0.00)
    last_reading_date = db.Column(db.Date, nullable=True)

    customer_id = db.Column(db.String(60), db.ForeignKey('customers.id'), nullable=True)

    def __init__(self, *args, **kwargs):
        """
        Initialize MeterAccount class
        """
        super().__init__(*args, **kwargs)


class MeterAccountSchema(SQLAlchemyAutoSchema):
    """
    MeterAccountSchema class for serializing and deserializing
    """
    class Meta:
        model = MeterAccount
        load_instance = True
        include_fk = True


MeterAccount.schema = MeterAccountSchema()
