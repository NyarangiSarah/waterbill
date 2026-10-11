"""
Module contains definition of the user permissions table  that
handles user permissions db transactions
"""
from db.models.admin.permission import Permission, PermissionSchema
from modules.base_utils import BaseUtils
from sqlalchemy import Boolean
from modules.auth.admin_policy import compile_permission_update


class Permissions(BaseUtils):
    """
    This class handles database transactions for the permission model
    """

    def __init__(self):
        """
        Initializes the permissions class
        """
        super().__init__(model=Permission, schema=PermissionSchema)

    def all_permissions(self) -> dict:
        """
        Get all permissions

        Returns:
            dictionary of all permissions initialized to false
        """
        # Boolean SQLAlchemy columns only; reflection over class __dict__
        # also exposes relationships, descriptors, methods and private state.
        return {
            column.name: False
            for column in self.Model.__table__.columns
            if isinstance(column.type, Boolean)
        }

    def new_permissions_depending_on_list(self, list_of_new_permissions):
        """
        Gets all the permissions depending on list. If permission in list then it's value is
        True otherwise it will remain false

        Returns:
            dict of new permissions with the existing in new list marked to true
        """
        return compile_permission_update(self.all_permissions(), list_of_new_permissions)

    def update_permissions(self, user, new_permissions: dict):
        """
        Update the user permissions

        Args:
            user (User): The user whom to update permissions
            new_permissions (dict): dictionary values to be used to update user permissions with values true

        Returns:
            None
        """
        permissions = list(new_permissions.keys())
        self.set_user_permissions(user, permissions)

    def set_user_permissions(self, user, list_permissions_to_set):
        """
        Method updates or creates permissions for a certain user based on permissions in list_permissions_to_set

        Args:
            user (User): user object
            list_permissions_to_set (list): a list of string permissions to set

        Returns:
            None
        """
        # Empty submission means *revoke every permission*, not a no-op.
        # Reject unknown fields before touching an existing database record.
        new_permissions = self.new_permissions_depending_on_list(list_permissions_to_set)
        existing_permissions = self.get(user=user)
        if existing_permissions:
            existing_permissions.update_mult_cols(**new_permissions)
            return
        new_permissions['user'] = user
        self.create(**new_permissions)

    def admin_permissions(self, user):
        """
        Admin permission when creating or updating user to admin

        Returns:
            None
        """
        all_permissions = self.all_permissions()
        permissions = list(all_permissions.keys())
        self.set_user_permissions(user, permissions)

    def bdo_permissions(self, user):
        """
        Creates BDO permissions for a user who is a BDO

        Returns:
            None
        """
        permissions = ['create_loan', 'create_allocations', 'pay_allocations', 'create_member', 'edit_member',
                       'create_group', 'create_meeting', 'update_meeting', 'delete_meeting', 'change_minutes',
                       'live_dashboard', 'monthly_dashboard']
        self.set_user_permissions(user, permissions)

    def cm_permissions(self, user):
        """
        Create the cluster manager permissions

        Returns:
            None
        """
        not_permissions_for_cm = ['admin_page', 'update_permissions', 'create_users', 'update_user_group',
                                  'bm_approval', 'disburse', 'system_settings', 'system_privileges']
        all_permissions = self.all_permissions()
        new_permissions = []
        for permission in all_permissions:
            if permission not in not_permissions_for_cm:
                new_permissions.append(permission)
        self.set_user_permissions(user, new_permissions)

    def bm_permissions(self, user):
        """
        Create branch manager permissions

        Returns:
            None
        """
        not_permissions_for_bm = ['admin_page', 'update_permissions', 'create_users', 'update_user_group',
                                  'cm_approval', 'disburse', 'system_settings', 'system_privileges']
        all_permissions = self.all_permissions()
        new_permissions = []
        for permission in all_permissions:
            if permission not in not_permissions_for_bm:
                new_permissions.append(permission)
        self.set_user_permissions(user, new_permissions)

    def tl_permissions(self, user):
        """
        Create branch manager permissions

        Returns:
            None
        """
        not_permissions_for_tl = ['admin_page', 'update_permissions', 'create_users', 'update_user_group',
                                  'cm_approval', 'disburse', 'system_settings', 'system_privileges']
        all_permissions = self.all_permissions()
        new_permissions = []
        for permission in all_permissions:
            if permission not in not_permissions_for_tl:
                new_permissions.append(permission)
        self.set_user_permissions(user, new_permissions)

    def other_roles_permissions(self, user):
        """
        Create permissions of other user roles

        Returns:
            None
        """
        not_permissions_for_other = ['admin_page', 'update_permissions', 'create_users', 'update_user_group',
                                     'bm_approval', 'cm_approval', 'update_user_group', 'system_settings', 
                                     'system_privileges']
        all_permissions = self.all_permissions()
        new_permissions = []
        for permission in all_permissions:
            if permission not in not_permissions_for_other:
                new_permissions.append(permission)
        self.set_user_permissions(user, new_permissions)

    def determine_permissions(self, user):
        """
        Method will determine the permissions to the role of the user.
        This is during creation of a user or updating the role of a user

        Args:
            user (User): The user object

        Returns:
            None
        """
        roles = {
            'admin': self.admin_permissions,
            'bdo': self.bdo_permissions,
            'tl': self.tl_permissions,
            'bm': self.bm_permissions,
            'cm': self.cm_permissions
        }
        current_role = user.user_group.initials.lower()
        if current_role in roles:
            roles[current_role](user)
        else:
            self.other_roles_permissions(user)
