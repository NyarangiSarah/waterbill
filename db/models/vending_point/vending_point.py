"""
Module contains the VendingPoint model definition and VendingPoint schema.
"""

from datetime import datetime
import enum
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema

from db.create import db
from db.models.base_model import BaseModel
from db.models.admin.user import UserSchema, User


class VendingPointStatus(enum.Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"


class VendingPoint(BaseModel, db.Model):
    """
    Vending Point class for payment collection points.
    """
    __tablename__ = 'vending_points'

    id = db.Column(db.String(60), primary_key=True)
    vending_point_code = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    location = db.Column(db.String(255), nullable=False)
    vending_manager_name = db.Column(db.String(100), nullable=False)
    vending_manager_phone = db.Column(db.String(15), nullable=False)
    vending_manager_email = db.Column(db.String(128))
    address = db.Column(db.Text, nullable=False)
    establishment_date = db.Column(db.Date, nullable=False)  
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    customers = db.relationship('Customer', backref='vending_point', lazy=True, cascade='all, delete-orphan')


    # Example relationship (if vending points have users assigned)
    # users = db.relationship('User', backref='vending_point', lazy=True)

    def __init__(self, *args, **kwargs):
        """
        Initialize VendingPoint class.
        """
        super().__init__(*args, **kwargs)


class VendingPointSchema(SQLAlchemyAutoSchema):
    """
    VendingPointSchema class for serializing and deserializing.
    """
    class Meta:
        """
        Metaclass for VendingPointSchema.
        """
        model = VendingPoint
        load_instance = True

    users = UserSchema(many=True)


VendingPoint.schema = VendingPointSchema()
