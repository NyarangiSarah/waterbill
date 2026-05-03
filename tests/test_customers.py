# test_customers.py

from modules.customer.customer import Customers
from db.create import db
from app import create_app  # assuming you have a create_app function

app = create_app()

with app.app_context():
    customer_module = Customers()

    customer_data = {
        "customer_number": "CUST001",
        "vending_point_id": 1,  # make sure this exists
        "full_name": "Mercy Ndiritu",
        "primary_phone": "0712345678",
        "email": "mercy@example.com",
        "address": "123 Water St",
        "house_plot_number": "A12",
        "billing_start_date": "2025-08-01",
        "is_active": True
    }

    try:
        # Register a new customer
        customer = customer_module.register_customer(customer_data)
        print("Customer created:", customer_module.serialize_one(customer))
    except ValueError as e:
        print("Error:", e)

    # Fetch all customers
    all_customers = customer_module.get_all_and_serialize()
    print("All customers:", all_customers)

    # Optional: Fetch by vending point
    if hasattr(customer_module, "get_customers_by_vending_point"):
        vp_customers = customer_module.get_customers_by_vending_point(1)
        print("Vending point customers:", vp_customers)

    # Optional: Fetch single customer
    if hasattr(customer_module, "get_customer_by_number"):
        single_customer = customer_module.get_customer_by_number("CUST001")
        print("Single customer:", single_customer)
