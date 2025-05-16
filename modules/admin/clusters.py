"""
This package contains the classes and functions to handle clusters.
"""
from pyparsing import Union
from modules.base_utils import BaseUtils
from db.models.admin.cluster import Cluster, ClusterSchema
from db.models.admin.branch import BranchSchema


class Clusters(BaseUtils):
    """
    This class contains the functions to handle clusters.
    """
    def __init__(self):
        """
        Initializes the class.
        """
        super().__init__(model=Cluster, schema=ClusterSchema)

    @staticmethod
    def to_dict(cluster) -> dict:
        """
        Returns a deserialized dictionary of the cluster.
        Args:
            cluster: The cluster to get the information from.
        Returns:
            dict: The deserialized dictionary of the cluster.

        """
        cluster_dict = cluster.serialize()
        return cluster_dict

    @staticmethod
    def get_all_and_serialize():
        """
        Gets all clusters from the database.

        Returns:
            list: A list of clusters.
        """
        clusters_schema = ClusterSchema(many=True)
        branches_schema = BranchSchema(many=True)
        clusters = Cluster.query.all()

        # store branches serialized branches
        serialized_cluster_branches = {}

        for cluster in clusters:
            branches = branches_schema.dump(cluster.branches)
            serialized_cluster_branches[cluster.id] = branches
        data = clusters_schema.dump(clusters)

        # add branches to the serialized clusters
        for cluster in data:
            cluster['branches'] = serialized_cluster_branches[cluster['id']]
        return data

    def cluster_exists(self, **kwargs: Union [str, int]):
        """
        Checks if a cluster exists.

        Args:
            **kwargs: The arguments to check the cluster with.

        Returns:
            bool: True if the cluster exists, False otherwise.
        """
        cluster = self.get(**kwargs)
        if cluster:
            return True
        return False

