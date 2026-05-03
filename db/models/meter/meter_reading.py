"""
Module contains the MeterReading model definition and schema
"""

from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from db.create import db
from db.models.base_model import BaseModel


class MeterReading(BaseModel, db.Model):
    """
    MeterReading class for recording water consumption
    """
    __tablename__ = 'meter_readings'

    id = db.Column(db.String(60), primary_key=True)
    reading_date = db.Column(db.Date, nullable=False)
    current_reading = db.Column(db.Numeric(10, 2), nullable=True)  # Made nullable for manual amount cases
    previous_reading = db.Column(db.Numeric(10, 2), nullable=True)  # Made nullable for manual amount cases
    consumption = db.Column(db.Numeric(10, 2), nullable=True)  # Made nullable for manual amount cases
    amount = db.Column(db.Numeric(10, 2), nullable=True)  # Manual amount when reading is not available
    reading_method = db.Column(db.String(20), nullable=False, default='actual')  # 'actual', 'estimated', 'manual'
    photo_evidence = db.Column(db.String(255), nullable=True)
    is_validated = db.Column(db.Boolean, nullable=False, default=False)
    validation_date = db.Column(db.DateTime, nullable=True)
    # notes = db.Column(db.Text, nullable=True)  # Added for recording reasons when using manual amount

    meter_account_id = db.Column(db.String(60), db.ForeignKey('meter_accounts.id'), nullable=True)

    __table_args__ = (
        db.UniqueConstraint('meter_account_id', 'reading_date', name='unique_meter_reading_date'),
        # Add a check constraint to ensure either consumption or amount is provided
        db.CheckConstraint(
            '(consumption IS NOT NULL) OR (amount IS NOT NULL)',
            name='check_consumption_or_amount'
        ),
    )

    def __init__(self, *args, **kwargs):
        """
        Initialize MeterReading class
        """
        super().__init__(*args, **kwargs)

    @property
    def billing_amount(self):
        """
        Returns the amount to be used for billing
        Prioritizes manual amount over calculated consumption
        """
        return self.amount if self.amount is not None else self.consumption

    def calculate_consumption(self):
        """
        Calculate consumption from current and previous readings
        Only if both readings are available
        """
        if self.current_reading is not None and self.previous_reading is not None:
            self.consumption = self.current_reading - self.previous_reading
        return self.consumption


class MeterReadingSchema(SQLAlchemyAutoSchema):
    """
    MeterReadingSchema class for serializing and deserializing
    """
    class Meta:
        model = MeterReading
        load_instance = True
        include_fk = True


MeterReading.schema = MeterReadingSchema()