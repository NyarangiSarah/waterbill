from modules.base_utils import BaseUtils
from db.models.tenants.tenant import Tenant, TenantSchema
from flask import request
from typing import List
from modules.admin.company import Company


class Tenants(BaseUtils):
    """
    Class to handle tenant-related operations
    """

    def __init__(self):
        super().__init__(model=Tenant, schema=TenantSchema)

    @staticmethod
    def serialize_one(tenant: Tenant) -> dict:
        """
        Serialize one tenant

        Args:
            tenant: A Tenant object

        Returns:
            A dictionary representation of the tenant
        """
        property_obj = tenant.related_property
        serialized_tenant = tenant.serialize()
        serialized_tenant['property'] = property_obj.serialize() if property_obj else None
        return serialized_tenant

    def serialize_many(self, tenants: List[Tenant]) -> List[dict]:
        """
        Serialize many tenants

        Args:
            tenants: A list of Tenant objects

        Returns:
            A list of serialized tenant dictionaries
        """
        return [self.serialize_one(tenant) for tenant in tenants]

    def register_tenant(self, data: dict) -> Tenant:
        """
        Register a new tenant

        Args:
            data: Dict containing tenant data

        Returns:
            Created tenant object
        """
        email = data.get('email')
        id_no = data.get('id_no')
        phone = data.get('phone')

        if self.get(email=email):
            raise ValueError(f"Tenant with email '{email}' already exists")
        if self.get(id_no=id_no):
            raise ValueError(f"Tenant with ID number '{id_no}' already exists")
        if self.get(phone=phone):
            raise ValueError(f"Tenant with phone number '{phone}' already exists")

        tenant = self.create(**data)
        return tenant

    def get_all_and_serialize(self) -> List[dict]:
        """
        Retrieve and serialize all tenants
        """
        tenants = self.get_all()
        return self.serialize_many(tenants)

    def get_all_tenants_by_property(self, property_id: str) -> List[dict]:
        """
        Retrieve all tenants assigned to a specific property
        """
        tenants = self.get_all(property_id=property_id)
        return self.serialize_many(tenants)
