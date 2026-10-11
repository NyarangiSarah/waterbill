"""Stage 5 operation-binding checks using actual HMACs (no web/database mocks)."""
import base64
import hashlib
import hmac
import json

import pytest

from modules.utils.action_proof import (
    PROOF_PREFIX, _proof_key, issue_action_proof, verify_action_proof,
)
from modules.utils.operator_policy import (
    OperatorAuthError, issue_staging_token, verify_staging_token,
)

KEY = 'K7tZc-Stage5-unique-internal-signing-key-0vQ8mN5!'
NOW = 1800000000
PAYMENT = 'payment-stage5_1234'
URL_ALLOCATE = f'/api/mobile/payments/{PAYMENT}/allocate'
URL_SETTLE = f'/api/mobile/payments/{PAYMENT}/settlements'
ALLOCATE = 'mobile_payment_bp.allocate_payment'
SETTLE = 'mobile_payment_bp.apply_bill_settlement'
KEY_A = 'idempotent-operation-abc123'
BODY_A = b'{"customer_id":"customer-A","meter_account_id":"meter-X"}'
BODY_B = b'{"bill_id":"bill-B","amount":"30.01"}'


def token():
    return issue_staging_token('operator-123', KEY, now=NOW)


def proof(identity, endpoint=ALLOCATE, path=URL_ALLOCATE, body=BODY_A,
          operation_key=None, ttl=50):
    return issue_action_proof(identity, KEY, endpoint=endpoint, method='POST',
                              path=path, body=body, operation_key=operation_key,
                              now=NOW, ttl=ttl)


def check(authorization, signature, endpoint=ALLOCATE, path=URL_ALLOCATE,
          body=BODY_A, operation_key=None, now=NOW):
    return verify_action_proof(signature, authorization, KEY, endpoint=endpoint,
                               method='POST', path=path, body=body,
                               operation_key=operation_key, now=now)


def re_sign(claims):
    payload = base64.urlsafe_b64encode(json.dumps(claims, separators=(',', ':')).encode()).decode().rstrip('=')
    prefix = PROOF_PREFIX + '.' + payload
    mac = hmac.new(_proof_key(KEY), prefix.encode(), hashlib.sha256).digest()
    return prefix + '.' + base64.urlsafe_b64encode(mac).decode().rstrip('=')


def read_claims(signature):
    _, raw, _ = signature.split('.')
    return json.loads(base64.urlsafe_b64decode(raw + '=' * (-len(raw) % 4)))


@pytest.mark.parametrize('endpoint,path,body,key,action', [
    (ALLOCATE, URL_ALLOCATE, BODY_A, None, 'allocate_payment'),
    (ALLOCATE, URL_ALLOCATE, BODY_A, KEY_A, 'allocate_payment'),
    (SETTLE, URL_SETTLE, BODY_B, KEY_A, 'apply_settlement'),
])
def test_full_identity_and_exact_http_request_required(endpoint, path, body, key, action):
    identity = token()
    signature = proof(identity, endpoint, path, body, key)
    verified = check(identity, signature, endpoint, path, body, key)
    assert verified.action == action
    assert len(verified.fingerprint) == 64
    assert verified.expires_at == NOW + 50
    assert verified.fingerprint == hashlib.sha256(signature.encode()).hexdigest()
    assert 'customer-A' not in signature and 'bill-B' not in signature
    assert verify_staging_token(identity, KEY, now=NOW) == 'operator-123'


@pytest.mark.parametrize('tamper', [
    {'path': URL_ALLOCATE.replace(PAYMENT, 'payment-someone-else')},
    {'body': BODY_A.replace(b'customer-A', b'customer-B')},
    {'body': BODY_A + b' '},
    {'endpoint': SETTLE},
    {'operation_key': KEY_A},
    {'path': URL_ALLOCATE + '/extra'},
    {'path': URL_ALLOCATE + '?admin=true'},
    {'body': b''},
    {'body': b'Z' * 65537},
    {'method': 'PATCH'},
])
def test_attacker_cannot_retarget_an_issued_proof(tamper):
    identity = token()
    signature = proof(identity)
    arguments = dict(endpoint=ALLOCATE, method='POST', path=URL_ALLOCATE,
                     body=BODY_A, operation_key=None, now=NOW)
    arguments.update(tamper)
    with pytest.raises(OperatorAuthError):
        verify_action_proof(signature, identity, KEY, **arguments)


def test_different_valid_operator_identity_cannot_borrow_another_proof():
    a = token()
    b = issue_staging_token('operator-else', KEY, now=NOW)
    with pytest.raises(OperatorAuthError):
        check(b, proof(a))


def test_proof_is_not_a_legacy_identity_token_and_legacy_cannot_act_as_proof():
    identity = token()
    signature = proof(identity)
    with pytest.raises(OperatorAuthError):
        verify_staging_token(signature, KEY, now=NOW)
    with pytest.raises(OperatorAuthError):
        check(identity, identity)


def test_no_staging_proof_can_outlive_its_individual_identity():
    identity = issue_staging_token('operator-123', KEY, now=NOW, ttl=20)
    signature = proof(identity)
    with pytest.raises(OperatorAuthError):
        check(identity, signature, now=NOW + 21)


@pytest.mark.parametrize('ttl', [0, -1, 91, True, 1.5])
def test_proof_ttl_is_short_and_an_integer(ttl):
    with pytest.raises(ValueError):
        proof(token(), ttl=ttl)


@pytest.mark.parametrize('field,replacement', [
    ('aud', 'someone-else'), ('iss', 'other-service'),
    ('auth', '0' * 64), ('auth', True),
    ('nonce', ''), ('iat', True), ('exp', False),
    ('iat', NOW + 100), ('iat', NOW - 1000),
    ('exp', NOW), ('exp', NOW + 1000),
    ('end', 'mobile_payment_bp.reverse_recorded_payment'),
    ('m', 'DELETE'), ('path', URL_ALLOCATE.replace('allocate', 'reverse')),
    ('body', 'a' * 64), ('ik', KEY_A),
])
def test_even_validly_signed_false_claims_are_rejected(field, replacement):
    identity = token()
    claims = read_claims(proof(identity))
    claims[field] = replacement
    with pytest.raises(OperatorAuthError):
        check(identity, re_sign(claims))


@pytest.mark.parametrize('bad', [None, '', 'wbpr1.a.b', 'wbpr1.a', 'bad.a.b',
                               'wbpr1.a.b.c', 'wbpr1.!none.!!', 'x' * 5000])
def test_bad_action_proof_envelopes_never_authorize(bad):
    with pytest.raises(OperatorAuthError):
        check(token(), bad)


def test_valid_signature_without_all_required_fields_fails():
    identity = token()
    claims = read_claims(proof(identity))
    del claims['body']
    with pytest.raises(OperatorAuthError):
        check(identity, re_sign(claims))
    claims['admin'] = True
    with pytest.raises(OperatorAuthError):
        check(identity, re_sign(claims))


def test_duplicate_claim_keys_are_not_accepted_even_if_signed():
    identity = token()
    claims = read_claims(proof(identity))
    raw = json.dumps(claims).encode()[:-1] + b',"aud":"' + claims['aud'].encode() + b'"}'
    body = base64.urlsafe_b64encode(raw).decode().rstrip('=')
    prefix = PROOF_PREFIX + '.' + body
    signature = base64.urlsafe_b64encode(hmac.new(_proof_key(KEY), prefix.encode(),
                                              hashlib.sha256).digest()).decode().rstrip('=')
    with pytest.raises(OperatorAuthError):
        check(identity, prefix + '.' + signature)


def test_signature_tampering_and_secret_mismatch_rejected():
    identity = token()
    signature = proof(identity)
    changed = signature[:-1] + ('0' if signature[-1] != '0' else '1')
    with pytest.raises(OperatorAuthError):
        check(identity, changed)
    with pytest.raises(OperatorAuthError):
        verify_action_proof(signature, identity, KEY + 'other', endpoint=ALLOCATE,
                            method='POST', path=URL_ALLOCATE, body=BODY_A, now=NOW)


def test_settlement_proof_requires_idempotency_key_and_resource_path():
    with pytest.raises(OperatorAuthError):
        proof(token(), SETTLE, URL_SETTLE, BODY_B, None)
    with pytest.raises(OperatorAuthError):
        proof(token(), SETTLE, URL_ALLOCATE, BODY_B, KEY_A)


def test_payload_limits_reject_zero_bodies_and_oversized_or_invalid_endpoints():
    for data in (b'', b'Z' * 65537, 'not-bytes'):
        with pytest.raises(OperatorAuthError):
            proof(token(), body=data)
    with pytest.raises(OperatorAuthError):
        proof(token(), endpoint='mobile_customer_bp.create_customer')


def test_two_authorizations_of_same_bytes_have_distinct_nonce_and_fingerprint():
    identity = token()
    assert proof(identity) != proof(identity)
