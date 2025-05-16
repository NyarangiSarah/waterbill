"""
This module defines the Company model and schema.
"""
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from db.create import db
from db.models.base_model_methods import BaseModelMethods


class Companys(BaseModelMethods, db.Model):
    """
    Class that defines the structure of a company

    Attributes:
        id: unique id of the company
        name: name of the company
        company_manager_name: name of the company manager
        company_manager_email: email of the company manager
        company_manager_phone: phone number of the company manager
        
    """
    __tablename__ = 'company'
    id = db.Column(db.Integer, primary_key=True, nullable=False, unique=True, index=True, autoincrement=True)
    name = db.Column(db.String(128), nullable=True)
    initials = db.Column(db.String(128), nullable=True)
    motto = db.Column(db.String(128), nullable=True)
    description = db.Column(db.String(128), nullable=True)
    email = db.Column(db.String(128), nullable=True)
    phone = db.Column(db.String(128), nullable=True)
    address = db.Column(db.String(128), nullable=True)
    company_manager_name = db.Column(db.String(128), nullable=True)
    company_manager_phone = db.Column(db.String(128), nullable=True)
    company_manager_email = db.Column(db.String(128), nullable=True)
    attachments = db.Column(db.JSON, nullable=True)
    # branches = db.relationship('Branch', backref='cluster', cascade="all, delete-orphan", lazy=True)

    def __init__(self, *args, **kwargs):
        """
        Initialize a company instance

        Args:
            args: list of arguments
            kwargs: dictionary of arguments

        Returns:
            None
        """
        super().__init__(*args, **kwargs)

    def serialize(self):
        """
        Serializes the company object to a dictionary.

        Returns:
            dict: A dictionary containing the company's attributes
        """
        return {
            'id': self.id,
            'name': self.name,
            'initials': self.initials,
            'motto': self.motto,
            'description': self.description,
            'email': self.email,
            'phone': self.phone,
            'address': self.address,
            'company_manager_name': self.company_manager_name,
            'company_manager_phone': self.company_manager_phone,
            'company_manager_email': self.company_manager_email,
            'attachments': self.attachments
        }


class CompanySchema(SQLAlchemyAutoSchema):
    """
    Marshmallow schema for BaseModel
    """
    class Meta:
        """Meta class for marshmallow schema"""
        model = Companys
        include_relationships = True
        load_instance = True


Companys.schema = CompanySchema()
