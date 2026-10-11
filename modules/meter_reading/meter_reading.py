# services/meter_reading_service.py
"""
Service layer for meter reading and billing operations
"""
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Optional, Dict, Any, List
from sqlalchemy.exc import IntegrityError

from db.models.meter.meter_reading import MeterReading
from db.models.billing.billing_cycle import Bill
from db.models.meter.meter_account import MeterAccount
from db.models.customer.customer import Customer
from db.create import db
from modules.billing.billing import BillingService
from modules.billing.rules import (consumption_for, stored_decimal, validate_reading_request)


class MeterReadingService:
    """Service class handling meter reading entry and bill generation"""
    
    @staticmethod
    def process_meter_reading(
        meter_account_id: str,
        current_reading: Optional[float] = None,
        reading_method: str = "actual",
        photo_evidence: Optional[str] = None,
        reading_date: Optional[date] = None,
        manual_amount: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Atomically record a reading, generate a bill and advance the meter.

        A row lock serializes updates for the same meter on databases supporting
        SELECT FOR UPDATE (e.g. PostgreSQL). Uniqueness of reading date is also
        enforced by a database constraint; this function never commits on error.
        """
        try:
            validate_reading_request(
                current_reading=current_reading,
                manual_amount=manual_amount,
                reading_method=reading_method,
            )
            if reading_date is None:
                reading_date = date.today()
            if not isinstance(reading_date, date) or isinstance(reading_date, datetime):
                raise ValueError("reading_date must be a date")

            meter_account = (
                MeterAccount.query.filter_by(id=meter_account_id)
                .with_for_update()
                .first()
            )
            if meter_account is None:
                raise ValueError("Meter account not found")
            if meter_account.status != "active":
                raise ValueError("Meter account is not active")
            customer = Customer.query.get(meter_account.customer_id)
            if customer is None:
                raise ValueError("Customer not found for this meter account")
            if (meter_account.last_reading_date is not None
                    and reading_date < meter_account.last_reading_date):
                raise ValueError("reading_date precedes the account's last reading")

            previous = stored_decimal(
                meter_account.current_reading if meter_account.current_reading is not None else 0,
                name="previous_reading",
            )
            current = (
                stored_decimal(current_reading, name="current_reading")
                if current_reading is not None else None
            )
            consumption = consumption_for(current, previous) if current is not None else None
            manual_charge = (
                stored_decimal(manual_amount, name="manual_amount")
                if manual_amount is not None else None
            )

            meter_reading = MeterReading(
                meter_account_id=meter_account_id,
                reading_date=reading_date,
                current_reading=current,
                previous_reading=previous,
                consumption=consumption,
                amount=manual_charge,
                reading_method=reading_method,
                photo_evidence=photo_evidence,
                is_validated=False,
            )
            db.session.add(meter_reading)
            db.session.flush()
            bill_details = BillingService.generate_bill(meter_reading, meter_account, customer)
            if current is not None:
                meter_account.current_reading = current
                meter_account.last_reading_date = reading_date
            db.session.commit()

            return {
                "success": True,
                "meter_reading": {
                    "id": meter_reading.id,
                    "meter_account_id": meter_reading.meter_account_id,
                    "reading_date": meter_reading.reading_date.isoformat(),
                    "current_reading": float(current) if current is not None else None,
                    "previous_reading": float(previous),
                    "consumption": float(consumption) if consumption is not None else None,
                    "amount": float(manual_charge) if manual_charge is not None else None,
                    "reading_method": reading_method,
                    "photo_evidence": photo_evidence,
                    "is_validated": False,
                },
                "bill_details": bill_details,
                "message": "Meter reading processed and bill generated",
            }
        except (ValueError, IntegrityError) as exc:
            db.session.rollback()
            # A duplicate date is a business conflict, not an internal traceback.
            message = ("A reading already exists on this date"
                       if isinstance(exc, IntegrityError) else str(exc))
            return {"success": False, "error": message,
                    "message": "Failed to process meter reading"}
        except Exception:
            db.session.rollback()
            return {"success": False, "error": "Unable to process reading",
                    "message": "Failed to process meter reading"}

    @staticmethod
    def get_meter_readings(
        meter_account_id: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Get meter readings with optional filtering
        
        Args:
            meter_account_id: Filter by meter account
            start_date: Filter readings from this date (YYYY-MM-DD)
            end_date: Filter readings until this date (YYYY-MM-DD)
            limit: Limit number of results
            
        Returns:
            List of meter reading dictionaries
        """
        try:
            if not isinstance(limit, int) or not 1 <= limit <= 200:
                raise ValueError("limit must be between 1 and 200")
            if start_date and end_date and start_date > end_date:
                raise ValueError("start_date cannot exceed end_date")
            # Base query
            query = MeterReading.query

            # Apply filters
            if meter_account_id:
                query = query.filter(MeterReading.meter_account_id == meter_account_id)
            
            if start_date:
                start_date_obj = datetime.strptime(start_date, '%Y-%m-%d').date()
                query = query.filter(MeterReading.reading_date >= start_date_obj)
            
            if end_date:
                end_date_obj = datetime.strptime(end_date, '%Y-%m-%d').date()
                query = query.filter(MeterReading.reading_date <= end_date_obj)

            # Get readings with limit
            meter_readings = query.order_by(MeterReading.reading_date.desc()).limit(limit).all()

            readings_list = []
            for reading in meter_readings:
                # Get meter account and customer info
                meter_account = MeterAccount.query.get(reading.meter_account_id)
                customer = Customer.query.get(meter_account.customer_id) if meter_account else None

                # Get associated bill if exists
                bill = Bill.query.filter_by(meter_reading_id=reading.id).first()

                reading_data = {
                    "id": reading.id,
                    "meter_account_id": reading.meter_account_id,
                    "meter_number": meter_account.meter_number if meter_account else None,
                    "customer_name": customer.full_name if customer else None,
                    "customer_number": customer.customer_number if customer else None,
                    "reading_date": reading.reading_date.strftime("%Y-%m-%d"),
                    "current_reading": float(reading.current_reading) if reading.current_reading is not None else None,
                    "previous_reading": float(reading.previous_reading) if reading.previous_reading is not None else None,
                    "consumption": float(reading.consumption) if reading.consumption is not None else None,
                    "amount": float(reading.amount) if reading.amount is not None else None,
                    "reading_method": reading.reading_method,
                    "photo_evidence": reading.photo_evidence,
                    "is_validated": reading.is_validated,
                    "bill_generated": bill is not None,
                    "bill_number": bill.bill_number if bill else None
                }
                readings_list.append(reading_data)

            return readings_list

        except Exception as e:
            raise e

    @staticmethod
    def get_bill_by_reading_id(reading_id: int) -> Dict[str, Any]:
        """
        Get bill details for a specific meter reading
        
        Args:
            reading_id: ID of the meter reading
            
        Returns:
            Dictionary containing bill details
        """
        try:
            # Get meter reading
            meter_reading = MeterReading.query.get(reading_id)
            if not meter_reading:
                raise ValueError(f"Meter reading with ID {reading_id} not found")

            # Get associated bill
            bill = Bill.query.filter_by(meter_reading_id=reading_id).first()
            if not bill:
                raise ValueError("No bill found for this meter reading")

            # Get meter account and customer
            meter_account = MeterAccount.query.get(meter_reading.meter_account_id)
            customer = Customer.query.get(meter_account.customer_id) if meter_account else None

            # Calculate due date
            due_date = bill.bill_date + timedelta(days=30)

            bill_details = {
                "bill_id": bill.id,
                "bill_number": bill.bill_number,
                "customer_name": customer.full_name if customer else "N/A",
                "customer_number": customer.customer_number if customer else "N/A",
                "customer_phone": customer.primary_phone if customer else "N/A",
                "customer_address": customer.address if customer else "N/A",
                "meter_account_info": {
                    "account_id": meter_account.id if meter_account else None,
                    "meter_number": meter_account.meter_number if meter_account else "N/A",
                    "meter_serial_number": meter_account.meter_serial_number if meter_account else "N/A"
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
                "amount_paid": float(bill.amount_paid) if hasattr(bill, 'amount_paid') else 0.0,
                "bill_date": bill.bill_date.strftime("%Y-%m-%d"),
                "due_date": due_date.strftime("%Y-%m-%d"),
                "status": bill.status,
                "rate_per_unit": float(meter_account.rate) if meter_account else 0
            }

            return bill_details

        except Exception as e:
            raise e

    @staticmethod
    def get_customer_meter_accounts(customer_id: str) -> Dict[str, Any]:
        """
        Get all meter accounts for a specific customer
        
        Args:
            customer_id: ID of the customer
            
        Returns:
            Dictionary containing customer info and meter accounts
        """
        try:
            # Validate customer exists
            customer = Customer.query.get(customer_id)
            if not customer:
                raise ValueError(f"Customer with ID {customer_id} not found")

            # Get all meter accounts for this customer
            meter_accounts = MeterAccount.query.filter_by(customer_id=customer_id).all()

            meter_accounts_list = []
            for meter in meter_accounts:
                # Get latest reading
                latest_reading = MeterReading.query.filter_by(
                    meter_account_id=meter.id
                ).order_by(MeterReading.reading_date.desc()).first()

                # Get latest bill
                latest_bill = Bill.query.filter_by(
                    meter_account_id=meter.id
                ).order_by(Bill.bill_date.desc()).first()

                meter_data = {
                    "meter_account_id": meter.id,
                    "meter_number": meter.meter_number,
                    "meter_serial_number": meter.meter_serial_number,
                    "installation_date": meter.installation_date.strftime("%Y-%m-%d") if meter.installation_date else None,
                    "billing_start_date": meter.billing_start_date.strftime("%Y-%m-%d") if meter.billing_start_date else None,
                    "rate": float(meter.rate),
                    "current_reading": float(meter.current_reading),
                    "last_reading_date": meter.last_reading_date.strftime("%Y-%m-%d") if meter.last_reading_date else None,
                    "status": meter.status,
                    "latest_reading": {
                        "reading_id": latest_reading.id if latest_reading else None,
                        "reading_date": latest_reading.reading_date.strftime("%Y-%m-%d") if latest_reading else None,
                        "consumption": float(latest_reading.consumption) if latest_reading and latest_reading.consumption else None,
                        "reading_method": latest_reading.reading_method if latest_reading else None
                    } if latest_reading else None,
                    "outstanding_amount": float(latest_bill.outstanding_due) if latest_bill else 0.00
                }
                meter_accounts_list.append(meter_data)

            return {
                "customer_info": {
                    "customer_id": customer.id,
                    "customer_number": customer.customer_number,
                    "full_name": customer.full_name,
                    "primary_phone": customer.primary_phone,
                    "address": customer.address
                },
                "meter_accounts": meter_accounts_list
            }

        except Exception as e:
            raise e

    @staticmethod
    def set_initial_meter_reading(meter_account_id: str, initial_reading: float) -> Dict[str, Any]:
        """Initialize a meter once; do not overwrite its established history."""
        try:
            baseline = stored_decimal(initial_reading, name="initial_reading")
            meter = (MeterAccount.query.filter_by(id=meter_account_id)
                     .with_for_update().first())
            if meter is None:
                raise ValueError("Meter account not found")
            has_reading = MeterReading.query.filter_by(meter_account_id=meter_account_id).first()
            if has_reading is not None or meter.last_reading_date is not None:
                raise ValueError("Meter baseline cannot be changed after initialization")
            meter.current_reading = baseline
            meter.last_reading_date = date.today()
            db.session.commit()
            return {"success": True, "message": "Initial reading recorded",
                    "meter_account_id": meter_account_id, "initial_reading": float(baseline)}
        except ValueError as exc:
            db.session.rollback()
            return {"success": False, "error": str(exc),
                    "message": "Failed to set initial meter reading"}
        except Exception:
            db.session.rollback()
            return {"success": False, "error": "Unable to initialize meter",
                    "message": "Failed to set initial meter reading"}
