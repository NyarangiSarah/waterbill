"""
Module contains the User model definition and user schema.
"""
from typing import Union
from db.create import db
from db.models.base_model import BaseModel
from flask_login import UserMixin, current_user
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from modules.utils.time import get_current_formatted_date
from db.models.admin.permission import Permission


class User(UserMixin, BaseModel, db.Model):
    """
    User class
    """
    __tablename__ = 'users'
    name = db.Column(db.String(128), nullable=False)
    email = db.Column(db.String(128), nullable=False, unique=True)
    phone = db.Column(db.String(128), nullable=False, unique=True)
    id_no = db.Column(db.Integer, nullable=False)
    nssf_no = db.Column(db.String(128), nullable=True)
    nhif_no = db.Column(db.String(128), nullable=True)
    passport_img = db.Column(db.String(128), nullable=True)
    active_inactive_status = db.Column(db.String(128), nullable=True)
    # user_type = db.Column(db.String(128), nullable=False)
    password = db.Column(db.String(999), nullable=False)
    # email_verified = db.Column(db.Boolean, nullable=False, default=False)
    user_verified = db.Column(db.Boolean, nullable=False, default=False)

    # relationships
    branch_id = db.Column(db.Integer, db.ForeignKey('branches.id'), nullable=True)
    user_group_id = db.Column(db.Integer, db.ForeignKey('user_groups.id'), nullable=False)
    team_id = db.Column(db.Integer, db.ForeignKey('teams.id'), nullable=True)

    permissions = db.relationship('Permission', backref='user', lazy=True,
                                  cascade='all, delete-orphan', uselist=False)
    has_reset_password = db.Column(db.Boolean, nullable=True, default=False)
    auth_epoch = db.Column(db.Integer, nullable=False, default=0, server_default="0")

    def __init__(self, *args, **kwargs):
        """
        Initialize a User instance

        Args:
            args: list of arguments
            kwargs: dictionary of arguments

        Returns:
            None
        """
        super().__init__(model = User, *args, **kwargs)

    @property
    def recommendations(self) -> dict:
        """
        Returns a list of recommendations for the user

        Returns:
            list: List of recommendations
        """
        return {
            'date': get_current_formatted_date(),
        }
    def get_all(self, limit: int = 0, order_by=None, **kwargs: Union[str, int]):
        """
        Get all users, filtering by branch if necessary
        """
        if not current_user or current_user.is_anonymous:
            return []

        user_permissions = current_user.permissions
        can_access_all_branches_data = user_permissions and user_permissions.all_branches_data

        if not can_access_all_branches_data:
            kwargs['branch_id'] = current_user.branch_id

        return super().get_all(limit=limit, order_by=order_by, **kwargs)
    def is_admin(self):
        """Check if user is an admin"""
        return self.user_group in ['admin', 'super_admin'] 

class UserSchema(SQLAlchemyAutoSchema):
    """
    Defines the schema for the User class to be used in serialization and deserialization
    """
    class Meta:
        """
        Metaclass for the UserSchema
        """
        model = User
        load_instance = True
        # Password hashes are credentials, never API/session representation data.
        exclude = ('password',)


User.schema = UserSchema()
