"""Sandbox-only Daraja Transaction Status query transport.

This is intentionally NOT a financial verification or posting service.
Safaricom acknowledges a status *request* asynchronously; the immediate
HTTP response is not payment settlement evidence. Do not promote the returned
reference to a verified receipt, modify Payment or create ledger entries.

Documentation: https://developer.safaricom.co.ke/apis/TransactionStatus
"""
from __future__ import annotations

from dataclasses import dataclass
import ipaddress
import re
from typing import Any
from urllib.parse import urlsplit

import requests
from requests.auth import HTTPBasicAuth

from modules.payment.provider_evidence import RECEIPT, SHORTCODE

OAUTH_URL = 'https://sandbox.safaricom.co.ke/oauth/v1/generate?grant_type=client_credentials'
STATUS_URL = 'https://sandbox.safaricom.co.ke/mpesa/transactionstatus/v1/query'
TOKEN = re.compile(r'[A-Za-z0-9._~+/=-]{16,1024}\Z', re.ASCII)
CONVERSATION = re.compile(r'[A-Za-z0-9_:\-]{6,160}\Z', re.ASCII)
INITIATOR = re.compile(r'[A-Za-z0-9_@.\-]{2,64}\Z', re.ASCII)


class SandboxStatusError(ValueError):
    """Safe-to-display category; never include credentials or raw responses."""


def _https_callback(url: str) -> bool:
    if not isinstance(url, str) or len(url) > 500 or len(url) < 15:
        return False
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        if (parsed.scheme != 'https' or not host or parsed.username is not None or
                parsed.password is not None or parsed.query or parsed.fragment or
                (parsed.port not in (None, 443)) or not parsed.path.startswith('/') or
                '\\' in url or any(char.isspace() for char in url) or
                host.endswith(('.local', '.internal', '.test', '.invalid', '.example')) or
                host in {'localhost'} or '.' not in host):
            return False
        # Reject literal IP callback destinations (including private IPs).
        # A domain can still resolve privately; DNS and provider reachability
        # must be verified separately during deployment review.
        try:
            ipaddress.ip_address(host)
            return False
        except ValueError:
            pass
        if host != host.encode('idna').decode('ascii'):
            return False
        return True
    except (ValueError, UnicodeError):
        return False


@dataclass(frozen=True)
class SandboxStatusConfig:
    consumer_key: str
    consumer_secret: str
    initiator: str
    encrypted_security_credential: str
    merchant_shortcode: str
    result_url: str
    timeout_url: str

    def validate(self) -> None:
        if (not isinstance(self.consumer_key, str) or len(self.consumer_key) < 8 or
                not isinstance(self.consumer_secret, str) or len(self.consumer_secret) < 8):
            raise SandboxStatusError('Sandbox OAuth credentials are not configured')
        if not isinstance(self.initiator, str) or not INITIATOR.fullmatch(self.initiator):
            raise SandboxStatusError('Invalid sandbox initiator')
        if (not isinstance(self.encrypted_security_credential, str) or
                len(self.encrypted_security_credential) < 64 or
                len(self.encrypted_security_credential) > 4096 or
                not re.fullmatch(r'[A-Za-z0-9+/]+={0,2}', self.encrypted_security_credential)):
            raise SandboxStatusError('Encrypted initiator credential is required')
        if (not isinstance(self.merchant_shortcode, str) or
                not SHORTCODE.fullmatch(self.merchant_shortcode)):
            raise SandboxStatusError('Invalid sandbox merchant shortcode')
        if not _https_callback(self.result_url) or not _https_callback(self.timeout_url):
            raise SandboxStatusError('Public HTTPS result and timeout URLs are required')
        if self.result_url == self.timeout_url:
            raise SandboxStatusError('Separate timeout and result endpoints are required')


@dataclass(frozen=True)
class SandboxStatusRequestPending:
    receipt: str
    shortcode: str
    originator_conversation_id: str
    conversation_id: str
    request_accepted: bool = True
    payment_verified: bool = False
    financial_posting_permitted: bool = False


def _json_response(response: Any) -> dict:
    # Redirects must be rejected: forwarding the Authorization header is unsafe.
    if not isinstance(getattr(response, 'status_code', None), int) or response.status_code != 200:
        raise SandboxStatusError('Sandbox provider request was not accepted')
    try:
        result = response.json()
    except (ValueError, TypeError):
        raise SandboxStatusError('Sandbox returned an invalid response') from None
    if not isinstance(result, dict):
        raise SandboxStatusError('Sandbox returned an invalid response')
    return result


def _call(method, *args, **kwargs):
    try:
        return _json_response(method(*args, **kwargs))
    except SandboxStatusError:
        raise
    except (requests.RequestException, OSError, ValueError, TypeError):
        # Never echo body, headers, URLs with credentials or upstream details.
        raise SandboxStatusError('Sandbox provider transport failed') from None


def request_status(config: SandboxStatusConfig, *, receipt: str,
                   transport=None) -> SandboxStatusRequestPending:
    """Make an authenticated sandbox status *QUERY*; never book money.

    `transport` may be an injected requests-like client for deterministic tests.
    This method does not store the asynchronous conversation or authenticate
    an eventual callback. The caller must implement durable request correlation
    and independently trusted settlement evidence before production use.
    """
    if not isinstance(config, SandboxStatusConfig):
        raise SandboxStatusError('Invalid sandbox configuration')
    config.validate()
    if not isinstance(receipt, str) or not RECEIPT.fullmatch(receipt):
        raise SandboxStatusError('Invalid M-Pesa receipt reference')
    client = transport if transport is not None else requests.Session()
    auth_result = _call(
        client.get, OAUTH_URL,
        auth=HTTPBasicAuth(config.consumer_key, config.consumer_secret),
        timeout=(3.05, 8), allow_redirects=False,
    )
    token = auth_result.get('access_token')
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        raise SandboxStatusError('Sandbox authorization failed')
    payload = {
        'Initiator': config.initiator,
        'SecurityCredential': config.encrypted_security_credential,
        'CommandID': 'TransactionStatusQuery',
        'TransactionID': receipt,
        'PartyA': config.merchant_shortcode,
        'IdentifierType': '4',
        'ResultURL': config.result_url,
        'QueueTimeOutURL': config.timeout_url,
        'Remarks': 'Merchant settlement reconciliation',
        'Occasion': 'WaterBill status inquiry',
    }
    response = _call(
        client.post, STATUS_URL, json=payload,
        headers={'Authorization': 'Bearer ' + token,
                 'Content-Type': 'application/json'},
        timeout=(3.05, 8), allow_redirects=False,
    )
    if response.get('ResponseCode') != '0':
        raise SandboxStatusError('Sandbox transaction status query was declined')
    originator = response.get('OriginatorConversationID')
    conversation = response.get('ConversationID')
    if (not isinstance(originator, str) or not CONVERSATION.fullmatch(originator) or
            not isinstance(conversation, str) or not CONVERSATION.fullmatch(conversation)):
        raise SandboxStatusError('Sandbox acknowledgment is missing correlation IDs')
    return SandboxStatusRequestPending(
        receipt=receipt, shortcode=config.merchant_shortcode,
        originator_conversation_id=originator, conversation_id=conversation,
    )
