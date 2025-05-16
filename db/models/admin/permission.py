"""
Module defines the class model and schema that will be
used to handle user permissions
"""
from db.create import db
from db.models.base_model import BaseModel
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema


class Permission(BaseModel, db.Model):
    """
    Defines permission model
    """
    __tablename__ = 'permissions'
    user_id = db.Column(db.String(60), db.ForeignKey('users.id'), nullable=True)

    # Loan permissions
    create_loan = db.Column(db.Boolean, nullable=False, default=False)
    bm_approval = db.Column(db.Boolean, nullable=False, default=False)
    cm_approval = db.Column(db.Boolean, nullable=False, default=False)
    disburse = db.Column(db.Boolean, nullable=False, default=False)
    update_loan = db.Column(db.Boolean, nullable=False, default=False)

    # Allocations permissions
    create_allocations = db.Column(db.Boolean, nullable=False, default=False)
    pay_allocations = db.Column(db.Boolean, nullable=False, default=False)
    delete_allocations = db.Column(db.Boolean, nullable=False, default=False)

    # Member permissions
    create_member = db.Column(db.Boolean, nullable=False, default=False)
    edit_member = db.Column(db.Boolean, nullable=False, default=False)
    appraise_member = db.Column(db.Boolean, nullable=True, default=False)
    change_credit_limit = db.Column(db.Boolean, nullable=False, default=False)
    issue_credit = db.Column(db.Boolean, nullable=False, default=False)
    issue_debit = db.Column(db.Boolean, nullable = False, default = False)
    retire_member = db.Column(db.Boolean, nullable=False, default=False)
    use_collateral = db.Column(db.Boolean, nullable=False, default=False)
    collateral_withdrawal = db.Column(db.Boolean, nullable=False, default=False)

    # Group permissions
    create_group = db.Column(db.Boolean, nullable=False, default=False)
    update_group = db.Column(db.Boolean, nullable=False, default=False)

    # Meetings permissions
    create_meeting = db.Column(db.Boolean, nullable=False, default=False)
    update_meeting = db.Column(db.Boolean, nullable=False, default=False)
    delete_meeting = db.Column(db.Boolean, nullable=False, default=False)
    change_minutes = db.Column(db.Boolean, nullable=False, default=False)

    # Administration privileges
    create_users = db.Column(db.Boolean, nullable=False, default=False)
    branches_clusters = db.Column(db.Boolean, nullable=False, default=False)
    update_user_group = db.Column(db.Boolean, nullable=False, default=False)
    create_product = db.Column(db.Boolean, nullable=False, default=False)
    update_product = db.Column(db.Boolean, nullable=False, default=False)

    # Pages permissions
    admin_page = db.Column(db.Boolean, nullable=False, default=False)
    update_permissions = db.Column(db.Boolean, nullable=False, default=False)
    access_all_groups = db.Column(db.Boolean, nullable=False, default=False)
    accounts_module = db.Column(db.Boolean, nullable=False, default=False)
    live_dashboard = db.Column(db.Boolean, nullable=False, default=False)
    monthly_dashboard = db.Column(db.Boolean, nullable=False, default=False)

    # Data privileges
    all_branches_data = db.Column(db.Boolean, nullable=False, default=False)

    # system privileges
    system_settings = db.Column(db.Boolean, nullable=True, default=False)
    system_privileges = db.Column(db.Boolean, nullable=True, default=False)

    def __init__(self, *args, **kwargs):
        """
        Initializes the permission model
        """
        super().__init__(*args, **kwargs)


class PermissionSchema(SQLAlchemyAutoSchema):
    """
    Class defines the permissions schema for the permission model
    """

    class Meta:
        """
        Metaclass for UserGroupSchema
        """
        model = Permission
        load_instance = True


Permission.schema = PermissionSchema()
