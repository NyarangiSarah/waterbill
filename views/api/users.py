"""
Module handles users api route request and responses
"""
from flask import jsonify, request
from flask_login import login_required
from modules.admin.permissions import Permissions
from modules.admin.users import Users
from views import app_views
from modules.utils.encryption import encrypt


@app_views.route('/api/users/<user_id>/privileges', methods=['POST'], strict_slashes=True)
@login_required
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