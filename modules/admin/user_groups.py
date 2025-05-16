"""
Contains methods for user group table operations
"""
from modules.base_utils import BaseUtils
from db.models.admin.user_group import UserGroup, UserGroupSchema
from modules.admin.users import Users


class UserGroups(BaseUtils):
    """
    Contains methods to handle user groups db operations
    """

    def __init__(self):
        """
        Constructor
        """
        super().__init__(model=UserGroup, schema=UserGroupSchema)

    @staticmethod
    def serialize_one(user_group: UserGroup) -> dict:
        """
        Serialize one user group

        Args:
            user_group: A UserGroup object

        Returns:
            A serialized user group
        """
        users = user_group.users
        users_table = Users()
        serialized_users = users_table.serialize_many(users)
        serialized_user_group = user_group.serialize()
        serialized_user_group['users'] = serialized_users
        return serialized_user_group

    def serialize_many(self, user_groups: list) -> list:
        """
        Serialize many user groups

        Args:
            user_groups: A list of UserGroup objects

        Returns:
            A list of serialized user groups
        """
        data = [self.serialize_one(user_group) for user_group in user_groups]
        return data

    def get_all_and_serialize(self):
        """
        Get all user groups and serialize them
        """
        user_groups = self.get_all()
        serialized_user_groups = self.serialize_many(user_groups)
        return serialized_user_groups

    def add_user_group(self, data: dict) -> dict:
        """
        Add a user group to the database

        Args:
            data: A dictionary containing the user group data

        Returns:
            A dictionary containing the user group data
        """
        data = {
            'name': data['name'],
            'initials': data['initials'].upper(),
        }
        existing = self.Model.query.filter(self.Model.initials == data['initials'].upper()).first()
        if existing:
            raise ValueError('User group \'{}\' already exists'.format(data['name']))
        user_group = self.create(**data)
        if not user_group:
            raise ValueError('User group could not be created')
        serialized_user_group = self.serialize_one(user_group)
        return serialized_user_group

    def delete_user_group(self, user_group_id: int):
        """
        Delete a user group from the database

        Args:
            user_group_id: The id of the user group to delete

        Returns:
            A dictionary containing the user group data
        """
        user_group = self.get(id=user_group_id)
        if not user_group:
            raise ValueError('User group with id \'{}\' does not exist'.format(user_group_id))
        user_group.delete()

    def edit_user_group(self, data: dict) -> dict:
        """
        Edit a user group in the database

        Args:
            data: A dictionary containing the user group data

        Returns:
            A dictionary containing the user group data
        """
        user_group = self.get(id=int(data['id']))
        if not user_group:
            raise ValueError('User group with id \'{}\' does not exist'.format(data['id']))
        data = {
            'name': data['name'],
            'initials': data['initials'].upper(),
        }
        user_group.update_mult_cols(**data)
        serialized_user_group = self.serialize_one(user_group)
        return serialized_user_group
