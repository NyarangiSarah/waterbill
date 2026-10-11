"""Flask adapter for Stage 6 database-backed administration checks.

Permissions always come from a fresh User lookup, not from browser claims or
cached template values. CSRF is verified before a mutating view is entered.
"""
from __future__ import annotations

from functools import wraps
from flask import current_app, jsonify, request, session
from flask_login import current_user

from modules.auth.admin_policy import (
    AdminAccessDenied, authorize_admin_action, validate_admin_csrf,
)


def require_admin(action: str, *, allow_self: bool = False):
    """Protect one view; put AFTER @login_required and BEFORE the function."""
    def decorate(view):
        @wraps(view)
        def guarded(*args, **kwargs):
            if not current_user.is_authenticated:
                return jsonify({"success": False, "error": "Login required"}), 401
            try:
                from db.create import db
                from db.models.admin.user import User
                actor = db.session.get(User, current_user.get_id())
                authorize_admin_action(
                    actor, action, target_id=kwargs.get("user_id"), allow_self=allow_self,
                )
            except AdminAccessDenied:
                return jsonify({"success": False, "error": "Administrator access denied"}), 403
            except Exception:
                # The DB import itself might have failed; rollback only if
                # the session is actually available. Never enter the view.
                try:
                    db.session.rollback()
                except Exception:
                    pass
                current_app.logger.exception("Admin authorization lookup unavailable")
                return jsonify({"success": False, "error": "Authorization unavailable"}), 503
            if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
                presented = request.headers.get("X-CSRF-Token")
                # An HTTP header (not an untrusted cross-origin form body) is
                # mandatory for XHR calls and never echoed in errors.
                if not validate_admin_csrf(session, presented, method=request.method):
                    return jsonify({"success": False, "error": "Invalid CSRF token"}), 403
            return view(*args, **kwargs)
        guarded.admin_action = action
        return guarded
    return decorate
