"""
Contains class base utils that is the base class for functions
that will be used by all the classes that will manipulate database tables.
"""
from typing import Union, List
from datetime import datetime
import string
import random
from flask import current_app
from flask_login import current_user





users_not_filter_by_branch = ['admin', 'manager', 'quality_assurance', 'qa', 'credit_officer', 'co', 'fa']


class BaseUtils:
    """
    Base class for all admin utils.
    """
    Schema = None
    Model = None

    def __init__(self, model=None, schema=None):
        """
        Initialize the base utils class

        Args:
            model: The model to use
            schema: The schema to use

        Returns:
            None
        """
        self.Model = model
        self.Schema = schema

    @staticmethod
    def props(cls):
        """
        Gets the properties of the class

        Returns the properties of the class in a list
        """
        return [i for i in cls.__dict__.keys() if not i.startswith('_')]

    def create(self, **kwargs: Union[str, int, datetime]):
        """
        Create a new record in the database depending on the model and arguments

        Args:
            **kwargs: [str, int] - The arguments to create the record with

        Returns:
            The created record
        """
        model = self.Model(**kwargs)
        model.save()
        return model

    def get(self, **kwargs: Union[str, int]):
        """
        Get a record from the database depending on the model and arguments

        Args:
            **kwargs: [str, int] - The arguments to get the record with

        Returns:
            The record
        """
        record = self.Model.query.filter_by(**kwargs).first()
        return record

    def get_all(self, limit: int = 0, order_by=None, **kwargs: Union[str, int]):
        """
        Get all records from the database depending on the model and arguments

        Args:
            limit: The limit of the records to get
            order_by: The order by clause
            **kwargs: [str, int] - The arguments to get the records with

        Returns:
            The records
        """
        models_to_filter_by_branch = ['User', 'Loan', 'GroupMember']
        # models_to_filter_by_branch = ['Group']
        records = self.Model.query.filter_by(**kwargs)

        if not current_user or current_user.is_anonymous:
            # This is being used because of cron jobs running, since
            # they do not have access to the current user return all records
            return records.all()
        
        user_permissions = current_user.permissions
        
        can_access_all_branches_data = user_permissions and user_permissions.all_branches_data

        if self.Model.__name__ in models_to_filter_by_branch and not can_access_all_branches_data:
            try:
                if self.Model.__name__ == 'GroupMember':
                    records = records.filter_by(im_branch_id=current_user.branch_id)
                    print(records)
                else:
                    records = records.filter_by(branch_id=current_user.branch_id)
            except InvalidRequestError: # type: ignore
                # If filtering fails, log the error or handle it as needed
                print(f"Error filtering {self.Model.__name__} by branch")
        if order_by is not None:
            records = records.order_by(order_by)
        if limit:
            records = records.limit(limit)

        # all_records = records.all()
        # if self.Model.__name__ == 'Meeting' and \
        #         current_user.user_group.initials.lower() not in users_not_filter_by_branch:
        #     all_records = list(filter(lambda x: x.group.branch == current_user.branch, records))
        return records.all()
    
    def filter(self, *args, **kwargs: Union[str, int]):
        """
        Filter the records in the database depending on the model and arguments

        Args:
            *args: [str, int] - The arguments to filter the records with
            **kwargs: [str, int] - The arguments to filter the records with

        Returns:
            The filtered records
        """
        records = self.Model.query.filter(*args, **kwargs).all()
        return records

    def count(self):
        """
        Count the number of records in the database

        Returns:
            The number of records
        """
        return self.Model.query.count()

    def unique_id_exists(self, unique_id: str) -> bool:
        """
        Check if a unique id exists

        Args:
            unique_id (str): unique id to check

        Returns:
            bool
        """
        entry = self.get(id=unique_id)
        return entry is not None

    def generate_unique_id(self, id_size: int = 6) -> str:
        """
        Generates a unique id

        Args:
            id_size: The size of the id to generate default size is 6

        Returns:
            The unique id with company initials prefix
        """
        from modules.admin.company import Company
        all_rows = self.get_all()
        ids = [row.id for row in all_rows]
        chars = list(set(string.ascii_uppercase + string.digits).difference('LIO01'))

        while True:
            safe_id = ''.join(random.choices(chars, k=id_size))
            if safe_id not in ids:
                break

        # Get company initials
        try:
            company = Company().get()
            company_initials = company.initials if company else 'SYS'
        except:
            company_initials = 'SYS'  # Fallback if company table doesn't exist yet

        safe_id_final = f'{company_initials}-{safe_id}'
        return safe_id_final

    def unique_id(self, id_size: int = 7) -> str:
        """
        Generates a unique id and checks if it exists in the database

        Args:
            id_size: The size of the id to generate default size is 7

        Returns:
            The unique id
        """
        generated_id = self.generate_unique_id(id_size)
        while self.unique_id_exists(generated_id):
            generated_id = self.generate_unique_id(id_size)
        return generated_id

    from typing import List, Dict, Union
    