"""
Module handles users api route request and responses
"""
from flask import jsonify, request
from flask_login import login_required
from modules.auth.admin_gate import require_admin
from modules.admin.permissions import Permissions
from modules.admin.users import Users
#from db.models.admin.user import User
from views import app_views
from modules.utils.encryption import encrypt, check_password

# permissions_tb = Permissions()
# users = Users()


@app_views.route('/api/users/<user_id>/privileges', methods=['POST'], strict_slashes=True)
@login_required
@require_admin("manage_privileges")
def update_user_privileges(user_id):
    """
    Routes to update the user privileges

    Args:
        user_id: The ID of the member

    Returns:
        tuple: Response
    """
    permissions_tb = Permissions()
    users_tb = Users()
    user = users_tb.get(id=user_id)

    if not user:
        return jsonify({'success': False, 'payload': [], 'error': 'No user found'}), 404

    try:
        permissions_tb.update_permissions(user, request.form)
    except ValueError as e:
        return jsonify({'success': False, 'payload': [], 'error': str(e)}), 400
    message = 'User permissions updated successfully'
    return jsonify({'success': True, 'payload': [], 'message': message}), 200  



# @app_views.route("/api/mobile/login", strict_slashes=False, methods=['POST'])
# def mobile_login():
#     data = request.get_json()
#     email = data.get('email')
#     password = data.get('password')

#     if not email or not password:
#         return jsonify({"error": "Email and password required", "success": False}), 400

#     # Fetch user
#     user: User = users.get(email=email, active_inactive_status=None)
#     if not user:
#         return jsonify({"error": "User does not exist", "success": False}), 404

#     if not user.user_verified:
#         return jsonify({"error": "Account not verified", "success": False}), 403

#     if user.has_reset_password:
#         return jsonify({"error": "Password reset required", "success": False}), 403

#     if not check_password(password, user.password):
#         return jsonify({"error": "Invalid login credentials", "success": False}), 401

#     # ✅ Success - return user data (and token if you want JWT later)
#     return jsonify({
#         "success": True,
#         "message": "Login successful",
#         "payload": {
#             "id": user.id,
#             "email": user.email,
#             "name": user.name,  # adjust based on your model
#             "role": getattr(user, "role", None)
#         }
#     }), 200
