from datetime import datetime
from sqlalchemy.orm import joinedload
from sqlalchemy.exc import IntegrityError
from db.create import db
from db.models import Payment, PaymentStatus, AllocationStatus, Customer, MeterAccount


class PaymentService:

    @staticmethod
    def create_payment(data: dict):
        """
        Create a payment from M-Pesa data.
        Auto-allocate if phone number matches registered customer.
        Returns a dict with success status and payment info.
        """
        phone_number = data["mpesa_phone_number"]
        account_reference = data.get("account_reference")
        mpesa_transaction_id = data["mpesa_transaction_id"]

        # Debug prints
        print(f"DEBUG: PaymentStatus.COMPLETED = '{PaymentStatus.COMPLETED}'")
        print(f"DEBUG: AllocationStatus.AUTO_ALLOCATED = '{AllocationStatus.AUTO_ALLOCATED}'")

        # First, check if payment already exists
        existing_payment = Payment.query.filter_by(
            mpesa_transaction_id=mpesa_transaction_id,
            status='completed'
        ).first()
        
        if existing_payment:
            print(f"DEBUG: Payment {mpesa_transaction_id} already processed")
            return {
                "success": True,
                "message": f"Payment {mpesa_transaction_id} already processed successfully",
                "payment": existing_payment,
                "duplicate": True
            }

        # Check if customer_id provided
        if data.get("customer_id"):
            print(f"DEBUG: customer_id provided ({data['customer_id']}), using direct allocation")
            customer = Customer.query.get(data["customer_id"])
            meter_account = MeterAccount.query.get(data.get("meter_account_id")) \
                if data.get("meter_account_id") else PaymentService._get_primary_meter_for_customer(data["customer_id"])
        else:
            # Auto-allocate via phone number
            print(f"DEBUG: Attempting auto-allocation for phone: {phone_number}")
            customer = PaymentService._find_customer_by_phone(phone_number)
            meter_account = None

        # Resolve meter account
        if customer:
            if data.get("meter_account_id"):
                meter_account = MeterAccount.query.get(data["meter_account_id"])
            elif account_reference:
                meter_account = PaymentService._find_meter_for_customer(customer.id, account_reference)
            else:
                meter_account = PaymentService._get_primary_meter_for_customer(customer.id)
        elif account_reference:
            meter_account = PaymentService._find_meter_by_number(account_reference)
            if meter_account:
                customer = meter_account.customer

        # Determine status and allocation
        if customer and meter_account:
            status = PaymentStatus.COMPLETED
            allocation_status = AllocationStatus.AUTO_ALLOCATED.value
            customer_id = customer.id
            meter_account_id = meter_account.id
            allocation_date = datetime.utcnow()
            allocation_message = f"Auto-allocated to customer {customer.id}, meter {meter_account.id}"
            print(f"DEBUG: {allocation_message}")
        elif customer:
            status = PaymentStatus.COMPLETED
            allocation_status = AllocationStatus.AUTO_ALLOCATED.value
            customer_id = customer.id
            meter_account_id = data.get("meter_account_id")
            allocation_date = datetime.utcnow()
            allocation_message = f"Allocated to customer {customer.id}"
            print(f"DEBUG: {allocation_message}")
        else:
            status = PaymentStatus.PENDING.value
            allocation_status = AllocationStatus.PENDING_MANUAL.value
            customer_id = None
            meter_account_id = None
            allocation_date = None
            allocation_message = "Payment requires manual allocation"
            print(f"DEBUG: {allocation_message} - phone: {phone_number}, meter: {account_reference}")

        print(f"DEBUG: Final status value = '{status}' (type: {type(status)})")
        print(f"DEBUG: Final allocation_status value = '{allocation_status}' (type: {type(allocation_status)})")

        # Create payment
        payment = Payment(
            mpesa_transaction_id=mpesa_transaction_id,
            mpesa_phone_number=phone_number,
            amount=data["amount"],
            account_reference=account_reference,
            customer_id=customer_id,
            meter_account_id=meter_account_id,
            bill_id=data.get("bill_id"),
            status=status,
            allocation_status=allocation_status,
            allocation_date=allocation_date,
            payment_date=datetime.utcnow(),
        )

        try:
            db.session.add(payment)
            db.session.commit()
            
            success_message = f"Payment {mpesa_transaction_id} processed successfully. {allocation_message}"
            print(f"DEBUG: {success_message}")
            
            return {
                "success": True,
                "message": success_message,
                "payment": payment,
                "duplicate": False,
                "allocation_details": {
                    "customer_id": customer_id,
                    "meter_account_id": meter_account_id,
                    "allocation_status": allocation_status,
                    "auto_allocated": allocation_status == AllocationStatus.AUTO_ALLOCATED.value
                }
            }
            
        except IntegrityError as e:
            db.session.rollback()
            
            if "uq_mpesa_txn_status" in str(e):
                # Payment was created by another process, fetch it
                print(f"DEBUG: Duplicate detected during insert for {mpesa_transaction_id}")
                existing_payment = Payment.query.filter_by(
                    mpesa_transaction_id=mpesa_transaction_id,
                    status='completed'
                ).first()
                
                return {
                    "success": True,
                    "message": f"Payment {mpesa_transaction_id} was already processed by another request",
                    "payment": existing_payment,
                    "duplicate": True
                }
            
            # Re-raise if it's a different integrity error
            print(f"DEBUG: Unexpected database error: {e}")
            raise

    @staticmethod
    def allocate_payment(payment_id, customer_id=None, meter_account_id=None):
        """
        Manually allocate a pending payment to a customer or meter.
        Returns success status and updated payment info.
        """
        payment = Payment.query.get(payment_id)
        if not payment:
            return {
                "success": False,
                "message": f"Payment {payment_id} not found",
                "payment": None
            }

        # Verify customer and meter exist
        if customer_id:
            customer = Customer.query.get(customer_id)
            if not customer:
                return {
                    "success": False,
                    "message": f"Customer {customer_id} not found",
                    "payment": None
                }
        if meter_account_id:
            meter = MeterAccount.query.get(meter_account_id)
            if not meter:
                return {
                    "success": False,
                    "message": f"Meter account {meter_account_id} not found",
                    "payment": None
                }
            if customer_id and meter.customer_id != customer_id:
                return {
                    "success": False,
                    "message": f"Meter {meter_account_id} does not belong to customer {customer_id}",
                    "payment": None
                }

        # Update payment using enum values
        payment.customer_id = customer_id
        payment.meter_account_id = meter_account_id
        payment.allocation_status = AllocationStatus.MANUALLY_ALLOCATED.value
        payment.status = PaymentStatus.COMPLETED
        payment.allocation_date = datetime.utcnow()
        payment.updated_at = datetime.utcnow()

        try:
            db.session.commit()
            success_message = f"Payment {payment_id} manually allocated to customer {customer_id}"
            print(f"DEBUG: {success_message}")
            
            return {
                "success": True,
                "message": success_message,
                "payment": payment,
                "allocation_details": {
                    "customer_id": customer_id,
                    "meter_account_id": meter_account_id,
                    "allocation_type": "manual"
                }
            }
        except Exception as e:
            db.session.rollback()
            return {
                "success": False,
                "message": f"Failed to allocate payment: {str(e)}",
                "payment": None
            }

    @staticmethod
    def update_status(payment_id, new_status: PaymentStatus):
        """Update payment status safely using enum value"""
        payment = Payment.query.get(payment_id)
        if not payment:
            return {
                "success": False,
                "message": f"Payment {payment_id} not found",
                "payment": None
            }

        old_status = payment.status
        payment.status = new_status.value if hasattr(new_status, 'value') else new_status
        payment.updated_at = datetime.utcnow()
        
        try:
            db.session.commit()
            return {
                "success": True,
                "message": f"Payment {payment_id} status updated from {old_status} to {payment.status}",
                "payment": payment
            }
        except Exception as e:
            db.session.rollback()
            return {
                "success": False,
                "message": f"Failed to update payment status: {str(e)}",
                "payment": None
            }

    @staticmethod
    def get_payment(payment_id):
        """Fetch a payment with related customer and meter info"""
        return Payment.query.options(
            joinedload(Payment.customer),
            joinedload(Payment.meter_account)
        ).get(payment_id)

    @staticmethod
    def list_payments(customer_id=None, status=None, start_date=None, end_date=None):
        """List payments with optional filters"""
        query = Payment.query.options(
            joinedload(Payment.customer),
            joinedload(Payment.meter_account)
        )
        
        if customer_id:
            query = query.filter(Payment.customer_id == customer_id)
        if status:
            if isinstance(status, str):
                # Convert string to enum value
                try:
                    status_enum = PaymentStatus(status.lower())
                    query = query.filter(Payment.status == status_enum.value)
                except ValueError:
                    # If invalid status string, just use it as is
                    query = query.filter(Payment.status == status.lower())
            elif hasattr(status, 'value'):
                query = query.filter(Payment.status == status.value)
            else:
                query = query.filter(Payment.status == status)
                
        if start_date and end_date:
            query = query.filter(Payment.payment_date.between(start_date, end_date))
            
        return query.order_by(Payment.payment_date.desc()).all()

    @staticmethod
    def generate_payments_report(start_date, end_date):
        """Generate payments report by date range"""
        payments = PaymentService.list_payments(start_date=start_date, end_date=end_date)
        
        # Calculate totals - compare with string values since that's what's in the database
        total_amount = sum([float(p.amount) for p in payments])
        completed_payments = [p for p in payments if p.status == 'completed']
        pending_payments = [p for p in payments if p.status == 'pending']
        
        return {
            "payments": [p.schema.dump(p) for p in payments],
            "summary": {
                "total_amount": total_amount,
                "total_count": len(payments),
                "completed_count": len(completed_payments),
                "pending_count": len(pending_payments),
                "completed_amount": sum([float(p.amount) for p in completed_payments]),
                "pending_amount": sum([float(p.amount) for p in pending_payments])
            },
            "period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat()
            }
        }

    @staticmethod
    def delete_payment(payment_id):
        """Delete a payment (use with caution)"""
        payment = Payment.query.get(payment_id)
        if not payment:
            return {
                "success": False,
                "message": f"Payment {payment_id} not found"
            }
        
        try:
            db.session.delete(payment)
            db.session.commit()
            return {
                "success": True,
                "message": f"Payment {payment_id} deleted successfully"
            }
        except Exception as e:
            db.session.rollback()
            return {
                "success": False,
                "message": f"Failed to delete payment: {str(e)}"
            }

    # Legacy method for backward compatibility
    @staticmethod
    def record_mpesa_payment(mpesa_transaction_id, phone_number, amount, account_reference=None, customer_id=None, meter_account_id=None):
        """
        Legacy method - use create_payment instead
        """
        return PaymentService.create_payment({
            "mpesa_transaction_id": mpesa_transaction_id,
            "mpesa_phone_number": phone_number,
            "amount": amount,
            "account_reference": account_reference,
            "customer_id": customer_id,
            "meter_account_id": meter_account_id
        })