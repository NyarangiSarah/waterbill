"""
Defines branch model and schema
"""
from db.create import db
from marshmallow_sqlalchemy import SQLAlchemyAutoSchema
from db.models.base_model_methods import BaseModelMethods
from db.models.admin.user import User
from db.models.admin.team import Team



class Branch(BaseModelMethods, db.Model):
    __tablename__ = 'branches'
    id = db.Column(db.Integer, primary_key=True, nullable=False,
                   unique=True, index=True, autoincrement=True)
    name = db.Column(db.String(128), nullable=False)
    location = db.Column(db.String(128), nullable=True)
    office_no = db.Column(db.String(128), nullable=True)
    cluster_id = db.Column(db.Integer, db.ForeignKey('clusters.id'))
    county = db.Column(db.String(128), nullable=False)
    town = db.Column(db.String(128), nullable=True)
    building_name = db.Column(db.String(128), nullable=True)
    floor_no = db.Column(db.String(128), nullable=True)
    branch_manager_name = db.Column(db.String(128), nullable=True)
    branch_manager_phone = db.Column(db.String(128), nullable=True)
    branch_manager_email = db.Column(db.String(128), nullable=True)
    data_capping_from = db.Column(db.Date, nullable=True)

    users = db.relationship('User', backref='branch', cascade="all, delete-orphan", lazy=True)
    teams = db.relationship('Team', backref='branch', cascade="all, delete-orphan", lazy=True)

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


class BranchSchema(SQLAlchemyAutoSchema):
    """
    Defines the schema for the Branch model
    """
    class Meta:
        """
        Meta class for the BranchSchema
        """
        model = Branch
        load_instance = True


Branch.schema = BranchSchema()
