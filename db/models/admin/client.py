"""
Module contains the Client model definition and client schema.
"""
from typing import Union
from db.create import db
from db.models.base_model import BaseModel
from flask_login import UserMixin, current_user
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from modules.utils.time import get_current_formatted_date


class Client(UserMixin, BaseModel, db.Model):
    """
    Client class
    """
    __tablename__ = 'clients'
    name = db.Column(db.String(128), nullable=True)
    email = db.Column(db.String(128), nullable=False, unique=True)
    phone = db.Column(db.String(128), nullable=False, unique=True)
    id_no = db.Column(db.Integer, nullable=True)

    passport_img = db.Column(db.String(128), nullable=True)

    active_inactive_status = db.Column(db.String(128), nullable=True)
    password = db.Column(db.String(999), nullable=False)
    client_verified = db.Column(db.Boolean, nullable=False, default=False)


    has_reset_password = db.Column(db.Boolean, nullable=True, default=False)
    auth_epoch = db.Column(db.Integer, nullable=False, default=0, server_default="0")

    def __init__(self, *args, **kwargs):
        """
        Initialize a Client instance

        Args:
            args: list of arguments
            kwargs: dictionary of arguments

        Returns:
            None
        """
        super().__init__(model = Client, *args, **kwargs)

    @property
    def recommendations(self) -> dict:
        """
        Returns a list of recommendations for the client

        Returns:
            list: List of recommendations
        """
        return {
            'date': get_current_formatted_date(),
        }
    def get_all(self, limit: int = 0, order_by=None, **kwargs: Union[str, int]):
        """
        Get all clients, filtering by branch if necessary
        """
        if not current_user or current_user.is_anonymous:
            return []


        return super().get_all(limit=limit, order_by=order_by, **kwargs)

class ClientSchema(SQLAlchemyAutoSchema):
    """
    Defines the schema for the Client class to be used in serialization and deserialization
    """
    class Meta:
        """
        Metaclass for the ClientSchema
        """
        model = Client
        load_instance = True
        # Password hashes are credentials, never API/session representation data.
        exclude = ('password',)


Client.schema = ClientSchema()
