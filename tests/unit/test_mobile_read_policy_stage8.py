"""Stage 8 adversarial tests for staging-only mobile data read authorization."""
import ast
import base64
import hashlib
import hmac
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from modules.utils.mobile_read_policy import (
    MobileReadDenied, READ_ENDPOINT_FLAGS, issue_read_token, verify_read_token,
    authorize_read_user,
)
from modules.utils.operator_policy import issue_staging_token

SECRET = 'read-permission-secret-unique-!!-_Aa0Zz12xy9*%-D42nVq'
WRITE_SECRET = 'write-secret-Zz0a1Bb2Cc3Dd4Ee5Ff6Gg7Hh8Ii9JjKL'
SUBJECT = 'operator-101'
ENDPOINT = 'mobile_payment_bp.get_payment'
PATH = '/api/mobile/payments/pmt-777'
ROOT = Path(__file__).resolve().parents[2]


def mint(**kwargs):
    args = {'subject': SUBJECT, 'secret': SECRET, 'endpoint': ENDPOINT,
            'path': PATH, 'query': b'', 'now': 1730000000, 'ttl': 90}
    args.update(kwargs)
    return issue_read_token(**args)


def verify(token, **kwargs):
    args = {'secret': SECRET, 'endpoint': ENDPOINT,
            'path': PATH, 'query': b'', 'now': 1730000020}
    args.update(kwargs)
    return verify_read_token(token, **args)


def user(**overrides):
    data = {
        'id': SUBJECT, 'user_verified': True,
        'has_reset_password': False, 'active_inactive_status': None,
        'permissions': SimpleNamespace(accounts_module=True, all_branches_data=True,
                                       system_privileges=True),
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_approved_narrow_read_token_and_current_user():
    assert verify(mint()) == SUBJECT
    assert authorize_read_user(user(), SUBJECT, ENDPOINT) == SUBJECT


@pytest.mark.parametrize('wrong', [
    {'endpoint': 'mobile_payment_bp.get_payments'},
    {'path': '/api/mobile/payments/pmt-778'},
    {'query': b'filter=paid'},
    {'secret': WRITE_SECRET},
    {'now': 1730000090},
    {'now': 1730000000-13},
])
def test_token_cannot_be_reused_for_other_endpoint_path_query_key_or_outside_lifetime(wrong):
    with pytest.raises(MobileReadDenied):
        verify(mint(), **wrong)


@pytest.mark.parametrize('bad', [
    None, '', 'Bearer ' + 'x'*50, 'a.b.c', 'wbr1.bad.sig', 'wbr1..',
    'wbr1.' + 'x'*3500 + '.sig', 99,
])
def test_missing_or_malformed_proof_is_rejected(bad):
    with pytest.raises(MobileReadDenied):
        verify(bad)


@pytest.mark.parametrize('bad_key', [None, '', 'short', 'a'*60,
                                    'REPLACE_WITH_A_LONG_RANDOM_KEY_PROD_PLACEHOLDER'])
def test_read_key_must_be_strong_and_not_example(bad_key):
    with pytest.raises(MobileReadDenied):
        verify_read_token(mint(), bad_key, endpoint=ENDPOINT, path=PATH,
                          query=b'', now=1730000020)


@pytest.mark.parametrize('bad', [
    {'id': 'other-operator'}, {'user_verified': False},
    {'user_verified': 1}, {'has_reset_password': True},
    {'has_reset_password': None}, {'active_inactive_status': 'suspended'},
    {'active_inactive_status': False}, {'permissions': None},
])
def test_invalid_or_inactive_database_user_denied(bad):
    with pytest.raises(MobileReadDenied):
        authorize_read_user(user(**bad), SUBJECT, ENDPOINT)


@pytest.mark.parametrize('flag', ['accounts_module', 'all_branches_data', 'system_privileges'])
@pytest.mark.parametrize('wrong', [None, False, 1, 'yes'])
def test_each_read_permission_must_be_explicit_true_and_global(flag, wrong):
    operator = user()
    setattr(operator.permissions, flag, wrong)
    with pytest.raises(MobileReadDenied):
        authorize_read_user(operator, SUBJECT, ENDPOINT)


def test_unknown_read_endpoints_and_missing_operator_denied():
    for ep in ('', 'mobile_payment_bp.create_payment', 'mobile_customer_bp.hidden', None):
        with pytest.raises(MobileReadDenied):
            authorize_read_user(user(), SUBJECT, ep)
    with pytest.raises(MobileReadDenied):
        authorize_read_user(None, SUBJECT, ENDPOINT)
    with pytest.raises(MobileReadDenied):
        issue_read_token(SUBJECT, SECRET, endpoint='mobile_payment_bp.create_payment',
                         path=PATH, now=1730000000)


def test_write_operator_token_is_not_a_read_grant():
    other = issue_staging_token(SUBJECT, WRITE_SECRET, now=1730000000)
    with pytest.raises(MobileReadDenied):
        verify(other)


@pytest.mark.parametrize('endpoint,path,query', [
    (ENDPOINT, '/admin/data', b''),
    (ENDPOINT, '/api/mobile/payments/abc?bad=true', b''),
    (ENDPOINT, '/api/mobile/payments/abc#fragment', b''),
    (ENDPOINT, '/api/mobile/payments/☃', b''),
    (ENDPOINT, '/api/mobile/payments/abc', b'x'*2049),
    ('not-allowed.route', PATH, b''),
])
def test_noncanonical_or_unapproved_read_target_denied(endpoint, path, query):
    with pytest.raises(MobileReadDenied):
        issue_read_token(SUBJECT, SECRET, endpoint=endpoint,
                         path=path, query=query, now=1730000000)


def test_valid_signature_for_a_different_operator_cannot_grant_our_users_rights():
    foreign = _forge(lambda p: p.update(sub='other'))
    assert verify(foreign) == 'other'
    with pytest.raises(MobileReadDenied):
        authorize_read_user(user(), 'other', ENDPOINT)


def test_query_bytes_and_order_bound_exactly():
    ep = 'mobile_payment_bp.payments_report'
    path = '/api/mobile/payments/report'
    query = b'start_date=2026-10-01&end_date=2026-10-31'
    token = mint(endpoint=ep, path=path, query=query)
    assert verify(token, endpoint=ep, path=path, query=query) == SUBJECT
    for q in (b'', b'end_date=2026-10-31&start_date=2026-10-01',
              query + b'&admin=true'):
        with pytest.raises(MobileReadDenied):
            verify(token, endpoint=ep, path=path, query=q)


def test_timing_and_type_bounds():
    with pytest.raises(ValueError):
        mint(ttl=121)
    with pytest.raises(ValueError):
        mint(ttl=True)
    with pytest.raises(ValueError):
        mint(subject='attacker@domain.test')
    with pytest.raises(ValueError):
        verify(mint(), now=True)


def _forge(claim_modifier):
    token = mint()
    parts = token.split('.')
    payload = json.loads(base64.urlsafe_b64decode(parts[1]+'='*(-len(parts[1])%4)))
    claim_modifier(payload)
    new_payload = base64.urlsafe_b64encode(json.dumps(payload, separators=(',', ':')).encode()).decode().rstrip('=')
    signature = base64.urlsafe_b64encode(hmac.new(
        SECRET.encode(), f'wbr1.{new_payload}'.encode(), hashlib.sha256).digest()).decode().rstrip('=')
    return f'wbr1.{new_payload}.{signature}'


@pytest.mark.parametrize('modifier', [
    lambda p: p.update(aud='wrong-audience'),
    lambda p: p.update(iss='untrusted-issuer'),
    lambda p: p.update(exp=p['iat']+121),
    lambda p: p.update(iat=True),
    lambda p: p.update(nonce='too-short'),
    lambda p: p.update(req='0'*64),
    lambda p: p.update(super_admin=True),
])
def test_valid_signature_does_not_override_claim_checks(modifier):
    with pytest.raises(MobileReadDenied):
        verify(_forge(modifier))


def test_inventory_contains_every_actual_mobile_get_route_exactly():
    files = ('customers', 'meter_reading', 'payment', 'vending_point')
    discovered = set()
    for module in files:
        tree = ast.parse((ROOT / f'views/api2/{module}.py').read_text())
        for fn in tree.body:
            if not isinstance(fn, ast.FunctionDef):
                continue
            for dec in fn.decorator_list:
                if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                        and dec.func.attr == 'route' and dec.args):
                    methods = next((kw.value for kw in dec.keywords if kw.arg == 'methods'), None)
                    values = {elt.value for elt in methods.elts} if isinstance(methods, (ast.List, ast.Tuple)) else set()
                    if 'GET' in values:
                        assert isinstance(dec.func.value, ast.Name)
                        discovered.add(f'{dec.func.value.id}.{fn.name}')
    assert discovered == set(READ_ENDPOINT_FLAGS)


def test_app_factory_checks_read_proof_then_current_database_actor_before_view():
    tree = ast.parse((ROOT / 'app.py').read_text())
    app = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'create_app')
    guard = next(n for n in ast.walk(app) if isinstance(n, ast.FunctionDef)
                 and n.name == 'protect_mobile_api')
    calls = {n.func.id for n in ast.walk(guard)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert {'valid_service_bearer', 'enforce_staging_read'} <= calls
    http = (ROOT / 'modules/utils/mobile_read_http.py').read_text()
    assert 'verify_read_token' in http
    assert 'authorize_read_user' in http
    assert 'Legacy mobile data reads unavailable' in http
    assert 'PROJECT_ENV' in http
