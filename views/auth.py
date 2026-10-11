from views import app_views
from flask import render_template, redirect, request, url_for, session, json, jsonify
from flask_login import login_user, login_required, logout_user
from db.models.admin.user import User
from db.models.admin.client import Client
from modules.admin.company import Company
from modules.admin.branches import Branches
from modules.admin.user_groups import UserGroups
from modules.admin.users import Users
from modules.admin.clients import Clients
from modules.utils.encryption import check_password
from modules.auth.redirect_policy import safe_login_next
from modules.auth.admin_gate import require_admin
from modules.auth.admin_policy import discard_admin_csrf
from sqlalchemy.exc import IntegrityError
#from flask import Blueprint, request, jsonify
#from werkzeug.security import check_password_hash
import os
import time

company_table = Company()
branches = Branches()
users = Users()
user_groups = UserGroups()
clients = Clients()



SITE_URL = os.environ.get('SITE_URL') or 'http://localhost:5000'


@app_views.route("/login", strict_slashes=False, methods=['POST'])
def login():
    """
    Process the login form on the /login route

    Returns:
        A redirect to the dashboard homepage if the login is successful
        otherwise, a rendered template of the current page with an error message
    """
    email = request.form.get('email')
    password = request.form.get('password')
    # user: User = users.get(email=email)
    user: User = users.get(email=email, active_inactive_status=None)

    # Authenticate before revealing account verification or reset state.
    # Respond identically to unknown users and incorrect passwords.
    if (not user or not isinstance(password, str) or
            not check_password(password, user.password)):
        message = json.dumps({'errors': ['Invalid login credentials'], 'data': {}})
        session['messages'] = message
        return redirect(url_for('app_views.index'), 302)
    if not user.user_verified:
        message = json.dumps({'errors': ['Account verification required'], 'data': {}})
        session['messages'] = message
        return redirect(url_for('app_views.index'), 302)
    if user.has_reset_password:
        return redirect(url_for('app_views.forgot_user_password'), 302)

    discard_admin_csrf(session)
    # Do not place a serialized account/password hash in a signed browser cookie.
    session.pop('user', None)
    # This marker can only be created following actual password verification.
    # It is bound to both the current user and the DB session-revocation epoch.
    session['operator_login_id'] = user.id
    session['operator_login_epoch'] = user.auth_epoch
    session['operator_login_at'] = int(time.time())
    session['auth_epoch'] = user.auth_epoch
    login_user(user)
    next_link = safe_login_next(request.args.get('next'))
    return redirect(next_link or url_for('app_views.dashboard_home'), 302)


@app_views.route("/logout", strict_slashes=False, methods=['GET'])
@login_required
def logout():
    """
    Process the logout form on the /logout route

    Returns:
        A redirect to the login page
    """
    logout_user()
    discard_admin_csrf(session)
    session.pop('user', None)
    session.pop('auth_epoch', None)
    for name in ('operator_login_id', 'operator_login_epoch', 'operator_login_at'):
        session.pop(name, None)
    return redirect(url_for('app_views.index'), 302)


# register user
@app_views.route("/auth/register/user", strict_slashes=False, methods=['POST'])
@login_required
@require_admin("manage_privileges")
def register_user_post():
    """
    Process the registration form on the /register route

    Returns:
        A redirect to the dashboard homepage if the registration is successful
        otherwise, a rendered template of the current page with an error message
    """
    form = request.form
    # passport = request.files['passport']
    try:
        user = users.register_users(form)
    except ValueError as e:
        return jsonify({"error": str(e), 'success': False}), 400
    except IntegrityError:
        return jsonify({"error": 'User with that phone number exists', 'success': False}), 400
    except Exception:
        return jsonify({"error": 'Registration temporarily unavailable', 'success': False}), 503
    return jsonify({"success": True, 'message': 'User created successfully.', 'payload': {'id': user.id}}), 201


@app_views.route("/auth/register/verify", strict_slashes=False, methods=['GET'])
def register_verify():
    """
    Process the registration form on the /register route

    Returns:
        A redirect to the dashboard homepage if the registration is successful
        otherwise, a rendered template of the current page with an error message
    """
    # Legacy emailed passwords are no longer accepted for registration.
    return render_template('auth/recovery_help.html')


@app_views.route("/auth/reset", strict_slashes=False, methods=['GET'])
def reset_user_password():
    """
    Process the registration form on the /register route

    Returns:
        A redirect to the dashboard homepage if the registration is successful
        otherwise, a rendered template of the current page with an error message
    """
    # Replace the obsolete current-password reset form with recovery request.
    return redirect(url_for('app_views.forgot_user_password'), 302)


@app_views.route("/auth/forgotpassword", strict_slashes=False, methods=['GET'])
def forgot_user_password():
    """
    Process the forgot passord req form

    """
    return render_template("/auth/forgot_password.html")


@app_views.route("/auth/register/verify", strict_slashes=False, methods=['POST'])
def register_verify_get():
    """Retired: credentials emailed under legacy code are not a proof of identity."""
    return jsonify({'error': 'Use the one-time email invitation link'}), 410


@app_views.route("/auth/reset/verify", strict_slashes=False, methods=['POST'])
def reset_verify_get():
    """Retired: credential recovery requires a redeemed one-time email token."""
    return jsonify({'error': 'Use the one-time email recovery link'}), 410


# @app_views.route("/register/confirm", strict_slashes=False, methods=['GET'])
# def confirm_email():
#     """
#     Process the registration form on the /register route
#
#     Returns:
#         A redirect to the dashboard homepage if the registration is successful
#         otherwise, a rendered template of the current page with an error message
#     """
#     email = request.args.get('email')
#     user: User = users.get(email=email)
#     if user and user.email_verified is False:
#         user.email_verified = True
#         user.save()
#         message = json.dumps({'success': 'Email verified. Administrator will verify '
#                                          'your details and grant you access to the system', 'data': {}})
#         session['messages'] = message
#         return redirect(url_for('app_views.index'), 302)
#     elif user and user.email_verified is True:
#         message = json.dumps({'errors': ['Email already verified'], 'data': {}})
#         session['messages'] = message
#         return redirect(url_for('app_views.index'), 302)
#     else:
#         message = json.dumps({'errors': ['Invalid link address'], 'data': {}})
#         session['messages'] = message
#         return redirect(url_for('app_views.index'), 302)


@app_views.route("/auth/register/resend_verification_email/<user_id>", strict_slashes=False, methods=['POST'])
@login_required
@require_admin("manage_accounts")
def resend_verification_email(user_id):
    """
    Process the registration form on the /register route

    Returns:
        A redirect to the dashboard homepage if the registration is successful
        otherwise, a rendered template of the current page with an error message
    """
    users_table = Users()
    user = users_table.get(id=user_id)
    if not user:
        return jsonify({"error": "User not found", 'success': False}), 404
    if user.user_verified is True:
        return jsonify({"error": "Email already verified", 'success': False}), 400
    try:
        users_table.resend_verification_email(user)
    except Exception:
        return jsonify({"error": 'Invitation email unavailable', 'success': False}), 503
    return jsonify({"success": True, 'message': 'Email sent successfully.'}), 201


# reset user password
@app_views.route("/auth/reset_password/<user_id>", strict_slashes=False, methods=['POST'])
@login_required
@require_admin("manage_accounts")
def reset_password(user_id):
    """
    Process the registration form on the /register route

    Returns:
        A redirect to the dashboard homepage if the registration is successful
        otherwise, a rendered template of the current page with an error message
    """
    users_table = Users()
    user = users_table.get(id=user_id)
    if not user:
        return jsonify({"error": "User not found", 'success': False}), 404
    if user.user_verified is False:
        return jsonify({"error": "User not verified", 'success': False}), 400
    try:
        users_table.reset_password(user)
    except Exception:
        return jsonify({"error": 'Recovery email unavailable', 'success': False}), 503
    return jsonify({"success": True, 'message': 'Password reset successfully.'}), 201


# second reset user password
@app_views.route("/auth/forgotpassword", strict_slashes=False, methods=['POST'])
def forgot_password():
    """Always return the same result for known, unknown and throttled emails."""
    from modules.auth.recovery_service import request_staff_recovery, RecoveryUnavailable
    from modules.auth.recovery_core import normalize_email
    data = request.get_json(silent=True)
    email = request.form.get('email') or (data.get('email') if isinstance(data, dict) else None)
    if not normalize_email(email):
        return jsonify({'error': 'Enter a valid email address'}), 400
    try:
        request_staff_recovery(email, remote_ip=request.remote_addr or 'unknown')
    except RecoveryUnavailable:
        return jsonify({'error': 'Recovery is temporarily unavailable'}), 503
    return jsonify({'success': True,
                    'message': 'If the account is eligible, instructions will be emailed.'}), 200


@app_views.route("/auth/recover", strict_slashes=False, methods=['GET'])
def recovery_form():
    """No secret in GET path/query; the browser receives it only as a fragment."""
    from flask import make_response
    import secrets
    if request.query_string:
        return jsonify({'error': 'Invalid recovery link'}), 400
    nonce = secrets.token_urlsafe(20)
    res = make_response(render_template('auth/recover_link.html', script_nonce=nonce))
    res.headers['Cache-Control'] = 'no-store, private, max-age=0'
    res.headers['Referrer-Policy'] = 'no-referrer'
    res.headers['X-Robots-Tag'] = 'noindex, nofollow'
    res.headers['Content-Security-Policy'] = (
        "default-src 'none'; script-src 'nonce-" + nonce +
        "'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
    return res


@app_views.route("/auth/recover", strict_slashes=False, methods=['POST'])
def recovery_submit():
    """Account-locked, atomic single-use exchange; no raw tokens logged."""
    from modules.auth.recovery_service import consume_account_link, RecoveryUnavailable
    from modules.auth.recovery_core import RecoveryRejected
    token = request.form.get('token')
    try:
        consume_account_link(raw_token=token, new_password=request.form.get('new_password'),
                             confirm_password=request.form.get('confirm_password'))
    except RecoveryRejected:
        return jsonify({'error': 'Invalid or expired link or invalid password'}), 400
    except RecoveryUnavailable:
        return jsonify({'error': 'Recovery is temporarily unavailable'}), 503
    # Old sessions are invalidated through account.auth_epoch in the DB.
    response = jsonify({'success': True, 'message': 'Password updated; please sign in again.'})
    response.headers['Cache-Control'] = 'no-store, private, max-age=0'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response, 200


@app_views.route("/auth/activate_or_deactivate_user/<user_id>", strict_slashes=False, methods=['POST'])
@login_required
@require_admin("manage_accounts")
def activate_or_deactivate_user(user_id):
    """
    Process that suspends or restores user

    Returns:
        A reload if the registration is successful
        otherwise, a rendered template of the current page with an error message
    """
    users_table = Users()
    user = users_table.get(id=user_id)
    if not user:
        return jsonify({"error": "User not found", 'success': False}), 404
    if user.user_verified is False:
        return jsonify({"error": "User not verified", 'success': False}), 400
    try:
        active_inactive_status = None if user.active_inactive_status and user.active_inactive_status != None else 'yes'
        user.update_mult_cols(active_inactive_status=active_inactive_status)
    except ValueError as e:
        return jsonify({"error": str(e), 'success': False}), 400
    return jsonify({"success": True, 'message': 'Processed successfully.'}), 201


# // CLIENT SERVICES
@app_views.route("/auth/register/client", strict_slashes=False, methods=['POST'])
@login_required
@require_admin("manage_accounts")
def register_client_post():
    """
    Process the registration form on the /register/client route

    Returns:
        A redirect to the dashboard homepage if the registration is successful
        otherwise, a rendered template of the current page with an error message
    """
    form = request.form
    try:
        client = clients.register_clients(form)
    except ValueError as e:
        return jsonify({"error": str(e), 'success': False}), 400
    except IntegrityError:
        return jsonify({"error": 'Account with that email or phone number exists', 'success': False}), 400
    except Exception:
        return jsonify({"error": 'Registration temporarily unavailable', 'success': False}), 503
    return jsonify({"success": True, 'message': 'Account created successfully.', 'payload': {'id': client.id}}), 201

# Phone login

# @app_views.route("/api/auth/login", strict_slashes=False, methods=['POST'])
# def api_login():
#     """
#     Login endpoint for mobile apps (JSON API).
#     """
#     data = request.get_json()
#     email = data.get('email')
#     password = data.get('password')

#     if not email or not password:
#         return jsonify({"error": "Email and password required", "success": False}), 400

#     user: User = users.get(email=email, active_inactive_status=None)

#     if not user:
#         return jsonify({"error": "User not found", "success": False}), 404

#     if not user.user_verified:
#         return jsonify({"error": "Account not verified", "success": False}), 403

#     if not check_password(password, user.password):
#         return jsonify({"error": "Invalid credentials", "success": False}), 401

#     # Success: return user info
#     return jsonify({
#         "success": True,
#         "message": "Login successful",
#         "user": user.serialize()
#     }), 200
