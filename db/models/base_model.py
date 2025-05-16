#!/usr/bin/python3
"""
Contains class BaseModel
"""
from uuid import uuid4
from db.create import db
from db.models.base_model_methods import BaseModelMethods


class BaseModel(BaseModelMethods, db.Model):
    """The BaseModel class from which future classes will be derived"""
    __abstract__ = True
    id = db.Column(db.String(60), primary_key=True, unique=True, nullable=False, index=True)

    def __init__(self, *args, **kwargs):
        self.id = str(uuid4())
        """Initialization of the base model"""
        if kwargs:
            for key, value in kwargs.items():
                setattr(self, key, value)


