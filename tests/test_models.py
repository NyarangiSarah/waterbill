from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from db.create import db
import db.models
from db.models.admin.customer import Customer
from db.models.admin.meter_account import MeterAccount
from db.models.admin.billing_cycle import BillingCycle, Bill
from db.models.admin.payment import Payment
from db.models.admin.payment_allocation import PaymentAllocation
from datetime import date

def test_models_import():
    assert db is not None
    print("Models loaded successfully")

# 1. Create in-memory SQLite DB
engine = create_engine('sqlite:///:memory:', echo=True)

# 2. Bind db to this engine and create tables
db.metadata.create_all(engine)

# 3. Create a session
Session = sessionmaker(bind=engine)
session = Session()

# 4. Create a Customer
customer = Customer(full_name="John Doe", phone_number="0712345678", email="john@example.com")
session.add(customer)
session.commit()

# 5. Create a MeterAccount for this customer
meter_account = MeterAccount(
    meter_number="MTR-001",
    meter_serial_number="SN12345",
    installation_date=date.today(),
    rate=5.50,
    status="active",
    current_reading=100.00,
    last_reading=90.00,
    last_reading_date=date.today(),
    customer_id=customer.id
)
session.add(meter_account)
session.commit()

# 6. Create a BillingCycle
cycle = BillingCycle(
    cycle_name="August 2025",
    start_date=date(2025, 8, 1),
    end_date=date(2025, 8, 31),
    due_date=date(2025, 9, 10),
    status="active"
)
session.add(cycle)
session.commit()

# 7. Create a Bill for this meter account in that cycle
bill = Bill(
    bill_number="BILL-001",
    previous_reading=90.00,
    current_reading=100.00,
    consumption=10.00,
    water_charges=55.00,
    total_amount=55.00,
    amount_paid=0.00,
    balance=55.00,
    status="pending",
    bill_date=date.today(),
    due_date=date(2025, 9, 10),
    meter_account_id=meter_account.id,
    billing_cycle_id=cycle.id,
    meter_reading_id=1  # Fake placeholder since we didn’t create a reading model here
)
session.add(bill)
session.commit()

# 8. Create a Payment for this customer
payment = Payment(
    payment_reference="PAY-001",
    amount=55.00,
    payment_method="cash",
    customer_id=customer.id
)
session.add(payment)
session.commit()

# 9. Allocate payment to the bill
allocation = PaymentAllocation(
    allocation_type="bill_payment",
    allocated_amount=55.00,
    payment_id=payment.id,
    bill_id=bill.id,
    meter_account_id=meter_account.id
)
session.add(allocation)
session.commit()

# 10. Print test results
print("\n--- TEST RESULTS ---")
print("Customer:", customer.full_name)
print("Meter Account:", meter_account.meter_number, "Rate:", meter_account.rate)
print("Bill:", bill.bill_number, "Amount:", bill.total_amount, "Status:", bill.status)
print("Payment:", payment.payment_reference, "Amount:", payment.amount)
print("Allocation:", allocation.allocation_type, "Allocated Amount:", allocation.allocated_amount)

# Clean up session
session.close()
