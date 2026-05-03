# check_meters.py

from app import create_app  # Adjust if your app factory is named differently
from db.create import db
from db.models.customer.customer import Customer
from db.models.meter.meter_account import MeterAccount

# Create app and push context
app = create_app()
app.app_context().push()

print("=== Checking Customers and Meters ===\n")

customers = Customer.query.all()
if not customers:
    print("No customers found in the database!")
else:
    for customer in customers:
        print(f"Customer: {customer.full_name} (ID: {customer.id})")
        meters = MeterAccount.query.filter_by(customer_id=customer.id).all()
        if not meters:
            print("  --> No meters associated with this customer.")
        else:
            for meter in meters:
                print(f"  Meter: {meter.meter_number}, Serial: {meter.meter_serial_number}, Status: {meter.status}")
        print("-" * 50)

print("\n=== Finished Checking ===")
