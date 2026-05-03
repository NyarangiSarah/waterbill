# views/mobile/vending_points.py

from flask import Blueprint, request, jsonify
from db.create import db
from modules.vending_point.vending_point import VendingPoints

mobile_vending_bp = Blueprint('mobile_vending_bp', __name__)
vp_module = VendingPoints()


@mobile_vending_bp.route('/api/mobile/vending-points', methods=['POST'])
def create_vending_point():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "Invalid JSON data"}), 400

        new_vp = vp_module.register_vending_point(data)
        return jsonify({
            "message": "Vending Point created successfully",
            "vending_point": vp_module.schema.dump(new_vp)
        }), 201

    except ValueError as ve:
        return jsonify({"error": str(ve)}), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500


@mobile_vending_bp.route('/api/mobile/vending-points', methods=['GET'])
def get_vending_points():
    try:
        vending_points = vp_module.get_all_and_serialize()
        return jsonify(vending_points), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# 🔹 Refactor to use UUIDs instead of int
@mobile_vending_bp.route('/api/mobile/vending-points/<string:id>', methods=['GET'])
def get_vending_point(id):
    try:
        vp = vp_module.get(id=id)  # id is now string UUID
        if not vp:
            return jsonify({"error": "Vending point not found"}), 404
        return jsonify(vp_module.serialize_one(vp)), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
