# services/billing_service.py
from datetime import date, timedelta
from decimal import Decimal
from typing import Dict, Any
from db.create import db
from db.models.billing.billing_cycle import Bill, BillSchema
from db.models.meter.meter_reading import MeterReading
from db.models.meter.meter_account import MeterAccount
from db.models.customer.customer import Customer

class BillingService:
    """Service class for billing operations"""
    
    @staticmethod
    def generate_bill(
        meter_reading: MeterReading, 
        meter_account: MeterAccount, 
        customer: Customer
    ) -> Dict[str, Any]:
        """
        Generate bill based on meter reading
        
        Args:
            meter_reading: MeterReading instance
            meter_account: MeterAccount instance
            customer: Customer instance
            
        Returns:
            Dictionary containing bill details
        """
        try:
            # Calculate billing amount
            if meter_reading.amount:
                # Use manual amount
                water_charges = meter_reading.amount
            else:
                # Calculate from consumption and rate
                water_charges = meter_reading.consumption * Decimal(str(meter_account.rate))
            
            # Get previous outstanding amount
            previous_bill = Bill.query.filter_by(
                meter_account_id=meter_account.id
            ).order_by(Bill.bill_date.desc()).first()
            
            amount_brought_forward = (
                previous_bill.outstanding_due 
                if previous_bill 
                else Decimal('0.00')
            )
            
            # Calculate total
            total_amount = amount_brought_forward + water_charges
            outstanding_due = total_amount  # Initially same as total
            
            # Generate bill number
            bill_number = BillingService._generate_bill_number(meter_account.id)
            
            # Calculate due date (30 days from today)
            due_date = date.today() + timedelta(days=30)
            
            # Create bill record
            bill = Bill(
                bill_number=bill_number,
                billing_period=f"{date.today().strftime('%b').upper()}-{date.today().year}",
                bill_type=meter_reading.reading_method,
                previous_reading=meter_reading.previous_reading or Decimal('0.00'),
                current_reading=meter_reading.current_reading or Decimal('0.00'),
                consumption=meter_reading.consumption or Decimal('0.00'),
                amount_brought_forward=amount_brought_forward,
                water_charges=water_charges,
                total_amount=total_amount,
                outstanding_due=outstanding_due,
                bill_date=date.today(),
                meter_account_id=meter_account.id,
                meter_reading_id=meter_reading.id,
                status='sent'
            )
            
            db.session.add(bill)
            db.session.flush()
            
            # Return bill details
            return {
                "bill_id": bill.id,
                "bill_number": bill.bill_number,
                "customer_name": customer.full_name,
                "customer_number": customer.customer_number,
                "meter_account_info": {
                    "account_id": meter_account.id,
                    "meter_number": meter_account.meter_number,
                    "meter_serial_number": meter_account.meter_serial_number
                },
                "billing_period": bill.billing_period,
                "previous_reading": float(bill.previous_reading),
                "current_reading": float(bill.current_reading),
                "consumption_units": float(bill.consumption),
                "reading_date": meter_reading.reading_date.strftime("%Y-%m-%d"),
                "bill_type": bill.bill_type,
                "amount_brought_forward": float(bill.amount_brought_forward),
                "current_bill": float(bill.water_charges),
                "outstanding_due": float(bill.outstanding_due),
                "bill_date": bill.bill_date.strftime("%Y-%m-%d"),
                "due_date": due_date.strftime("%Y-%m-%d"),
                "status": bill.status
            }
            
        except Exception as e:
            print(f"DEBUG: Error generating bill: {str(e)}")
            raise e
    
    @staticmethod
    def _generate_bill_number(meter_account_id: str) -> str:
        """Generate unique bill number"""
        from datetime import datetime
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        return f"BILL-{timestamp}"
    
    @staticmethod
    def _calculate_due_date(bill_date: date) -> date:
        """Calculate due date (30 days from bill date)"""
        return bill_date + timedelta(days=30)