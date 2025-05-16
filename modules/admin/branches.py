"""
Module for every branch related operation.
"""
from modules.base_utils import BaseUtils
from db.models.admin.branch import Branch, BranchSchema


class Branches(BaseUtils):
    def __init__(self):
        """
        Initialize the class
        """
        super().__init__(model=Branch, schema=BranchSchema)

    @staticmethod
    def to_dict(branch) -> BranchSchema:
        """
        Convert a branch object to a dictionary

        Args:
            branch (Branch): The branch object to convert

        Returns:
            dict: The dictionary representation of the branch
        """
        branch_dict = branch.serialize()
        return branch_dict

    @staticmethod
    def get_all_and_serialize() -> list:
        """
        Get all branches

        Returns:
            list: All branches
        """
        branch_schema = BranchSchema(many=True)
        branches = Branch.query.all()

        # Get all clusters and serialize them
        serialized_clusters = {}
        for branch in branches:
            serialized_clusters[branch.id] = branch.cluster.serialize()

        # Serialize the branches
        data = branch_schema.dump(branches)
        for branch in data:
            branch['cluster'] = serialized_clusters[branch['id']]
        return data
