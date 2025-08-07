"""
Module contains the Property model definition and property schema.
"""

from typing import Union
from db.create import db
from db.models.base_model import BaseModel
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema


class Property(BaseModel, db.Model):
    """
    Property class representing a Property.
    """
    __tablename__ = 'properties'

    id = db.Column(db.String(60), primary_key=True)

    property_name = db.Column(db.String(128), nullable=False)
    property_function = db.Column(db.String(64), nullable=False)
    price = db.Column(db.Float, nullable=False)
    deposit_terms = db.Column(db.String(64), nullable=False)
    landlord_phone = db.Column(db.String(20), nullable=False)
    referee_phone = db.Column(db.String(20), nullable=False)

    identity_lr_number = db.Column(db.String(64))
    size = db.Column(db.String(64))
    floors = db.Column(db.Integer)
    units = db.Column(db.Integer)

    county = db.Column(db.String(64))
    town = db.Column(db.String(64))
    road = db.Column(db.String(128))
    landmark = db.Column(db.String(128))

    gis_location = db.Column(db.String(64))
    tenure = db.Column(db.String(64))

    fiber_optics = db.Column(db.String(32))
    power_backup = db.Column(db.String(32))
    water = db.Column(db.Integer)
    waste_management = db.Column(db.String(32))
    waste_fee = db.Column(db.Float)
    parking = db.Column(db.String(32))
    nearest_network_type = db.Column(db.String(32))

    landlord_name = db.Column(db.String(128))
    referee_name = db.Column(db.String(128))

    commercial_deposit = db.Column(db.Float)
    residential_deposit = db.Column(db.Float)

    Image = db.Column(db.Text)   # Can be a JSON string or comma-separated list of image URLs
    videos = db.Column(db.Text)  # Optional: JSON or comma-separated list of video URLs

def __init__(self, *args, **kwargs):
        """
        Initialize a property instance

        Args:
            args: list of arguments
            kwargs: dictionary of arguments

        Returns:
            None
        """
        super().__init__(*args, **kwargs)


class PropertySchema(SQLAlchemyAutoSchema):
    """
    Defines the schema for the Property class.
    """
    class Meta:
        model = Property
        load_instance = True


# Assign the schema to the class for easy reference
Property.schema = PropertySchema()
