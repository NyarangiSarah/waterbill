"""Bill creation from persisted meter readings, using exact-decimal domain rules."""
from datetime import date, timedelta
from typing import Any, Dict
from uuid import uuid4

from db.create import db
from db.models.billing.billing_cycle import Bill
from db.models.meter.meter_reading import MeterReading
from db.models.meter.meter_account import MeterAccount
from db.models.customer.customer import Customer
from modules.billing.rules import (
    calculate_water_charges,
    stored_decimal,
    total_outstanding,
)


class BillingService:
    """Create a bill as part of the caller's database transaction."""

    @staticmethod
    def generate_bill(
        meter_reading: MeterReading,
        meter_account: MeterAccount,
        customer: Customer,
    ) -> Dict[str, Any]:
        """Stage exactly one new bill; the caller must commit or roll back.

        A manual amount of zero is distinct from a missing manual amount. Bill
        references use an unpredictable suffix rather than a seconds timestamp,
        which could collide during concurrent writes.
        """
        existing = Bill.query.filter_by(meter_reading_id=meter_reading.id).first()
        if existing is not None:
            raise ValueError("This meter reading has already been billed")

        water_charges = calculate_water_charges(
            consumption=meter_reading.consumption,
            rate=meter_account.rate,
            manual_amount=meter_reading.amount,
        )
        previous_bill = (
            Bill.query.filter_by(meter_account_id=meter_account.id)
            .order_by(Bill.bill_date.desc(), Bill.id.desc())
            .first()
        )
        brought_forward = stored_decimal(
            previous_bill.outstanding_due if previous_bill is not None else "0.00",
            name="brought_forward",
        )
        total_amount = total_outstanding(
            brought_forward=brought_forward,
            water_charges=water_charges,
        )
        bill_date = meter_reading.reading_date
        due_date = BillingService._calculate_due_date(bill_date)
        bill = Bill(
            bill_number=BillingService._generate_bill_number(meter_account.id),
            billing_period=bill_date.strftime("%b-%Y").upper(),
            bill_type=meter_reading.reading_method,
            previous_reading=meter_reading.previous_reading if meter_reading.previous_reading is not None else 0,
            current_reading=meter_reading.current_reading if meter_reading.current_reading is not None else 0,
            consumption=meter_reading.consumption if meter_reading.consumption is not None else 0,
            amount_brought_forward=brought_forward,
            water_charges=water_charges,
            total_amount=total_amount,
            outstanding_due=total_amount,
            bill_date=bill_date,
            meter_account_id=meter_account.id,
            meter_reading_id=meter_reading.id,
            status="sent",
        )
        db.session.add(bill)
        db.session.flush()

        return {
            "bill_id": bill.id,
            "bill_number": bill.bill_number,
            "customer_name": customer.full_name,
            "customer_number": customer.customer_number,
            "meter_account_info": {
                "account_id": meter_account.id,
                "meter_number": meter_account.meter_number,
                "meter_serial_number": meter_account.meter_serial_number,
            },
            "billing_period": bill.billing_period,
            "previous_reading": float(bill.previous_reading),
            "current_reading": float(bill.current_reading),
            "consumption_units": float(bill.consumption),
            "reading_date": meter_reading.reading_date.isoformat(),
            "bill_type": bill.bill_type,
            "amount_brought_forward": float(bill.amount_brought_forward),
            "current_bill": float(bill.water_charges),
            "outstanding_due": float(bill.outstanding_due),
            "bill_date": bill.bill_date.isoformat(),
            "due_date": due_date.isoformat(),
            "status": bill.status,
        }

    @staticmethod
    def _generate_bill_number(meter_account_id: str) -> str:
        """Produce a database-friendly, practically collision-resistant reference."""
        return f"BILL-{date.today():%Y%m%d}-{uuid4().hex[:20].upper()}"

    @staticmethod
    def _calculate_due_date(bill_date: date) -> date:
        return bill_date + timedelta(days=30)
