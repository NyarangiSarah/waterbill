from modules.base_utils import BaseUtils
from db.models.customer.customer import Customer, CustomerSchema
from db.models.meter.meter_account import MeterAccount
from db.models.vending_point.vending_point import VendingPoint
from typing import List
from datetime import datetime
import uuid
from db.create import db
from sqlalchemy.orm import joinedload


class Customers(BaseUtils):
    """
    Class to handle customer-related operations
    """

    def __init__(self):
        super().__init__(model=Customer, schema=CustomerSchema)
        self.schema = CustomerSchema()

    def serialize_one(self, customer: Customer) -> dict:
        """
        Serialize one customer including related meters and vending point
        """
        serialized_customer = self.schema.dump(customer)

        # Attach related meters
        serialized_customer["meters"] = [
            {
                "id": meter.id,
                "meter_number": meter.meter_number,
                "meter_serial_number": meter.meter_serial_number,
                "installation_date": meter.installation_date.strftime("%Y-%m-%d") if meter.installation_date else None,
                "billing_start_date": meter.billing_start_date.strftime("%Y-%m-%d") if meter.billing_start_date else None,
                "rate": meter.rate,
                "current_reading": meter.current_reading,
                "status": meter.status,
            }
            for meter in getattr(customer, "meter_accounts", [])
        ]

        # Attach vending point
        if hasattr(customer, "vending_point") and customer.vending_point:
            serialized_customer["vending_point"] = {
                "id": customer.vending_point.id,
                "name": customer.vending_point.name,
            }
        else:
            serialized_customer["vending_point"] = None

        return serialized_customer

    def serialize_many(self, customers: List[Customer]) -> List[dict]:
        """Serialize many customers"""
        return [self.serialize_one(customer) for customer in customers]

    # ------------------- Fetch customers with meters ------------------- #
    def get_all_and_serialize(self) -> List[dict]:
        """Retrieve and serialize all customers with meters eagerly loaded"""
        customers = Customer.query.options(
            joinedload(Customer.meter_accounts),
            joinedload(Customer.vending_point)
        ).all()
        return self.serialize_many(customers)

    def get_customers_by_vending_point(self, vending_point_id: str) -> List[dict]:
        """Retrieve all customers for a specific vending point with meters"""
        customers = Customer.query.options(
            joinedload(Customer.meter_accounts),
            joinedload(Customer.vending_point)
        ).filter_by(vending_point_id=vending_point_id).all()
        return self.serialize_many(customers)

    def get_customer_by_number(self, customer_number: str) -> dict:
        """Retrieve a single customer by their number with meters"""
        customer = Customer.query.options(
            joinedload(Customer.meter_accounts),
            joinedload(Customer.vending_point)
        ).filter_by(customer_number=customer_number).first()
        return self.serialize_one(customer) if customer else None

    def get_customer_by_number_scoped(self, customer_number: str, branch_id: int) -> dict | None:
        """Read within SQL-scoped, independently approved customer ownership.

        Do not do a separate check followed by an unrestricted fetch: moving
        ownership in between would authorize a cross-branch customer read.
        """
        from modules.auth.branch_scope import scoped_customer_ids
        owned_ids = scoped_customer_ids(
            Customer.__table__, branch_id=branch_id, customer_number=customer_number)
        customer = (Customer.query.options(
            joinedload(Customer.meter_accounts), joinedload(Customer.vending_point))
            .filter(Customer.id.in_(owned_ids)).first())
        return self.serialize_one(customer) if customer else None

    # ------------------- Register customer with meters ------------------- #
    def register_customer(self, data: dict) -> dict:
        """
        Register a new customer with meters
        Returns a dict containing serialized customer + meters
        """
        print("📥 Incoming customer data:", data, flush=True)

        # Validate required fields
        required_fields = ["vending_point_id", "full_name", "primary_phone", "address"]
        missing_fields = [field for field in required_fields if not data.get(field)]
        if missing_fields:
            raise ValueError(f"Missing required fields: {', '.join(missing_fields)}")

        # Ensure vending_point_id exists
        vp_id = data.get("vending_point_id")
        vending_point = VendingPoint.query.filter_by(id=str(vp_id)).first()
        if not vending_point:
            raise ValueError("Invalid vending point selection")

        # Duplicate checks
        email = data.get("email")
        primary_phone = data.get("primary_phone")
        if email and self.get(email=email):
            raise ValueError(f"Customer with email '{email}' already exists")
        if primary_phone and self.get(primary_phone=primary_phone):
            raise ValueError(f"Customer with phone '{primary_phone}' already exists")

        # Create Customer
        new_customer = Customer(
            id=str(uuid.uuid4()),
            customer_number=f"CUST-{uuid.uuid4().hex[:8].upper()}",
            vending_point_id=vp_id,
            full_name=data["full_name"],
            primary_phone=primary_phone,
            email=email,
            address=data["address"],
            house_plot_number=data.get("house_plot_number"),
            alternate_contact_name=data.get("alternate_contact_name"),
            alternate_contact_phone=data.get("alternate_contact_phone"),
            alternate_contact_relation=data.get("alternate_contact_relation"),
            due_date=datetime.strptime(data["due_date"], "%Y-%m-%d").date() if data.get("due_date") else None,
            is_active=True,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )

        db.session.add(new_customer)
        db.session.flush()  # get ID before commit

        # Handle multiple meters
        meters = data.get("meters", [])
        for meter in meters:
            if "meter_number" not in meter or "billing_start_date" not in meter:
                raise ValueError("Each meter must have 'meter_number' and 'billing_start_date'")

            new_meter_account = MeterAccount(
                meter_number=meter["meter_number"],
                meter_serial_number=meter.get("meter_serial_number"),
                customer_id=new_customer.id,
                installation_date=datetime.strptime(
                    meter.get("meter_installation_date", meter["billing_start_date"]), "%Y-%m-%d"
                ),
                billing_start_date=datetime.strptime(meter["billing_start_date"], "%Y-%m-%d"),
                rate=meter.get("rate", 0),
                current_reading=meter.get("current_reading", 0),
                status="active",
            )
            db.session.add(new_meter_account)

        db.session.commit()

        # Return serialized customer with meters
        return {
            "message": "Customer and meter accounts created successfully",
            "customer": self.serialize_one(new_customer),
        }
