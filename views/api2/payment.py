from flask import Blueprint, request, jsonify
from datetime import datetime, date
from modules.payment.payment import PaymentService

mobile_payment_bp = Blueprint("mobile_payment_bp", __name__)

@mobile_payment_bp.route("/api/mobile/payments", methods=["POST"])
def create_payment():
    """
    Record a customer payment
    
    Expected JSON payload:
    {
        "customer_id": 1,  # Optional - if known from phone number lookup
        "meter_account_id": 2,  # Optional - if known from phone number lookup
        "bill_id": 5,  # Optional
        "amount": 1000.00,
        "mpesa_transaction_id": "QWE123XYZ",
        "mpesa_phone_number": "254712345678",
        "account_reference": "ACC-001"  # This should be the METER NUMBER per your doc
    }
    """
    try:
        data = request.get_json()
        print(f"DEBUG: Received payment data: {data}")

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

        # DON'T manually set status - let the service handle it based on business logic
        # Remove any status fields from the data to prevent conflicts
        data.pop('status', None)
        data.pop('allocation_status', None)
        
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

    except Exception as e:
        print(f"DEBUG: Error creating payment: {str(e)}")
        return jsonify({
            "success": False,
            "error": f"Payment processing failed: {str(e)}"
        }), 500


@mobile_payment_bp.route("/api/mobile/payments", methods=["GET"])
def get_payments():
    """
    List all payments with optional filters
    """
    try:
        # Get query parameters for filtering
        customer_id = request.args.get('customer_id', type=int)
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

    except Exception as e:
        print(f"DEBUG: Error listing payments: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@mobile_payment_bp.route("/api/mobile/payments/<int:payment_id>", methods=["GET"])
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

    except Exception as e:
        print(f"DEBUG: Error getting payment details: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@mobile_payment_bp.route("/api/mobile/payments/<int:payment_id>/allocate", methods=["POST"])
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
        
        if not data or not data.get('customer_id'):
            return jsonify({
                "success": False,
                "error": "customer_id is required"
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
        
    except Exception as e:
        print(f"DEBUG: Error allocating payment: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@mobile_payment_bp.route("/api/mobile/payments/pending", methods=["GET"])
def get_pending_payments():
    """
    Get all payments that need manual allocation
    This is for the admin/owner to see payments that couldn't be auto-allocated
    """
    try:
        from db.models import PaymentStatus, AllocationStatus
        
        payments = PaymentService.list_payments(status=PaymentStatus.PENDING)
        pending_manual = [p for p in payments if p.allocation_status == AllocationStatus.PENDING_MANUAL.value]
        
        return jsonify({
            "success": True,
            "message": f"Found {len(pending_manual)} payments requiring manual allocation",
            "pending_payments": [payment.schema.dump(payment) for payment in pending_manual],
            "count": len(pending_manual)
        }), 200
        
    except Exception as e:
        print(f"DEBUG: Error getting pending payments: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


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
        
    except Exception as e:
        print(f"DEBUG: Error generating payments report: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@mobile_payment_bp.route("/api/mobile/payments/<int:payment_id>/status", methods=["PUT"])
def update_payment_status(payment_id):
    """
    Update payment status
    
    Expected JSON payload:
    {
        "status": "completed" | "pending" | "failed" | "cancelled"
    }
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
            new_status = PaymentStatus(data['status'].upper())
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
        
    except Exception as e:
        print(f"DEBUG: Error updating payment status: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@mobile_payment_bp.route("/api/mobile/payments/<int:payment_id>", methods=["DELETE"])
def delete_payment(payment_id):
    """
    Delete a payment (use with caution)
    """
    try:
        result = PaymentService.delete_payment(payment_id)
        
        if result["success"]:
            return jsonify({
                "success": True,
                "message": result["message"]
            }), 200
        else:
            return jsonify({
                "success": False,
                "error": result["message"]
            }), 404
        
    except Exception as e:
        print(f"DEBUG: Error deleting payment: {str(e)}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500