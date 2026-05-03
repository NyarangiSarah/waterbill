from datetime import datetime
import enum
from flask_login import UserMixin
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from db.create import db
from db.models.base_model import BaseModel


class UserRole(enum.Enum):
    SUPERADMIN = "superadmin"
    ADMIN = "admin"
    BILLING_CLERK = "billing_clerk"


class Userx(UserMixin, BaseModel, db.Model):
    """
    User class for water billing system
    """
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True, nullable=False,
                   unique=True, index=True, autoincrement=True)
    full_name = db.Column(db.String(128), nullable=False)
    email = db.Column(db.String(128), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.Enum(UserRole), nullable=False)
    phone_number = db.Column(db.String(15), nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False,
                           default=datetime.utcnow, onupdate=datetime.utcnow)

    # Foreign Key to Team
    team_id = db.Column(db.Integer, db.ForeignKey('teams.id'), nullable=True)

    # Relationship to Team
    # team = db.relationship('Team', backref=db.backref('users', lazy=True))

    def __init__(self, *args, **kwargs):
        """
        Initialize User class
        """
        super().__init__(*args, **kwargs)

    def is_admin(self):
        """
        Check if user has admin or superadmin role
        """
        return self.role in [UserRole.ADMIN, UserRole.SUPERADMIN]


class UserSchema(SQLAlchemyAutoSchema):
    """
    UserSchema class for serializing and deserializing
    """
    class Meta:
        model = Userx
        load_instance = True
        include_fk = True  # so team_id is included in schema


Userx.schema = UserSchema()
