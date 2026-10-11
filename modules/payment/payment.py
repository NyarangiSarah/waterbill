from datetime import datetime
from decimal import Decimal
from sqlalchemy import or_
from modules.billing.rules import stored_decimal
from sqlalchemy.orm import joinedload
from sqlalchemy.exc import IntegrityError
from db.create import db
from db.models import Payment, PaymentStatus, AllocationStatus, Customer, MeterAccount


class PaymentService:

    @staticmethod
    def _phone_variants(number):
        """Accept common Kenyan national/E.164 spellings without logging PII."""
        digits = "".join(ch for ch in str(number) if ch.isdigit())
        if len(digits) == 10 and digits.startswith("0"):
            local = digits
            intl = "254" + digits[1:]
        elif len(digits) == 12 and digits.startswith("254"):
            intl = digits
            local = "0" + digits[3:]
        elif len(digits) == 9 and digits[0] in "17":
            intl = "254" + digits
            local = "0" + digits
        else:
            return [str(number).strip()]
        return list(dict.fromkeys((local, intl, "+" + intl)))

    @staticmethod
    def _find_customer_by_phone(number):
        # Ambiguous duplicate contact numbers must not trigger auto-allocation.
        matches = (Customer.query.filter(
            Customer.primary_phone.in_(PaymentService._phone_variants(number))
        ).limit(2).all())
        return matches[0] if len(matches) == 1 else None

    @staticmethod
    def _get_primary_meter_for_customer(customer_id):
        # Do not silently choose an arbitrary meter when a customer has two.
        meters = (MeterAccount.query.filter_by(customer_id=customer_id, status="active")
                  .limit(2).all())
        return meters[0] if len(meters) == 1 else None

    @staticmethod
    def _find_meter_for_customer(customer_id, reference):
        return (MeterAccount.query.filter_by(customer_id=customer_id)
                .filter(or_(MeterAccount.meter_number == reference,
                            MeterAccount.meter_serial_number == reference))
                .first())

    @staticmethod
    def _find_meter_by_number(reference):
        return (MeterAccount.query.filter(
            or_(MeterAccount.meter_number == reference,
                MeterAccount.meter_serial_number == reference)).first())

    @staticmethod
    def create_payment(data: dict):
        """Record an already VERIFIED payment notice from a trusted backend.

        Authentication of the upstream payment event must happen before calling
        this method. Matching a customer or meter is not proof of payment.
        The transaction ID is idempotent independently of payment status.
        """
        amount = stored_decimal(data.get("amount"), name="amount", strictly_positive=True)
        transaction_id = str(data.get("mpesa_transaction_id") or "").strip()
        phone_number = str(data.get("mpesa_phone_number") or "").strip()
        account_reference = data.get("account_reference")
        if not transaction_id or len(transaction_id) > 50:
            raise ValueError("mpesa_transaction_id must contain 1-50 characters")
        if not phone_number or len(phone_number) > 15:
            raise ValueError("mpesa_phone_number must contain 1-15 characters")
        if account_reference is not None and len(str(account_reference)) > 50:
            raise ValueError("account_reference must contain at most 50 characters")

        existing = Payment.query.filter_by(mpesa_transaction_id=transaction_id).first()
        if existing is not None:
            if existing.amount != amount or existing.mpesa_phone_number != phone_number:
                return {"success": False, "message": "Conflicting duplicate transaction"}
            return {"success": True, "message": "Transaction already recorded",
                    "payment": existing, "duplicate": True}

        supplied_customer_id = data.get("customer_id")
        supplied_meter_id = data.get("meter_account_id")
        if supplied_customer_id:
            customer = Customer.query.get(supplied_customer_id)
            if customer is None:
                return {"success": False, "message": "Customer not found"}
        else:
            customer = PaymentService._find_customer_by_phone(phone_number)
        meter = None
        if supplied_meter_id:
            meter = MeterAccount.query.get(supplied_meter_id)
            if meter is None:
                return {"success": False, "message": "Meter account not found"}
            if customer is not None and meter.customer_id != customer.id:
                return {"success": False, "message": "Meter does not belong to customer"}
            if customer is None:
                customer = Customer.query.get(meter.customer_id)
        elif customer is not None and account_reference:
            meter = PaymentService._find_meter_for_customer(customer.id, account_reference)
            if meter is None:
                return {"success": False, "message": "Meter reference does not match customer"}
        elif customer is not None:
            meter = PaymentService._get_primary_meter_for_customer(customer.id)
        elif account_reference:
            meter = PaymentService._find_meter_by_number(account_reference)
            if meter is not None:
                customer = Customer.query.get(meter.customer_id)

        # A verified transaction is completed even if it is still unallocated.
        # Allocation status is independent of gateway settlement status.
        allocated = customer is not None and meter is not None
        allocation = (AllocationStatus.AUTO_ALLOCATED if allocated
                      else AllocationStatus.PENDING_MANUAL)
        payment = Payment(
            mpesa_transaction_id=transaction_id,
            mpesa_phone_number=phone_number,
            amount=amount,
            account_reference=account_reference,
            customer_id=customer.id if customer else None,
            meter_account_id=meter.id if meter else None,
            status=PaymentStatus.COMPLETED,
            allocation_status=allocation,
            allocation_date=datetime.utcnow() if allocated else None,
            payment_date=datetime.utcnow(),
        )
        try:
            db.session.add(payment)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            # Database uniqueness constraint handles concurrent duplicate calls.
            existing = Payment.query.filter_by(mpesa_transaction_id=transaction_id).first()
            if existing is None:
                raise
            if existing.amount != amount or existing.mpesa_phone_number != phone_number:
                return {"success": False, "message": "Conflicting duplicate transaction"}
            return {"success": True, "message": "Transaction already recorded",
                    "payment": existing, "duplicate": True}

        return {
            "success": True,
            "message": "Verified transaction recorded",
            "payment": payment,
            "duplicate": False,
            "allocation_details": {
                "customer_id": payment.customer_id,
                "meter_account_id": payment.meter_account_id,
                "allocation_status": allocation.value,
                "auto_allocated": allocated,
            },
        }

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

        if payment.status != PaymentStatus.COMPLETED:
            return {"success": False, "message": "Only completed payments can be allocated",
                    "payment": None}
        if payment.allocation_status != AllocationStatus.PENDING_MANUAL:
            return {"success": False, "message": "Payment has already been allocated",
                    "payment": None}
        if not customer_id or not meter_account_id:
            return {"success": False,
                    "message": "Both customer_id and meter_account_id are required for allocation",
                    "payment": None}
        if (payment.customer_id is not None and payment.customer_id != customer_id):
            return {"success": False,
                    "message": "Existing customer association requires manual evidence review",
                    "payment": None}
        if (payment.meter_account_id is not None and payment.meter_account_id != meter_account_id):
            return {"success": False,
                    "message": "Existing meter association requires manual evidence review",
                    "payment": None}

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
        payment.allocation_status = AllocationStatus.MANUALLY_ALLOCATED
        payment.status = PaymentStatus.COMPLETED
        payment.allocation_date = datetime.utcnow()
        payment.updated_at = datetime.utcnow()

        try:
            db.session.commit()
            success_message = f"Payment {payment_id} manually allocated to customer {customer_id}"
            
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
                "message": "Failed to allocate payment",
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

        # A client must not turn an unverified pending notice into completed.
        # Settled payments are immutable; use SettlementService.reverse_payment
        # to reverse the accounting entries and record an audit event atomically.
        target = new_status if isinstance(new_status, PaymentStatus) else PaymentStatus(new_status)
        if target == payment.status:
            return {"success": True, "message": "No status change", "payment": payment}
        if payment.status != PaymentStatus.PENDING or target not in {
            PaymentStatus.CANCELLED, PaymentStatus.FAILED
        }:
            return {
                "success": False,
                "message": "Direct settlement status changes are disabled; use verified payment intake or the reversal service",
                "payment": None,
            }
        payment.status = target
        payment.updated_at = datetime.utcnow()
        try:
            db.session.commit()
            return {"success": True, "message": "Pending payment closed", "payment": payment}
        except Exception:
            db.session.rollback()
            return {"success": False, "message": "Failed to update payment status", "payment": None}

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
                    query = query.filter(Payment.status == status_enum)
                except ValueError:
                    # If invalid status string, just use it as is
                    raise ValueError('Invalid payment status')
            elif hasattr(status, 'value'):
                query = query.filter(Payment.status == status)
            else:
                query = query.filter(Payment.status == status)
                
        if start_date and end_date:
            query = query.filter(Payment.payment_date.between(start_date, end_date))
            
        return query.order_by(Payment.payment_date.desc()).all()

    @staticmethod
    def generate_payments_report(start_date, end_date):
        """Generate payments report by date range"""
        payments = PaymentService.list_payments(start_date=start_date, end_date=end_date)
        
        # This endpoint is a payment-event report, NOT a settlement journal.
        # Failed, pending and reversed provider notices are not net receipts.
        total_amount = sum((Decimal(str(p.amount)) for p in payments), Decimal("0.00"))
        completed = [p for p in payments if p.status == PaymentStatus.COMPLETED]
        reversed_items = [p for p in payments if p.status == PaymentStatus.REVERSED]
        pending = [p for p in payments if p.status == PaymentStatus.PENDING]
        # Reversed payments must not appear in the manual allocation queue.
        unallocated = [p for p in completed
                       if p.allocation_status == AllocationStatus.PENDING_MANUAL]

        def total(items):
            return sum((Decimal(str(p.amount)) for p in items), Decimal("0.00"))

        completed_amount = total(completed)
        reversed_amount = total(reversed_items)
        pending_amount = total(pending)
        pending_allocation_amount = total(unallocated)
        return {
            "payments": [p.schema.dump(p) for p in payments],
            "summary": {
                "total_amount": float(total_amount),  # compatibility: gross recorded events
                "gross_recorded_amount_decimal": format(total_amount, ".2f"),
                "net_completed_amount_decimal": format(completed_amount, ".2f"),
                "reversed_amount_decimal": format(reversed_amount, ".2f"),
                "total_count": len(payments),
                "completed_count": len(completed),
                "reversed_count": len(reversed_items),
                "pending_count": len(pending),
                "pending_allocation_count": len(unallocated),
                "completed_amount": float(completed_amount),
                "pending_amount": float(pending_amount),
                "pending_allocation_amount": float(pending_allocation_amount),
            },
            "period": {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat()
            }
        }

    @staticmethod
    def delete_payment(payment_id):
        """Payment deletion is intentionally disabled to preserve audit history."""
        return {"success": False,
                "message": "Payment deletion is disabled; use a documented reversal"}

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