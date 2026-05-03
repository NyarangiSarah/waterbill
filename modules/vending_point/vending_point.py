"""
Module contains VendingPoints class to handle vending point-related operations
"""

from typing import List
from datetime import datetime
from modules.base_utils import BaseUtils
from db.models.vending_point.vending_point import VendingPoint, VendingPointSchema
from db.models.customer.customer import Customer, CustomerSchema


class VendingPoints(BaseUtils):
    """
    Class to handle vending point-related operations
    """

    def __init__(self):
        super().__init__(model=VendingPoint, schema=VendingPointSchema)
        self.schema = VendingPointSchema()

    @staticmethod
    def serialize_one(vending_point: VendingPoint) -> dict:
        """
        Serialize one vending point including related customers
        """
        customers_obj = getattr(vending_point, 'customers', None)
        serialized_vp = vending_point.serialize()
        serialized_vp['customers'] = (
            [CustomerSchema().dump(cust) for cust in customers_obj]
            if customers_obj else []
        )
        return serialized_vp

    def serialize_many(self, vending_points: List[VendingPoint]) -> List[dict]:
        """Serialize many vending points"""
        return [self.serialize_one(vp) for vp in vending_points]

    def register_vending_point(self, data: dict) -> VendingPoint:
        """
        Register a new vending point with validation
        """
        required_fields = [
            'vending_point_code', 'name', 'location',
            'vending_manager_name', 'vending_manager_phone',
            'address', 'establishment_date'
        ]
        missing_fields = [field for field in required_fields if field not in data or not data[field]]
        if missing_fields:
            raise ValueError(f"Missing required fields: {', '.join(missing_fields)}")

        vp_code = data.get('vending_point_code')
        name = data.get('name')

        # Duplicate checks
        if self.get(vending_point_code=vp_code):
            raise ValueError(f"Vending point with code '{vp_code}' already exists")
        if self.get(name=name):
            raise ValueError(f"Vending point with name '{name}' already exists")

        # Parse establishment_date if string
        if isinstance(data["establishment_date"], str):
            data["establishment_date"] = datetime.strptime(data["establishment_date"], "%Y-%m-%d")

        data["is_active"] = True
        return self.create(**data)

    def get_all_and_serialize(self) -> List[dict]:
        """Retrieve and serialize all vending points"""
        vending_points = self.get_all()
        return self.serialize_many(vending_points)

    def get_vending_point_by_code(self, code: str) -> dict:
        """Retrieve a vending point by its code"""
        vp = self.get(vending_point_code=code)
        return self.serialize_one(vp) if vp else None

    def get_customers_for_vending_point(self, vending_point_id: int) -> List[dict]:
        """Retrieve all customers linked to a vending point"""
        customers = Customer.query.filter_by(vending_point_id=vending_point_id).all()
        return [CustomerSchema().dump(cust) for cust in customers]
