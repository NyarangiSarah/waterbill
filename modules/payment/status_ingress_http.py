"""Disabled-by-default internal staging Daraja status callback quarantine.

A reverse proxy controlled by the operator must inject an HMAC signature over
exact incoming bytes after applying its independent ingress controls. Daraja
does not itself sign these callbacks. This route stores *untrusted* metadata,
never marks a payment completed and cannot be used for production settlement.
"""
from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from db.create import db
from modules.payment.status_quarantine import (
    MAX_CALLBACK_BYTES, QuarantineError, ingest_signed_callback,
)

stage12_daraja_bp = Blueprint('stage12_daraja_bp', __name__,
                             url_prefix='/internal/staging/daraja/status')


@stage12_daraja_bp.post('/<kind>')
def receive_status(kind):
    settings = current_app.config
    if (settings.get('PROJECT_ENVIRONMENT') != 'staging' or
            settings.get('STAGE12_DARAJA_STATUS_INTAKE_ENABLED') is not True or
            kind not in ('result', 'timeout')):
        return jsonify({'error': 'Status intake is disabled'}), 503
    # Refuse HTTP even behind an unconfigured proxy. A trusted proxy must set
    # the effective HTTPS scheme safely; do NOT trust raw X-Forwarded-Proto.
    if not request.is_secure:
        return jsonify({'error': 'HTTPS is required'}), 403
    if (request.mimetype != 'application/json' or request.query_string or
            request.content_length is None or
            not 0 < request.content_length <= MAX_CALLBACK_BYTES):
        return jsonify({'error': 'Invalid status request envelope'}), 413
    body = request.get_data(cache=False, as_text=False)
    other_secrets = tuple(str(settings.get(key) or '') for key in (
        'SECRET_KEY', 'MOBILE_API_TOKEN', 'OPERATOR_TOKEN_SECRET',
        'MOBILE_READ_TOKEN_SECRET', 'PASSWORD_RECOVERY_KEY',
    ))
    try:
        recorded = ingest_signed_callback(
            db.engine, body=body, kind=kind,
            timestamp=request.headers.get('X-WaterBill-Status-Timestamp'),
            signature=request.headers.get('X-WaterBill-Status-Signature'),
            secret=settings.get('STAGE12_DARAJA_INGRESS_SECRET'),
            deployment=settings['PROJECT_ENVIRONMENT'], enabled=True,
            other_secrets=other_secrets,
        )
    except QuarantineError:
        return jsonify({'error': 'Untrusted status notice rejected'}), 403
    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.error('Status quarantine database unavailable')
        return jsonify({'error': 'Status quarantine unavailable'}), 503
    return jsonify({'accepted_for_review': True, 'duplicate': recorded.duplicate,
                    'payment_verified': False, 'financial_posting_permitted': False}), 202
