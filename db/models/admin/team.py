"""
Module contains definition for userGroup model definition and userGroup schema schema
"""
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from db.create import db
from db.models.base_model_methods import BaseModelMethods
from db.models.admin.user import UserSchema, User


class Team(BaseModelMethods, db.Model):
    """
    UserGroup class
    """
    __tablename__ = 'teams'
    id = db.Column(db.Integer, primary_key=True, nullable=False,
                   unique=True, index=True, autoincrement=True)
    name = db.Column(db.String(128), nullable=False)
    branch_id = db.Column(db.Integer, db.ForeignKey('branches.id'), nullable=False)
    bdo_users = db.relationship('User', backref='bdos_in_team', lazy=True)

    def __init__(self, *args, **kwargs):
        """
        Initialize Team class
        """
        super().__init__(*args, **kwargs)


class TeamSchema(SQLAlchemyAutoSchema):
    """
    TeamSchema class that will be used for deserializing and serializing
    """
    class Meta:
        """
        Metaclass for TeamSchema
        """
        model = Team
        load_instance = True

    bdo_users = UserSchema(many=True)


Team.schema = TeamSchema()
