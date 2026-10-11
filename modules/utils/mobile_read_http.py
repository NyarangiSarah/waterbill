"""Actual Flask entry-point for Stage 8 legacy mobile *read* authorization.

Imported by app.create_app; also exercised by a controlled Flask mini-app in
CI. Shared service bearer validation runs before this adapter in app.py.
There is deliberately no public read-token minting endpoint.
"""
from __future__ import annotations

import os

from flask import g, jsonify, request

from modules.utils.mobile_read_policy import (
    MobileReadDenied, authorize_read_user, authorize_branch_customer_read,
    verify_read_token,
)


def enforce_staging_read(flask_app, orm_db):
    """Allow explicitly approved staging reads only, with fresh DB privileges.

    Returns None to enter the view, otherwise a Flask response/status tuple.
    Fail closed on disabled environments, stale user state and DB outages.
    """
    if os.getenv('PROJECT_ENV', 'development').lower() != 'staging':
        return jsonify({'error': 'Legacy mobile data reads unavailable'}), 503
    read_key = flask_app.config.get('MOBILE_READ_TOKEN_SECRET')
    # Absent, placeholder, equal-key or reused-secret configurations never
    # authorize a read. Production is hard-disabled regardless of keys.
    if (not read_key or read_key in {
            flask_app.config.get('SECRET_KEY'),
            flask_app.config.get('MOBILE_API_TOKEN'),
            flask_app.config.get('OPERATOR_TOKEN_SECRET'),
            flask_app.config.get('PASSWORD_RECOVERY_KEY')}):
        return jsonify({'error': 'Independent read credentials required'}), 503
    try:
        operator_id = verify_read_token(
            request.headers.get('X-Operator-Read-Proof'), read_key,
            endpoint=request.endpoint, path=request.path,
            query=request.query_string,
        )
    except MobileReadDenied:
        return jsonify({'error': 'Operator read proof required'}), 401
    try:
        from db.models.admin.user import User
        operator = orm_db.session.get(User, operator_id)
        try:
            authorize_read_user(operator, operator_id, request.endpoint)
            g.mobile_read_branch_id = None  # globally permitted original path
        except MobileReadDenied:
            # Only single-customer GET can fall back to a scoped SQL query.
            g.mobile_read_branch_id = authorize_branch_customer_read(
                operator, operator_id, request.endpoint)
    except MobileReadDenied:
        return jsonify({'error': 'Read access denied'}), 403
    except Exception:
        try:
            orm_db.session.rollback()
        except Exception:
            pass
        flask_app.logger.exception('Read authorization lookup unavailable')
        return jsonify({'error': 'Read authorization unavailable'}), 503
    g.mobile_read_operator_id = operator_id
    return None
