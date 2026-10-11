"""The Daraja sandbox adapter uses a fake HTTP transport; no money is posted."""
from dataclasses import replace

import pytest
import requests

from modules.payment.daraja_status_sandbox import (
    SandboxStatusConfig, SandboxStatusError, request_status,
    OAUTH_URL, STATUS_URL,
)


class FakeResponse:
    def __init__(self, json_data, status_code=200):
        self._json_data = json_data
        self.status_code = status_code

    def json(self):
        if isinstance(self._json_data, Exception):
            raise self._json_data
        return self._json_data


class FakeTransport:
    def __init__(self, auth=None, status=None):
        self.auth_response = auth if auth is not None else FakeResponse({'access_token': 'sandbox-test-access-token-123456'})
        self.status_response = status if status is not None else FakeResponse({
            'ResponseCode': '0', 'OriginatorConversationID': 'stage5-query-ABC123',
            'ConversationID': 'stage5-conversation-002'})
        self.get_calls = []
        self.post_calls = []

    def get(self, url, **kwargs):
        self.get_calls.append((url, kwargs))
        return self.auth_response

    def post(self, url, **kwargs):
        self.post_calls.append((url, kwargs))
        return self.status_response


def config():
    return SandboxStatusConfig(
        consumer_key='sandbox-consumer-1234', consumer_secret='sandbox-secret-5678',
        initiator='testapiuser', encrypted_security_credential='Q' * 128,
        merchant_shortcode='600782',
        result_url='https://waterbill.owned-project.co.ke/daraja/result',
        timeout_url='https://waterbill.owned-project.co.ke/daraja/timeout')


def test_real_request_shapes_against_fake_sandbox_transport_without_posting():
    fake = FakeTransport()
    result = request_status(config(), receipt='NEF61H8J60', transport=fake)
    assert result.receipt == 'NEF61H8J60'
    assert result.shortcode == '600782'
    assert result.request_accepted is True
    assert result.payment_verified is False
    assert result.financial_posting_permitted is False
    assert len(fake.get_calls) == 1 and len(fake.post_calls) == 1
    oauth_url, oauth_args = fake.get_calls[0]
    assert oauth_url == OAUTH_URL
    assert oauth_args['allow_redirects'] is False
    assert oauth_args['timeout'] == (3.05, 8)
    assert oauth_args['auth'].username == config().consumer_key
    query_url, query_args = fake.post_calls[0]
    assert query_url == STATUS_URL
    assert query_args['headers']['Authorization'].startswith('Bearer ')
    assert query_args['allow_redirects'] is False
    body = query_args['json']
    assert body['TransactionID'] == 'NEF61H8J60'
    assert body['PartyA'] == '600782'
    assert body['IdentifierType'] == '4'
    assert body['CommandID'] == 'TransactionStatusQuery'
    assert body['ResultURL'].startswith('https://')
    assert body['SecurityCredential'] == config().encrypted_security_credential
    assert 'password' not in body and 'ConsumerSecret' not in body


@pytest.mark.parametrize('bad_url', [
    'http://real.example.com/daraja/status',
    'https://localhost/daraja/status',
    'https://localhost.local/daraja/status',
    'https://127.0.0.1/daraja/status',
    'https://10.0.0.1/daraja/status',
    'https://[::1]/daraja/status',
    'https://real.example.com:8080/daraja/status',
    'https://real.example.com/daraja/status?token=secret',
    'https://real.example.com/daraja/status#fragment',
    'https://user:pass@real.example.com/status',
    'https://real.example.com\\@evil.com/status',
    'https://fake.example/daraja/status',
    'https://private.internal/daraja/status',
    'https://real.example.com',
])
def test_invalid_provider_callback_destinations_are_rejected_before_oauth(bad_url):
    fake = FakeTransport()
    with pytest.raises(SandboxStatusError):
        request_status(replace(config(), result_url=bad_url),
                       receipt='NEF61H8J60', transport=fake)
    assert not fake.get_calls and not fake.post_calls


@pytest.mark.parametrize('fields', [
    {'merchant_shortcode': 'bad'},
    {'merchant_shortcode': '1234'},
    {'initiator': '<script>'},
    {'initiator': ''},
    {'consumer_key': ''},
    {'consumer_secret': 'short'},
    {'encrypted_security_credential': 'plaintext'},
    {'timeout_url': 'https://waterbill.owned-project.co.ke/daraja/result'},
])
def test_incomplete_sandbox_configuration_is_not_sent(fields):
    fake = FakeTransport()
    with pytest.raises(SandboxStatusError):
        request_status(replace(config(), **fields),
                       receipt='NEF61H8J60', transport=fake)
    assert not fake.get_calls


@pytest.mark.parametrize('receipt', [None, '', 'dangerous/query', '1234567', 'has spaces',
                                     'NEF61H8J60\n', 'A'*26])
def test_invalid_receipts_are_not_sent_to_provider(receipt):
    fake = FakeTransport()
    with pytest.raises(SandboxStatusError):
        request_status(config(), receipt=receipt, transport=fake)
    assert not fake.get_calls


@pytest.mark.parametrize('auth_response', [
    FakeResponse({'access_token': None}), FakeResponse({'token': 'abc'}),
    FakeResponse({'access_token': 'short'}), FakeResponse({'access_token': 'bad token'}),
    FakeResponse({}, 401), FakeResponse({}, 301), FakeResponse({}, 500),
    FakeResponse('not-a-dictionary'), FakeResponse(ValueError('raw sensitive response')),
])
def test_broken_oauth_or_redirect_does_not_issue_transaction_query(auth_response):
    fake = FakeTransport(auth=auth_response)
    with pytest.raises(SandboxStatusError) as error:
        request_status(config(), receipt='NEF61H8J60', transport=fake)
    assert not fake.post_calls
    assert 'raw sensitive response' not in str(error.value)


@pytest.mark.parametrize('status_response', [
    FakeResponse({'ResponseCode': '1'}),
    FakeResponse({'ResponseCode': 0, 'ConversationID': 'abcXYZ123',
                  'OriginatorConversationID': 'abcXYZ123'}),
    FakeResponse({'ResponseCode': '0', 'OriginatorConversationID': 'abcXYZ123'}),
    FakeResponse({'ResponseCode': '0', 'ConversationID': 'abcXYZ123'}),
    FakeResponse({'ResponseCode': '0', 'OriginatorConversationID': '!!!!',
                  'ConversationID': 'abcXYZ123'}),
    FakeResponse({}, 401), FakeResponse({}, 307), FakeResponse({}, 503),
    FakeResponse(ValueError('secret raw error')),
])
def test_query_failure_cannot_be_misread_as_success(status_response):
    fake = FakeTransport(status=status_response)
    with pytest.raises(SandboxStatusError) as error:
        request_status(config(), receipt='NEF61H8J60', transport=fake)
    assert len(fake.post_calls) == 1
    assert 'secret raw error' not in str(error.value)


def test_network_exceptions_are_sanitized_without_disclosing_access_token():
    class FailingTransport(FakeTransport):
        def post(self, *args, **kwargs):
            raise requests.ConnectionError('secret + bearer value leaked by upstream')
    with pytest.raises(SandboxStatusError) as error:
        request_status(config(), receipt='NEF61H8J60', transport=FailingTransport())
    assert 'secret' not in str(error.value)
    assert 'bearer' not in str(error.value)


def test_successful_query_acknowledgment_is_not_a_payment_status():
    result = request_status(config(), receipt='NEF61H8J60', transport=FakeTransport())
    assert not result.payment_verified
    assert not result.financial_posting_permitted
    assert not hasattr(result, 'amount')
    assert not hasattr(result, 'status')
