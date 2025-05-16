"""
Contains methods for user group table operations
"""
from modules.base_utils import BaseUtils
from db.models.admin.team import Team, TeamSchema
from modules.admin.users import Users
from sqlalchemy import and_
from flask import current_app


class Teams(BaseUtils):
    """
    Contains methods to handle user groups db operations
    """

    def __init__(self):
        """
        Constructor
        """
        super().__init__(model=Team, schema=TeamSchema)

    @staticmethod
    def serialize_one(team: Team) -> dict:
        """
        Serialize one user group

        Args:
            user_group: A Team object

        Returns:
            A serialized user group
        """
        bdo_users = team.bdo_users
        branch = team.branch
        users_table = Users()
        serialized_bdo_users = users_table.serialize_many(bdo_users)
        serialized_team = team.serialize()
        serialized_team['branch'] = branch.serialize() if branch else None
        serialized_team['bdo_users'] = serialized_bdo_users
        return serialized_team

    def serialize_many(self, teams: list) -> list:
        """
        Serialize many user groups

        Args:
            teams: A list of Team objects

        Returns:
            A list of serialized user groups
        """
        data = [self.serialize_one(team) for team in teams]
        return data

    def get_all_and_serialize(self):
        """
        Get all teams and serialize them
        """
        teams = self.get_all()
        serialized_teams = self.serialize_many(teams)
        return serialized_teams

    def add_team(self, data: dict) -> dict:
        """
        Add a team to the database

        Args:
            data: A dictionary containing the team data

        Returns:
            A dictionary containing the team data
        """
        data = {
            'name': data['name'].lower(),
            'branch_id':  data['branch_id']
        }
        existing = self.Model.query.filter(self.Model.name == data['name'].lower()).first()
        if existing:
            raise ValueError('A team with name \'{}\' already exists'.format(data['name']))
        team = self.create(**data)
        if not team:
            raise ValueError('Team could not be created')
        serialized_team = self.serialize_one(team)
        return serialized_team

    def delete_team(self, team_id: int):
        """
        Delete a team from the database

        Args:
            team_id: The id of the team to delete

        Returns:
            A dictionary containing the team data
        """
        team = self.get(id=team_id)
        if not team:
            raise ValueError('Team to delete with id \'{}\' does not exist'.format(team_id))
        team.delete()

    def edit_team(self, data: dict) -> dict:
        """
        Edit a team in the database

        Args:
            data: A dictionary containing the team data

        Returns:
            A dictionary containing the team data
        """
        # team = self.get(id=int(data['id']))
        team = self.get(name=data['name'].lower())

        if not team:
            raise ValueError('Team to update with id \'{}\' does not exist'.format(data['id']))
        if team.id != int(data['id']):
            raise ValueError('A team with name \'{}\' already exists'.format(data['name']))
        data = {
            'name': data['name'].lower(),
            'branch_id':  data['branch_id']
        }
        team.update_mult_cols(**data)
        serialized_team = self.serialize_one(team)
        return serialized_team

    @staticmethod
    def get_by_branch(branch_id):
        """Get teams in a specific branch"""
        try:
            from db.models.admin.team import Team
            return Team.query.filter_by(branch_id=branch_id).all()
        except Exception as e:
            current_app.logger.error(f"Error getting branch teams: {str(e)}")
            return []
