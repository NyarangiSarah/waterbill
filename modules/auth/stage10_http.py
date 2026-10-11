"""Staging-only login-bound operator issuer and ownership approval endpoints.

No public minting or arbitrary subject selection: each POST derives identity
from Flask-Login's authenticated account, reloads current database state and
requires a same-origin CSRF-protected HTTPS request. CI tests use a disposable
mini app. Production keeps these APIs disabled regardless of configuration.
"""
from __future__ import annotations

import os
from flask import Blueprint, current_app, jsonify, request, session
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from modules.auth.admin_gate import require_admin
from modules.auth.admin_policy import validate_admin_csrf
from modules.auth.read_grant_issuer import IssuanceDenied, issue_authenticated_read_grant
from modules.auth.scope_review import ReviewDenied, decide_scope, propose_scope, revoke_scope
from modules.auth.stage10_origin import trusted_staging_origin

stage10_bp = Blueprint('stage10_admin', __name__, url_prefix='/api/internal/staging')


@stage10_bp.after_request
def private_responses(response):
    response.headers['Cache-Control'] = 'no-store, private'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


def _precondition():
    if os.getenv('PROJECT_ENV', 'development').lower() != 'staging':
        return jsonify({'error': 'Internal staging operation unavailable'}), 503
    # Secure, same-origin browser POST; no widening via untrusted proxy headers
    # or TESTING shortcuts. CI should use https://localhost as test base_url.
    if not trusted_staging_origin(current_app.config.get('STAGING_ADMIN_ORIGIN'),
                                  request.headers.get('Origin'),
                                  request.host_url, request.is_secure):
        return jsonify({'error': 'Trusted HTTPS origin required'}), 403
    if (not request.is_json or request.content_length is None or
            not 0 < request.content_length <= 1024):
        return jsonify({'error': 'Invalid internal request'}), 400
    if not validate_admin_csrf(session, request.headers.get('X-CSRF-Token'), method='POST'):
        return jsonify({'error': 'Invalid CSRF token'}), 403
    return None


def _database_actor():
    # Row locking serializes per-account issuance rate checks on PostgreSQL.
    from db.create import db
    from db.models.admin.user import User
    actor = (db.session.query(User).filter_by(id=current_user.get_id())
             .with_for_update().one_or_none())
    return db, actor


@stage10_bp.post('/read-grants')
@login_required
def read_grant():
    issue = _precondition()
    if issue is not None:
        return issue
    from modules.auth.read_grant_issuer import GRANT_TTL_SECONDS
    key = current_app.config.get('MOBILE_READ_TOKEN_SECRET')
    if (not key or key in {current_app.config.get('SECRET_KEY'),
                           current_app.config.get('MOBILE_API_TOKEN'),
                           current_app.config.get('OPERATOR_TOKEN_SECRET'),
                           current_app.config.get('PASSWORD_RECOVERY_KEY')}):
        return jsonify({'error': 'Issuer is not configured'}), 503
    db = None
    try:
        db, actor = _database_actor()
        proof = issue_authenticated_read_grant(
            db.session.connection(), actor=actor, session_data=session,
            signing_key=key, request_data=request.get_json(silent=True),
        )
        # Do NOT release the signed proof until the audit write commits.
        db.session.commit()
        return jsonify({'read_proof': proof, 'expires_in': GRANT_TTL_SECONDS}), 201
    except IssuanceDenied:
        if db is not None:
            db.session.rollback()
        return jsonify({'error': 'Read-grant request denied'}), 403
    except Exception:
        if db is not None:
            db.session.rollback()
        current_app.logger.exception('Internal staging read issuer unavailable')
        return jsonify({'error': 'Read-grant issuance unavailable'}), 503


def _scope_action(action: str, review_id: str | None = None):
    rejected = _precondition()
    if rejected is not None:
        return rejected
    db = None
    try:
        data = request.get_json(silent=True)
        db, actor = _database_actor()
        conn = db.session.connection()
        if action == 'propose':
            if not isinstance(data, dict) or set(data) != {
                    'vending_point_id', 'branch_id', 'evidence_sha256'}:
                raise ReviewDenied('Invalid proposal body')
            created_id = propose_scope(conn, actor=actor, **data)
            db.session.commit()
            return jsonify({'review_id': created_id, 'status': 'pending'}), 201
        if data != {}:  # No reviewer, approver, branch or evidence override.
            raise ReviewDenied('Unexpected decision fields')
        if action in {'approve', 'reject'}:
            decide_scope(conn, actor=actor, review_id=review_id, approve=action == 'approve')
            state = 'approved' if action == 'approve' else 'rejected'
        elif action == 'revoke':
            revoke_scope(conn, actor=actor, review_id=review_id)
            state = 'revoked'
        else:
            raise ReviewDenied('Operation is not allowed')
        db.session.commit()
        return jsonify({'review_id': review_id, 'status': state}), 200
    except ReviewDenied:
        if db is not None:
            db.session.rollback()
        return jsonify({'error': 'Review unavailable or not authorized'}), 409
    except IntegrityError:
        if db is not None:
            db.session.rollback()
        return jsonify({'error': 'Review conflicts with existing mapping'}), 409
    except Exception:
        if db is not None:
            db.session.rollback()
        current_app.logger.exception('Internal staging review database unavailable')
        return jsonify({'error': 'Review persistence unavailable'}), 503


@stage10_bp.post('/branch-reviews')
@login_required
@require_admin('review_branch_scope')
def propose():
    return _scope_action('propose')


@stage10_bp.post('/branch-reviews/<review_id>/approve')
@login_required
@require_admin('approve_branch_scope')
def approve(review_id):
    return _scope_action('approve', review_id)


@stage10_bp.post('/branch-reviews/<review_id>/reject')
@login_required
@require_admin('approve_branch_scope')
def reject(review_id):
    return _scope_action('reject', review_id)


@stage10_bp.post('/branch-reviews/<review_id>/revoke')
@login_required
@require_admin('review_branch_scope')
def revoke(review_id):
    return _scope_action('revoke', review_id)
