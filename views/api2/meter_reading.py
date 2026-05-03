# views/mobile/meter_readings.py

from flask import Blueprint, request, jsonify
from datetime import datetime, date
from modules.meter_reading.meter_reading import MeterReadingService

mobile_meter_reading_bp = Blueprint('mobile_meter_reading_bp', __name__)

@mobile_meter_reading_bp.route('/api/mobile/meter-readings', methods=['POST'])
def create_meter_reading():
    """
    Create meter reading and generate bill automatically
    
    Expected JSON payload:
    {
        "meter_account_id": 123,
        "current_reading": 1250.50,
        "reading_method": "actual",
        "photo_evidence": "base64_string_or_file_path",
        "reading_date": "2025-08-20",
        "manual_amount": null
    }
    """
    try:
        data = request.get_json()
        print(f"DEBUG: Received meter reading data: {data}")

        if not data:
            return jsonify({"error": "Invalid JSON data"}), 400

        # Validate required fields
        required_fields = ['meter_account_id']
        missing_fields = [field for field in required_fields if field not in data or data[field] is None]
        if missing_fields:
            return jsonify({"error": f"Missing required fields: {', '.join(missing_fields)}"}), 400

        # Parse reading date if provided
        reading_date = None
        if data.get("reading_date"):
            reading_date = datetime.strptime(data["reading_date"], "%Y-%m-%d").date()

        # Call the service layer
        result = MeterReadingService.process_meter_reading(
            meter_account_id=data["meter_account_id"],
            current_reading=data.get("current_reading"),
            reading_method=data.get("reading_method", "actual"),
            photo_evidence=data.get("photo_evidence"),
            reading_date=reading_date,
            manual_amount=data.get("manual_amount")
        )

        if result['success']:
            return jsonify({
                "message": result['message'],
                "meter_reading": result['meter_reading'],
                "bill_details": result['bill_details']
            }), 201
        else:
            return jsonify({
                "error": result['error'],
                "message": result['message']
            }), 400

    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400
    except Exception as e:
        print(f"DEBUG: Error creating meter reading: {str(e)}")
        return jsonify({"error": str(e)}), 500


@mobile_meter_reading_bp.route('/api/mobile/meter-readings', methods=['GET'])
def get_meter_readings():
    """
    Get all meter readings with optional filtering
    Query parameters:
    - meter_account_id: Filter by meter account
    - start_date: Filter readings from this date
    - end_date: Filter readings until this date
    - limit: Limit number of results (default 50)
    """
    try:
        # Get query parameters
        meter_account_id = request.args.get('meter_account_id', type=int)
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        limit = request.args.get('limit', 50, type=int)

        # Call the service layer
        readings_list = MeterReadingService.get_meter_readings(
            meter_account_id=meter_account_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit
        )

        return jsonify(readings_list), 200

    except Exception as e:
        print(f"DEBUG: Error getting meter readings: {str(e)}")
        return jsonify({"error": str(e)}), 500


@mobile_meter_reading_bp.route('/api/mobile/meter-readings/<string:reading_id>/bill', methods=['GET'])
def get_bill_by_reading(reading_id):
    """
    Get bill details for a specific meter reading
    """
    try:
        # Call the service layer
        bill_details = MeterReadingService.get_bill_by_reading_id(reading_id)

        return jsonify({
            "message": "Bill details retrieved successfully",
            "bill_details": bill_details
        }), 200

    except ValueError as ve:
        return jsonify({"error": str(ve)}), 404
    except Exception as e:
        print(f"DEBUG: Error getting bill details: {str(e)}")
        return jsonify({"error": str(e)}), 500


@mobile_meter_reading_bp.route('/api/mobile/customers/<string:customer_id>/meter-accounts', methods=['GET'])
def get_customer_meter_accounts(customer_id):
    """
    Get all meter accounts for a specific customer
    Useful for mobile app to show customer's meters before taking readings
    """
    try:
        # Call the service layer
        customer_data = MeterReadingService.get_customer_meter_accounts(customer_id)

        return jsonify(customer_data), 200

    except ValueError as ve:
        return jsonify({"error": str(ve)}), 404
    except Exception as e:
        print(f"DEBUG: Error getting customer meter accounts: {str(e)}")
        return jsonify({"error": str(e)}), 500


@mobile_meter_reading_bp.route('/api/mobile/meter-accounts/<int:meter_account_id>/initial-reading', methods=['POST'])
def set_initial_meter_reading(meter_account_id):
    """
    Set initial reading for a new meter account
    
    Expected JSON payload:
    {
        "initial_reading": 6589.0
    }
    """
    try:
        data = request.get_json()

        if not data or 'initial_reading' not in data:
            return jsonify({"error": "initial_reading is required"}), 400

        # Call the service layer
        result = MeterReadingService.set_initial_meter_reading(
            meter_account_id=meter_account_id,
            initial_reading=data['initial_reading']
        )

        if result['success']:
            return jsonify({
                "message": result['message'],
                "meter_account_id": result['meter_account_id'],
                "initial_reading": result['initial_reading']
            }), 200
        else:
            return jsonify({
                "error": result['error'],
                "message": result['message']
            }), 400

    except Exception as e:
        print(f"DEBUG: Error setting initial meter reading: {str(e)}")
        return jsonify({"error": str(e)}), 500