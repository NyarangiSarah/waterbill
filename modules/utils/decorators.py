from functools import wraps
from flask import request, jsonify
import jwt
import os
from modules.admin.users import Users

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        
        if 'Authorization' in request.headers:
            auth_header = request.headers['Authorization']
            try:
                token = auth_header.split(" ")[1]
            except IndexError:
                return jsonify({
                    'status': 'error',
                    'message': 'Invalid token format'
                }), 401

        if not token:
            return jsonify({
                'status': 'error',
                'message': 'Token is missing'
            }), 401

        try:
            data = jwt.decode(token, os.environ.get('SECRET_KEY'), algorithms=["HS256"])
            current_user = Users().get(id=data['user_id'])
            
            if not current_user:
                return jsonify({
                    'status': 'error',
                    'message': 'Invalid user'
                }), 401

            if not current_user.user_verified or not current_user.active_inactive_status:
                return jsonify({
                    'status': 'error',
                    'message': 'User account is inactive or unverified'
                }), 401

        except jwt.ExpiredSignatureError:
            return jsonify({
                'status': 'error',
                'message': 'Token has expired'
            }), 401
        except jwt.InvalidTokenError:
            return jsonify({
                'status': 'error',
                'message': 'Invalid token'
            }), 401

        return f(*args, **kwargs)
    return decorated 