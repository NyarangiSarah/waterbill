"""
Module contains definition for userGroup model definition and userGroup schema schema
"""
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from db.create import db
from db.models.base_model_methods import BaseModelMethods
from db.models.admin.user import UserSchema, User


class UserGroup(BaseModelMethods, db.Model):
    """
    UserGroup class
    """
    __tablename__ = 'user_groups'
    id = db.Column(db.Integer, primary_key=True, nullable=False,
                   unique=True, index=True, autoincrement=True)
    initials = db.Column(db.String(128), nullable=False)
    name = db.Column(db.String(128), nullable=False)
    users = db.relationship('User', backref='user_group', lazy=True)

    def __init__(self, *args, **kwargs):
        """
        Initialize UserGroup class
        """
        super().__init__(*args, **kwargs)


class UserGroupSchema(SQLAlchemyAutoSchema):
    """
    UserGroupSchema class that will be used for deserializing and serializing
    """
    class Meta:
        """
        Metaclass for UserGroupSchema
        """
        model = UserGroup
        load_instance = True

    users = UserSchema(many=True)


UserGroup.schema = UserGroupSchema()
