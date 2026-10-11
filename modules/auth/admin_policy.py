"""Stage 6: explicit, fail-closed privilege and anti-CSRF policy.

This module is deliberately independent of Flask/SQLAlchemy. Its decisions
can be tested without importing the application or touching production data.
Roles, display names, browser-supplied IDs and signed session attributes are
NOT permission grants: the caller must load the current database user.
"""
from __future__ import annotations

import hmac
import re
import secrets
from collections.abc import Mapping
from typing import Any


class AdminAccessDenied(ValueError):
    """A request failed a user, privilege, tenant-scope or CSRF gate."""


# No trustworthy per-user/branch-to-resource ownership mapping is available.
# Require explicit cross-branch grants for every other-user administration.
REQUIRED_ADMIN_FLAGS: dict[str, tuple[str, ...]] = {
    "view_accounts": ("admin_page", "create_users", "all_branches_data"),
    "manage_accounts": ("admin_page", "create_users", "all_branches_data"),
    "manage_groups": ("admin_page", "update_user_group", "all_branches_data"),
    "manage_branch": ("admin_page", "branches_clusters", "all_branches_data"),
    "manage_company": ("admin_page", "system_settings", "all_branches_data"),
    "view_properties": ("admin_page", "system_privileges", "all_branches_data"),
    "manage_properties": ("admin_page", "system_privileges", "all_branches_data"),
    "review_branch_scope": ("admin_page", "branches_clusters", "system_privileges", "all_branches_data"),
    "approve_branch_scope": ("admin_page", "update_permissions", "system_privileges", "all_branches_data"),
    "view_branch": ("admin_page", "branches_clusters", "all_branches_data"),
    "manage_privileges": (
        "admin_page", "update_permissions", "system_privileges", "all_branches_data",
    ),
}

_MUTATING = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_CSRF_SESSION_KEY = "admin_csrf_v1"
_CSRF_PATTERN = re.compile(r"[A-Za-z0-9_-]{32,128}\Z", re.ASCII)


def active_admin_actor(actor: Any) -> bool:
    """Account status check; none of the flags alone denotes active status."""
    return bool(actor is not None and
                isinstance(getattr(actor, "id", None), str) and
                getattr(actor, "user_verified", None) is True and
                getattr(actor, "active_inactive_status", object()) is None and
                getattr(actor, "has_reset_password", True) is False)


def authorize_admin_action(actor: Any, action: str, *, target_id: str | None = None,
                           allow_self: bool = False) -> str:
    """Authorize from the *freshly loaded* database user and permissions.

    Only the read-only profile view may permit a verified active user to view
    their own data. Every other-user access requires explicit global grants.
    """
    flags = REQUIRED_ADMIN_FLAGS.get(action)
    if flags is None or not active_admin_actor(actor):
        raise AdminAccessDenied("Administrative authorization required")
    if (allow_self and action == "view_accounts" and isinstance(target_id, str)
            and hmac.compare_digest(actor.id, target_id)):
        return actor.id
    permissions = getattr(actor, "permissions", None)
    if permissions is None or any(getattr(permissions, flag, None) is not True
                                  for flag in flags):
        raise AdminAccessDenied("Administrative authorization required")
    return actor.id


def csrf_for_session(session_data: Mapping | dict) -> str:
    """Mint an unguessable per-session CSRF value on first trusted page view."""
    token = session_data.get(_CSRF_SESSION_KEY)
    if not isinstance(token, str) or not _CSRF_PATTERN.fullmatch(token):
        token = secrets.token_urlsafe(32)
        session_data[_CSRF_SESSION_KEY] = token
    return token


def validate_admin_csrf(session_data: Mapping, presented: str | None,
                        *, method: str) -> bool:
    """No bypass in staging or TESTING: every privileged mutation is checked."""
    if method not in _MUTATING or not isinstance(presented, str):
        return False
    current = session_data.get(_CSRF_SESSION_KEY)
    if (not isinstance(current, str) or not _CSRF_PATTERN.fullmatch(current) or
            not _CSRF_PATTERN.fullmatch(presented)):
        return False
    return hmac.compare_digest(current, presented)


def discard_admin_csrf(session_data: dict) -> None:
    """Rotate admin CSRF when a user signs in or logs out."""
    session_data.pop(_CSRF_SESSION_KEY, None)


# Direct field whitelist: ORM/model metadata, passwords and verification state
# must never be written from a generic request.form mapping.
_PROFILE_FIELDS = frozenset({"name", "phone", "id_no", "nssf_no", "nhif_no", "team_id"})


def validate_profile_changes(data: Mapping[str, str]) -> dict[str, str | int | None]:
    if not isinstance(data, Mapping) or not data or set(data) - _PROFILE_FIELDS:
        raise ValueError("Only approved personal-profile fields may be edited")
    clean: dict[str, str | int | None] = {}
    for field, raw in data.items():
        if not isinstance(raw, str) or len(raw) > 128:
            raise ValueError("Invalid personal-profile field")
        value = raw.strip()
        if field == "name":
            if len(value) < 2 or len(value) > 128:
                raise ValueError("Invalid full name")
            clean[field] = value
        elif field == "phone":
            if not re.fullmatch(r"\+?[0-9]{9,15}", value, re.ASCII):
                raise ValueError("Invalid phone number")
            clean[field] = value
        elif field == "id_no":
            if not re.fullmatch(r"[0-9]{4,12}", value, re.ASCII) or int(value) > 2147483647:
                raise ValueError("Invalid ID number")
            clean[field] = int(value)
        elif field in {"nssf_no", "nhif_no"}:
            if value and not re.fullmatch(r"[A-Za-z0-9 /.-]{1,128}", value, re.ASCII):
                raise ValueError("Invalid registration number")
            clean[field] = value or None
        elif field == "team_id":
            if value and (not value.isascii() or not value.isdecimal() or
                          not 0 < int(value) <= 2147483647):
                raise ValueError("Invalid team")
            clean[field] = int(value) if value else None
    return clean


def validate_team_scope(*, user_branch_id: int | None, team_branch_id: int | None) -> None:
    """Don't move a user to another branch by changing only team_id."""
    if user_branch_id is None or team_branch_id is None or user_branch_id != team_branch_id:
        raise AdminAccessDenied("Team does not belong to the user's branch")


def compile_permission_update(allowed: Mapping[str, bool], selected) -> dict[str, bool]:
    """Normalize a checkbox form to an exact boolean permission replacement.

    Previously empty submissions preserved old privileges and unknown fields
    could be accepted as model attributes. Both are forbidden.
    """
    if not isinstance(allowed, Mapping) or not allowed:
        raise ValueError("No permission schema configured")
    if not isinstance(selected, (list, tuple, set, frozenset)) or any(
            not isinstance(flag, str) for flag in selected):
        raise ValueError("Invalid permission submission")
    unknown = set(selected) - set(allowed)
    if unknown:
        raise ValueError("Unknown permission flag")
    chosen = set(selected)
    return {flag: flag in chosen for flag in allowed}
