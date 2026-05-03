# test_enums.py
from db.models import PaymentStatus, AllocationStatus

print("PaymentStatus values:")
for status in PaymentStatus:
    print(f"  {status.name} = '{status.value}'")

print("\nAllocationStatus values:")
for status in AllocationStatus:
    print(f"  {status.name} = '{status.value}'")

# Also test what happens when we try to use them
print(f"\nPaymentStatus.COMPLETED = {PaymentStatus.COMPLETED}")
print(f"PaymentStatus.COMPLETED.value = {PaymentStatus.COMPLETED.value}")