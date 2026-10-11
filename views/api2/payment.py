from flask import Blueprint, request, jsonify
from datetime import datetime
from modules.payment.payment import PaymentService
from modules.payment.settlement_service import SettlementService, LedgerNotFound
from modules.payment.ledger_rules import LedgerConflict
from modules.utils.operator_policy import OperatorAuthError
from flask import current_app, g

mobile_payment_bp = Blueprint("mobile_payment_bp", __name__)

@mobile_payment_bp.route("/api/mobile/payments", methods=["POST"])
def create_payment():
    """
    Record a customer payment
    
    Expected JSON payload:
    {
        "customer_id": "uuid",  # Optional - verified by trusted backend
        "meter_account_id": "uuid",  # Optional - verified by trusted backend
        "amount": "1000.00",
        "mpesa_transaction_id": "QWE123XYZ",
        "mpesa_phone_number": "254712345678",
        "account_reference": "ACC-001"  # This should be the METER NUMBER per your doc
    }
    """
    try:
        data = request.get_json()

        if not data:
            return jsonify({"success": False, "error": "Invalid JSON data"}), 400

        # Validate required fields
        required_fields = ["amount", "mpesa_transaction_id", "mpesa_phone_number"]
        missing = [field for field in required_fields if field not in data or data[field] is None]
        
        if missing:
            return jsonify({
                "success": False, 
                "error": f"Missing required fields: {', '.join(missing)}"
            }), 400

        # Never permit a client to assert gateway settlement status.
        if any(field in data for field in (
            "status", "allocation_status", "bill_id", "payment_reference"
        )):
            return jsonify({"success": False, "error":
                            "Status and bill settlement fields are read-only"}), 400
        
        # Create payment using your updated service
        result = PaymentService.create_payment(data)

        if result["success"]:
            return jsonify({
                "success": True,
                "message": result["message"],
                "payment": result["payment"].schema.dump(result["payment"]) if hasattr(result["payment"], 'schema') else None,
                "payment_id": result["payment"].id,
                "duplicate": result["duplicate"],
                "allocation_details": result.get("allocation_details", {}),
                "auto_allocated": result.get("allocation_details", {}).get("auto_allocated", False)
            }), 201 if not result["duplicate"] else 200
        else:
            return jsonify({
                "success": False,
                "error": result["message"]
            }), 400

    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except Exception:
        return jsonify({"success": False, "error": "Payment processing failed"}), 500


@mobile_payment_bp.route("/api/mobile/payments", methods=["GET"])
def get_payments():
    """
    List all payments with optional filters
    """
    try:
        # Get query parameters for filtering
        customer_id = request.args.get('customer_id')
        status = request.args.get('status')
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        
        # Convert date strings to datetime objects
        if start_date:
            start_date = datetime.fromisoformat(start_date)
        if end_date:
            end_date = datetime.fromisoformat(end_date)
        
        payments = PaymentService.list_payments(
            customer_id=customer_id,
            status=status,
            start_date=start_date,
            end_date=end_date
        )
        
        return jsonify({
            "success": True,
            "message": f"Retrieved {len(payments)} payments",
            "payments": [payment.schema.dump(payment) for payment in payments],
            "count": len(payments)
        }), 200

    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except Exception:
        return jsonify({"success": False, "error": "Unexpected server error"}), 500


@mobile_payment_bp.route("/api/mobile/payments/<string:payment_id>", methods=["GET"])
def get_payment(payment_id):
    """
    Get single payment details
    """
    try:
        payment = PaymentService.get_payment(payment_id)
        if not payment:
            return jsonify({
                "success": False,
                "error": "Payment not found"
            }), 404

        return jsonify({
            "success": True,
            "message": "Payment retrieved successfully",
            "payment": payment.schema.dump(payment)
        }), 200

    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except Exception:
        return jsonify({"success": False, "error": "Unexpected server error"}), 500


@mobile_payment_bp.route("/api/mobile/payments/<string:payment_id>/allocate", methods=["POST"])
def allocate_payment(payment_id):
    """
    Manually allocate a payment to a customer/meter
    This is for the admin/owner function mentioned in your document
    
    Expected JSON payload:
    {
        "customer_id": 1,
        "meter_account_id": 2
    }
    """
    try:
        data = request.get_json()
        
        if (not isinstance(data, dict) or not data.get('customer_id')
                or not data.get('meter_account_id')):
            return jsonify({
                "success": False,
                "error": "customer_id and meter_account_id are required"
            }), 400
        
        result = PaymentService.allocate_payment(
            payment_id=payment_id,
            customer_id=data['customer_id'],
            meter_account_id=data.get('meter_account_id')
        )
        
        if result["success"]:
            return jsonify({
                "success": True,
                "message": result["message"],
                "payment": result["payment"].schema.dump(result["payment"]) if result["payment"] else None,
                "allocation_details": result.get("allocation_details", {})
            }), 200
        else:
            return jsonify({
                "success": False,
                "error": result["message"]
            }), 404 if "not found" in result["message"].lower() else 400
        
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except Exception:
        return jsonify({"success": False, "error": "Unexpected server error"}), 500


@mobile_payment_bp.route("/api/mobile/payments/pending", methods=["GET"])
def get_pending_payments():
    """
    Get all payments that need manual allocation
    This is for the admin/owner to see payments that couldn't be auto-allocated
    """
    try:
        from db.models import AllocationStatus

        payments = PaymentService.list_payments()
        pending_manual = [p for p in payments
                          if p.allocation_status == AllocationStatus.PENDING_MANUAL]
        
        return jsonify({
            "success": True,
            "message": f"Found {len(pending_manual)} payments requiring manual allocation",
            "pending_payments": [payment.schema.dump(payment) for payment in pending_manual],
            "count": len(pending_manual)
        }), 200
        
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except Exception:
        return jsonify({"success": False, "error": "Unexpected server error"}), 500


@mobile_payment_bp.route("/api/mobile/payments/report", methods=["GET"])
def payments_report():
    """
    Generate payments report for a date range
    """
    try:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        
        if not start_date or not end_date:
            return jsonify({
                "success": False,
                "error": "start_date and end_date are required"
            }), 400
        
        # Convert to datetime objects
        start_date = datetime.fromisoformat(start_date)
        end_date = datetime.fromisoformat(end_date)
        
        report = PaymentService.generate_payments_report(start_date, end_date)
        
        return jsonify({
            "success": True,
            "message": f"Generated report for {report['period']['start_date']} to {report['period']['end_date']}",
            **report
        }), 200
        
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except Exception:
        return jsonify({"success": False, "error": "Unexpected server error"}), 500


@mobile_payment_bp.route("/api/mobile/payments/<string:payment_id>/status", methods=["PUT"])
def update_payment_status(payment_id):
    """
    Close a pending/unverified payment as failed or cancelled.
    Only independently verified notices may be recorded as completed;
    use POST /reverse to reverse a completed payment with ledger entries.
    """
    try:
        from db.models import PaymentStatus
        
        data = request.get_json()
        if not data or not data.get('status'):
            return jsonify({
                "success": False,
                "error": "status is required"
            }), 400
        
        # Convert string to enum
        try:
            new_status = PaymentStatus(data['status'].lower())
        except ValueError:
            return jsonify({
                "success": False,
                "error": f"Invalid status. Must be one of: {[s.value.lower() for s in PaymentStatus]}"
            }), 400
        
        result = PaymentService.update_status(payment_id, new_status)
        
        if result["success"]:
            return jsonify({
                "success": True,
                "message": result["message"],
                "payment": result["payment"].schema.dump(result["payment"]) if result["payment"] else None
            }), 200
        else:
            return jsonify({
                "success": False,
                "error": result["message"]
            }), 404 if "not found" in result["message"].lower() else 400
        
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except Exception:
        return jsonify({"success": False, "error": "Unexpected server error"}), 500


@mobile_payment_bp.route("/api/mobile/payments/<string:payment_id>", methods=["DELETE"])
def delete_payment(payment_id):
    """Disallow destructive deletion of financial transactions."""
    return jsonify({"success": False, "error":
                    "Payment deletion is disabled; use a documented reversal"}), 405


def _settlement_error(exc):
    if isinstance(exc, LedgerNotFound):
        code = 404
    elif isinstance(exc, LedgerConflict):
        code = 409
    else:
        code = 400
    return jsonify({"success": False, "error": str(exc)}), code


def _internal_actor():
    # An individual identity was resolved from current database state by the
    # stage 4 before_request gate. Never fall back to the shared bearer actor.
    operator_id = getattr(g, "operator_id", None)
    if not operator_id:
        raise OperatorAuthError("Operator authentication required")
    return operator_id


@mobile_payment_bp.route("/api/mobile/payments/<string:payment_id>/settlements", methods=["POST"])
def apply_bill_settlement(payment_id):
    """Post a confirmed credit against one bill's new water charges."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "JSON object required"}), 400
    if not data.get("bill_id") or "amount" not in data:
        return jsonify({"success": False, "error": "bill_id and amount are required"}), 400
    try:
        result = SettlementService.apply(
            payment_id, data["bill_id"], data["amount"],
            operation_key=request.headers.get("Idempotency-Key"),
            actor_id=_internal_actor(),
        )
        item = result["entry"]
        return jsonify({
            "success": True, "entry_id": item.id, "payment_id": item.payment_id,
            "bill_id": item.bill_id, "amount": format(item.amount, ".2f"),
            "duplicate": result["duplicate"],
        }), 200 if result["duplicate"] else 201
    except (ValueError, LedgerConflict) as exc:
        return _settlement_error(exc)
    except Exception:
        current_app.logger.exception("Settlement failed")
        return jsonify({"success": False, "error": "Settlement processing failed"}), 500


@mobile_payment_bp.route("/api/mobile/payments/<string:payment_id>/reverse", methods=["POST"])
def reverse_recorded_payment(payment_id):
    """An *already verified* refund/reversal event from the trusted backend."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "error": "JSON object required"}), 400
    try:
        result = SettlementService.reverse_payment(
            payment_id, operation_key=request.headers.get("Idempotency-Key"),
            actor_id=_internal_actor(), reason=data.get("reason"),
        )
        return jsonify({
            "success": True, "payment_id": payment_id,
            "reversal_id": result["reversal"].id,
            "reversed_entries": result["reversed_entries"],
            "duplicate": result["duplicate"],
        }), 200 if result["duplicate"] else 201
    except (ValueError, LedgerConflict) as exc:
        return _settlement_error(exc)
    except Exception:
        current_app.logger.exception("Reversal processing failed")
        return jsonify({"success": False, "error": "Reversal processing failed"}), 500


@mobile_payment_bp.route("/api/mobile/payments/<string:payment_id>/settlements", methods=["GET"])
def payment_settlement_history(payment_id):
    """Read audit entries without deleting or rewriting payment history."""
    try:
        entries = SettlementService.history(payment_id)
        return jsonify({"success": True, "entries": [{
            "id": entry.id, "bill_id": entry.bill_id,
            "payment_id": entry.payment_id, "entry_type": entry.entry_type,
            "amount": format(entry.amount, ".2f"),
            "reverses_entry_id": entry.reverses_entry_id,
            "operation_key": entry.operation_key,
            "actor_id": entry.actor_id,
            "recorded_at": entry.recorded_at.isoformat(),
        } for entry in entries]}), 200
    except (ValueError, LedgerConflict) as exc:
        return _settlement_error(exc)
    except Exception:
        current_app.logger.exception("Settlement history failed")
        return jsonify({"success": False, "error": "Unable to read settlement history"}), 500
