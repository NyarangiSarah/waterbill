"""
Contains the BaseModel class and its methods that are used by all other models.
"""
from db.create import db
from flask import g
from sqlalchemy.orm import Query

from sqlalchemy.orm import Query

class BaseModelMethods:
    """
    BaseModelMethods class contains methods that are common to all models
    """

    @property
    def schema(self):
        """
        returns the schema of the current instance

        Args:
            self: the current instance

        Returns:
            the schema of the current instance
        """
        return self.__schema

    @schema.setter
    def schema(self, schema):
        """
        sets the schema for the current model

        Args:
            self: the current instance
            schema: the schema for the current model

        Returns:
            None
        """
        self.__schema = schema

    def save(self):
        """
        updates the attribute 'updated_at' with the current datetime

        Args:
            self: the current instance

        Returns:
            None
        """
        db.session.add(self)
        db.session.commit()

    @staticmethod
    def bulk_save(instances: list):
        """
        saves a list of instances

        Args:
            instances: a list of instances

        Returns:
            None
        """
        db.session.add_all(instances)
        db.session.commit()

    @staticmethod
    def update():
        """
        updates the attribute model instance

        Returns:
            None
        """
        db.session.commit()

    def update_mult_cols(self, **kwargs):
        """
        updates multiple columns of the current instance

        Args:
            kwargs: the columns to update

        Returns:
            None
        """
        for key, value in kwargs.items():
            setattr(self, key, value)
        self.update()
        return self

    @staticmethod
    def commit():
        """
        commits the current session
        """
        db.session.commit()

    def delete(self):
        """
        delete the current instance from the storage

        Args:
            self: the current instance

        Returns:
            None
        """
        db.session.delete(self)
        db.session.commit()

    def serialize(self):
        """
        returns a dictionary containing all keys/values of the current instance

        Args:
            self: the current instance

        Returns:
            a dictionary containing all keys/values of the current instance
        """
        if self.schema:
            data = self.schema.dump(self)
            return data

    @classmethod
    def get_all(cls):
        """
        Get all instances of the model, filtered by branch if applicable.

        Returns:
            List of model instances
        """
        return cls.query.branch_filter().all()

    @classmethod
    def get_by_id(cls, id):
        """
        Get a single instance of the model by ID, filtered by branch if applicable.

        Args:
            id: The ID of the instance to retrieve

        Returns:
            Model instance or None if not found
        """
        return cls.query.branch_filter().filter_by(id=id).first()

    @classmethod
    def filter_by(cls, **kwargs):
        """
        Filter instances of the model, applying branch filter if applicable.

        Args:
            **kwargs: Filter conditions

        Returns:
            Query object with filters applied
        """
        return cls.query.branch_filter().filter_by(**kwargs)