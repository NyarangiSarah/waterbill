"""Independent Stage 6 privilege/CSRF/field-policy regression tests.

No Flask app, secret, customer table or live financial database is imported.
"""
import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from modules.auth.admin_policy import (
    REQUIRED_ADMIN_FLAGS, AdminAccessDenied, authorize_admin_action,
    csrf_for_session, discard_admin_csrf, validate_admin_csrf,
    validate_profile_changes, validate_team_scope, compile_permission_update,
)

ROOT = Path(__file__).resolve().parents[2]


def actor(**overrides):
    props = {
        'id': 'operator-101', 'user_verified': True,
        'active_inactive_status': None, 'has_reset_password': False,
        'permissions': SimpleNamespace(**{
            flag: True for flags in REQUIRED_ADMIN_FLAGS.values() for flag in flags
        }),
    }
    props.update(overrides)
    return SimpleNamespace(**props)


@pytest.mark.parametrize('action', list(REQUIRED_ADMIN_FLAGS))
def test_allowed_admin_action(action):
    assert authorize_admin_action(actor(), action) == 'operator-101'


@pytest.mark.parametrize('action,flag', [
    (action, flag) for action, flags in REQUIRED_ADMIN_FLAGS.items() for flag in flags
])
def test_each_required_permission_must_be_exact_true(action, flag):
    for wrong in (False, None, 1, 'true'):
        who = actor()
        setattr(who.permissions, flag, wrong)
        with pytest.raises(AdminAccessDenied):
            authorize_admin_action(who, action)


@pytest.mark.parametrize('overrides', [
    {'id': None}, {'id': 1}, {'user_verified': False}, {'user_verified': 1},
    {'active_inactive_status': 'suspended'}, {'active_inactive_status': False},
    {'has_reset_password': True}, {'has_reset_password': None},
    {'permissions': None},
])
def test_disabled_user_is_never_admin(overrides):
    with pytest.raises(AdminAccessDenied):
        authorize_admin_action(actor(**overrides), 'manage_accounts')


def test_unknown_actions_deny_even_to_superadmin():
    for action in ('', 'admin', 'delete_db', 'manage_payments', None):
        with pytest.raises(AdminAccessDenied):
            authorize_admin_action(actor(), action)


def test_self_profile_only_read_exception():
    who = actor(permissions=None)
    assert authorize_admin_action(who, 'view_accounts', target_id=who.id,
                                  allow_self=True) == who.id
    for wrong_id, action, self_allowed in (
        ('operator-102', 'view_accounts', True),
        ('operator-101', 'manage_accounts', True),
        ('operator-101', 'view_accounts', False),
    ):
        with pytest.raises(AdminAccessDenied):
            authorize_admin_action(who, action, target_id=wrong_id,
                                   allow_self=self_allowed)
    with pytest.raises(AdminAccessDenied):
        authorize_admin_action(actor(permissions=None, user_verified=False),
                               'view_accounts', target_id='operator-101', allow_self=True)


def test_nonce_is_per_session_and_rotatable():
    a, b = {}, {}
    token = csrf_for_session(a)
    assert csrf_for_session(a) == token
    assert csrf_for_session(b) != token
    assert validate_admin_csrf(a, token, method='POST')
    assert validate_admin_csrf(a, token, method='PUT')
    discard_admin_csrf(a)
    assert not validate_admin_csrf(a, token, method='POST')
    assert csrf_for_session(a) != token


@pytest.mark.parametrize('bad_token', [None, '', 12, 'a', 'a'*500, 'a'*31,
                                        'a'*129, ' a'*30, '<script>', 'x'*43])
def test_csrf_missing_or_bad_rejected(bad_token):
    state = {}
    csrf_for_session(state)
    for method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        assert not validate_admin_csrf(state, bad_token, method=method)


@pytest.mark.parametrize('method', ['GET', 'HEAD', 'OPTIONS', 'put', '', None])
def test_csrf_rejects_unexpected_method(method):
    state = {}
    token = csrf_for_session(state)
    assert not validate_admin_csrf(state, token, method=method)


def test_csrf_noncanonical_stored_session_value_replaced():
    state = {'admin_csrf_v1': 'a' * 5}
    assert len(csrf_for_session(state)) >= 32
    assert not validate_admin_csrf({}, csrf_for_session(state), method='POST')


def test_safe_profile_updates():
    assert validate_profile_changes({
        'name': 'Ada Martin', 'phone': '+254712345678', 'id_no': '12345678',
        'nssf_no': '', 'nhif_no': 'AB-123', 'team_id': '17',
    }) == {
        'name': 'Ada Martin', 'phone': '+254712345678', 'id_no': 12345678,
        'nssf_no': None, 'nhif_no': 'AB-123', 'team_id': 17,
    }
    assert validate_profile_changes({'team_id': ''}) == {'team_id': None}


@pytest.mark.parametrize('attack', [
    'email', 'password', 'user_verified', 'has_reset_password',
    'active_inactive_status', 'user_group', 'user_group_id', 'permissions',
    '__class__', 'id', 'branch_id', 'is_admin', 'schema', 'created_at',
])
def test_mass_assignment_rejected(attack):
    with pytest.raises(ValueError):
        validate_profile_changes({'name': 'Ada', attack: '1'})


@pytest.mark.parametrize('field,value', [
    ('name', ''), ('name', 'A'), ('name', 'x'*129),
    ('phone', '1'), ('phone', '+254 712 345'),
    ('id_no', '2.3'), ('id_no', str(2**35)),
    ('nhif_no', '<script>alert(1)</script>'),
    ('team_id', '0'), ('team_id', '3e3'),
    ('team_id', '-1'), ('team_id', '999999999999999999'),
])
def test_invalid_profile_values_rejected(field, value):
    with pytest.raises(ValueError):
        validate_profile_changes({field: value})


def test_unknown_and_empty_profile_update_rejected():
    for bad in ({}, {'email': 'somebody@example.com'}, {'name': None}):
        with pytest.raises(ValueError):
            validate_profile_changes(bad)


def test_cross_branch_team_assignment_rejected():
    validate_team_scope(user_branch_id=3, team_branch_id=3)
    for branch, team in ((3,4), (None,3), (3,None), (None,None)):
        with pytest.raises(AdminAccessDenied):
            validate_team_scope(user_branch_id=branch, team_branch_id=team)


def test_permission_update_revoke_all_and_reject_unknown():
    allowed = {'create_users': False, 'update_permissions': False, 'all_branches_data': False}
    assert compile_permission_update(allowed, []) == dict.fromkeys(allowed, False)
    assert compile_permission_update(allowed, ['create_users']) == {
        'create_users': True, 'update_permissions': False, 'all_branches_data': False,
    }
    for bad in (['password'], ['create_users', 'is_superuser'], ['__class__'],
                None, {'create_users': True}, ['create_users', 5], 'create_users'):
        with pytest.raises(ValueError):
            compile_permission_update(allowed, bad)


GUARDED = {
    'views/auth.py': {
        'register_user_post': 'manage_privileges',
        'resend_verification_email': 'manage_accounts',
        'reset_password': 'manage_accounts',
        'activate_or_deactivate_user': 'manage_accounts',
    },
    'views/users.py': {
        'dashboard_user': 'view_accounts', 'edit_user': 'manage_accounts',
        'add_user_group': 'manage_groups', 'add_new_team': 'manage_groups',
        'delete_user_group': 'manage_groups', 'delete_user_team': 'manage_groups',
        'edit_user_group': 'manage_groups', 'edit_team': 'manage_groups',
        'decline_user_registration': 'manage_accounts',
        'approve_user_registration': 'manage_accounts',
        'dashboard_admin_user': 'manage_privileges',
    },
    'views/api/users.py': {'update_user_privileges': 'manage_privileges'},
    'views/dashboard.py': {'dashboard_admin': 'view_accounts'},
    'views/admin.py': {'dashboard_branches': 'manage_branch',
                       'dashboard_company': 'manage_company'},
    'views/api/branches.py': {key:'manage_branch' for key in (
        'add_branch', 'delete_branch', 'edit_branch', 'update_branch_capping',
        'delete_branch_capping',
    )},
    'views/api/clusters.py': {key:'manage_branch' for key in (
        'new_cluster', 'delete_cluster', 'edit_cluster',
    )},
    'views/api/company.py': {key:'manage_company' for key in (
        'update_company_details', 'update_company_profile', 'update_company_favicon',
    )},
}


@pytest.mark.parametrize('file', list(GUARDED))
def test_all_sensitive_routes_have_live_privilege_gate(file):
    source = (ROOT / file).read_text(encoding='utf8')
    tree = ast.parse(source)
    found = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    for name, action in GUARDED[file].items():
        assert name in found
        decorators = found[name].decorator_list
        assert any(isinstance(dec, ast.Name) and dec.id == 'login_required'
                   for dec in decorators), name
        assert any(isinstance(dec, ast.Call) and
                   isinstance(dec.func, ast.Name) and dec.func.id == 'require_admin' and
                   dec.args and isinstance(dec.args[0], ast.Constant) and
                   dec.args[0].value == action for dec in decorators), name


def test_credentials_and_csrf_never_overridable_by_profile_form():
    source = (ROOT / 'views/users.py').read_text(encoding='utf8')
    assert 'validate_profile_changes(request.form)' in source
    assert 'user.update_mult_cols(**data)' in source
    assert 'validate_team_scope(user_branch_id=user.branch_id' in source
    assert 'user.update_mult_cols(**request.form)' not in source


def test_admin_ajax_sends_csrf_only_to_same_origin_sensitive_urls():
    html = (ROOT / 'templates/dashboard/base_template.html').read_text(encoding='utf8')
    javascript = (ROOT / 'static/js/admin/csrf.js').read_text(encoding='utf8')
    assert 'waterbill-admin-csrf' in html
    assert 'js/admin/csrf.js' in html
    assert 'url.origin === window.location.origin' in javascript
    assert "xhr.setRequestHeader('X-CSRF-Token', token)" in javascript


def test_no_unprotected_public_reset_to_temp_password():
    source = (ROOT / 'views/auth.py').read_text(encoding='utf8')
    tree = ast.parse(source)
    handler = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                   and node.name == 'forgot_password')
    assert not any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                   and node.func.attr == 'reset_password' for node in ast.walk(handler))
    assert '503' in ast.get_source_segment(source, handler)


def test_registration_override_fields_are_ignored_or_refused():
    source = (ROOT / 'modules/admin/users.py').read_text(encoding='utf8')
    assert "if set(data) - allowed - {'cluster'}" in source
    assert "mutable_dict['user_verified'] = False" in source
    assert "mutable_dict['has_reset_password'] = True" in source
