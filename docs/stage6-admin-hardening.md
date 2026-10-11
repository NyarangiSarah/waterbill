# Stage 6 — Administration access controls (10 October 2026)

**Status: locally verified unit/contract tests; full Flask deployment and PostgreSQL testing still pending.**

This stage addresses an unrelated, pre-existing privilege escalation that would otherwise compromise the staging payment operator controls. Several browser admin endpoints required a login but **did not check the acting user's privileges**. The account activation, administrator-driven password reset and user creation endpoints did not require authentication at all. User profile updates accepted the entire HTML form directly as ORM fields, including unapproved sensitive attributes.

## What changed

1. The admin route gate now requires an authenticated browser session, a **fresh database lookup** of the actor, an active and verified account, and explicit current boolean permission flags. Accounts awaiting password reset, suspended accounts and operators with missing privilege rows are denied. An operator's role name or group label is never considered a grant.
2. Every privileged mutation also requires the unpredictable per-session synchronizer token in the `X-CSRF-Token` HTTP header. It is rendered into authenticated dashboard pages, and the JavaScript adapter attaches it to same-origin jQuery XHR for the protected endpoints only. Tokens rotate at login and logout. A request missing its CSRF token is denied before accessing a mutating handler.
3. User account, team, branch, company and privilege mutations now have reviewed route-level permission gates. User profile editing uses an explicit whitelist; email, passwords, account status, branch assignment, verification and privileges cannot be mass-assigned. Team selection is restricted to an existing team in the same branch as the user.
4. New users are initialized server-side as unverified and requiring password setup, even if submitted form fields attempt to override the values. Granting new user groups requires the highest privilege policy.
5. Permission checkboxes now accept only actual boolean database permission columns, reject unknown names and **correctly revoke all flags on an empty submission**; earlier code silently skipped empty updates, leaving elevated privileges in place.
6. The old anonymous `POST /auth/forgotpassword` implementation was disabled because it rotated any account's password from a supplied email address. It now returns HTTP 503 without looking up or mutating accounts. A secure, rate-limited, token-based recovery workflow must replace it before self-service password recovery is reenabled.
7. A source-wide AST gate rejects new or modified high-risk routes without both `@login_required` and `@require_admin`, while isolated tests check active session permissions, CSRF, field injection and role revocation. A separate CI job exercises the actual Flask decorator in a deliberately minimal Flask application.

## Permission policy (conservative until ownership mapping exists)

| Action | Required flags (all explicitly `True`) |
|---|---|
| View other user accounts | `admin_page`, `create_users`, `all_branches_data` |
| Create, approve, suspend or reset a user | `admin_page`, `create_users`, `all_branches_data` |
| Change teams or user groups | `admin_page`, `update_user_group`, `all_branches_data` |
| Edit branches/clusters | `admin_page`, `branches_clusters`, `all_branches_data` |
| Edit company configuration | `admin_page`, `system_settings`, `all_branches_data` |
| Edit user privileges or administrative group/branch | `admin_page`, `update_permissions`, `system_privileges`, `all_branches_data` |

An active, verified user may view **only their own** user profile without administrator flags. This exception grants no mutation permissions. Because the current app does not prove tenant ownership for staff/customer/vending points, branch-limited administration remains denied.

## New browser/UI contract

For an authenticated admin who has loaded a dashboard page, same-origin jQuery operations covered by the new gate receive the token automatically from `static/js/admin/csrf.js`. Custom `fetch` or third-party clients must attach the session's `X-CSRF-Token` header themselves, in addition to a valid session. Do not expose a shared API service key in browser JavaScript. The email field is displayed as read-only until a separately verified email-change procedure exists.

Unauthenticated/missing permission/invalid CSRF/DB outage responses are 401 or login redirect, 403, 403, and 503 respectively. The service intentionally logs database failures without exposing internal exception details to HTTP clients.

## Test and operations checklist

```bash
python -m pytest -q tests/unit
python scripts/check_admin_route_guards.py
python scripts/verify_revision_chain.py
# On CI or a disposable environment with Flask installed:
python -m pip install -r requirements-test.txt -r requirements-http.txt
python -m pytest -q tests/http
# PostgreSQL tests run via .github/workflows/postgres-verification.yml on GitHub.
```

The local offline environment lacked Flask and PostgreSQL packages/services and could not retrieve them, so the **HTTP decorator job and PostgreSQL tests are not claimed as locally passed**. These CI definitions are executable when dependencies and a legitimate CI runner are available, but success is not established until the workflow actually runs.

### Remaining safety gaps

- The full WaterBill Flask app has not been started with a real PostgreSQL database and real browser workflows. UI flows may need further adjustment when exercised end to end.
- A secure, durable self-service password-recovery design must be implemented before re-enabling the route. Legacy reset credentials are emailed in plaintext in existing back-office workflows; this also needs replacement.
- Admin session login lacks a dedicated account lockout/MFA program and several older non-admin endpoints still require a full tenant/privacy authorization review. The Stage 6 scoped route auditor is **not** a full security certification.
- Stage 4–5 staging operator JWT/HMAC identity is not issued by a deployed identity provider. Production payment writing stays disabled. M-Pesa's real asynchronous status/callback authentication and release reconciliation remain unverified.
- Company identity and copyright/licensing rights are not proven by maintainer documentation or an email. Stage 1–6 AI-assisted repairs should be disclosed separately from original human-written history.

**Maintainer/security contact (user-designated, unverified):** kingharryde1@gmail.com. No past commits or authors were altered.
