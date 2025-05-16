"""
This module defines the Cluster model and schema.
"""
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from db.create import db
from db.models.base_model_methods import BaseModelMethods
from db.models.admin.branch import Branch


class Cluster(BaseModelMethods, db.Model):
    """
    Class that defines the structure of a cluster

    Attributes:
        id: unique id of the cluster
        name: name of the cluster
        cluster_manager_name: name of the cluster manager
        cluster_manager_email: email of the cluster manager
        cluster_manager_phone: phone number of the cluster manager
        branches: list of branches in the cluster
    """
    __tablename__ = 'clusters'
    id = db.Column(db.Integer, primary_key=True, nullable=False, unique=True, index=True, autoincrement=True)
    name = db.Column(db.String(128), nullable=False)
    cluster_manager_name = db.Column(db.String(128), nullable=True)
    cluster_manager_phone = db.Column(db.String(128), nullable=True)
    cluster_manager_email = db.Column(db.String(128), nullable=True)
    branches = db.relationship('Branch', backref='cluster', cascade="all, delete-orphan", lazy=True)

    def __init__(self, *args, **kwargs):
        """
        Initialize a Cluster instance

        Args:
            args: list of arguments
            kwargs: dictionary of arguments

        Returns:
            None
        """
        super().__init__(*args, **kwargs)


class ClusterSchema(SQLAlchemyAutoSchema):
    """
    Marshmallow schema for BaseModel
    """
    class Meta:
        """Meta class for marshmallow schema"""
        model = Cluster
        include_relationships = True
        load_instance = True


Cluster.schema = ClusterSchema()
