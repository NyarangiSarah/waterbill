from flask import Blueprint, request, jsonify
from db.create import db
from modules.customer.customer import Customers

mobile_customer_bp = Blueprint('mobile_customer_bp', __name__)
customer_module = Customers()


@mobile_customer_bp.route('/api/mobile/customers', methods=['POST'])
def create_customer():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "Invalid JSON data"}), 400

        result = customer_module.register_customer(data)
        return jsonify(result), 201

    except ValueError as ve:
        db.session.rollback()
        return jsonify({"error": str(ve)}), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


@mobile_customer_bp.route('/api/mobile/customers', methods=['GET'])
def get_customers():
    try:
        customers = customer_module.get_all_and_serialize()
        return jsonify(customers), 200
    except Exception as e:
        import traceback
        print("❌ Error loading customers:", e)
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@mobile_customer_bp.route('/api/mobile/customers/<customer_number>', methods=['GET'])
def get_customer(customer_number):
    try:
        customer = customer_module.get_customer_by_number(customer_number)
        if not customer:
            return jsonify({"error": "Customer not found"}), 404
        return jsonify(customer), 200
    except Exception as e:
        import traceback
        print("❌ Error loading customer:", e)
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500
