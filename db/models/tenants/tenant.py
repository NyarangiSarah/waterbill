# from typing import Union
# from db.create import db
# from db.models.base_model import BaseModel
# from flask_login import current_user, UserMixin
# from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
# from modules.utils.time import get_current_formatted_date
# from db.models.properties.property import Property


# class Tenant(UserMixin, BaseModel, db.Model):
#     """
#     Tenant class
#     """
#     __tablename__ = 'tenants'

#     # Tenant ID (inherited from BaseModel)
#     id = db.Column(db.String(60), primary_key=True)  # Explicitly declared for clarity

#     name = db.Column(db.String(128), nullable=False)
#     email = db.Column(db.String(128), nullable=False, unique=True)
#     id_no = db.Column(db.Integer, nullable=False, unique=True)
#     phone = db.Column(db.String(128), nullable=False, unique=True)  # Primary contact
#     referee_name = db.Column(db.String(128), nullable=False)
#     referee_contact = db.Column(db.String(128), nullable=False)
#     gender = db.Column(db.String(10), nullable=False)
#     lease_start = db.Column(db.Date, nullable=False)
#     lease_end = db.Column(db.Date, nullable=False)

#     # Property association
#     property_name = db.Column(db.String(128), nullable=False)
#     property_id = db.Column(db.String(60), db.ForeignKey('properties.id'), nullable=False)
#     related_property = db.relationship('Property', backref='tenants')

# def __init__(self, *args, **kwargs):
#         """
#         Initialize a tenants instance

#         Args:
#             args: list of arguments
#             kwargs: dictionary of argumentss

#         Returns:
#             None
#         """
#         super().__init__(*args, **kwargs)

# class TenantSchema(SQLAlchemyAutoSchema):
#     """
#     Defines the schema for the Tenant class for serialization and deserialization
#     """
#     class Meta:
#         model = Tenant
#         load_instance = True


# Tenant.schema = TenantSchema()
