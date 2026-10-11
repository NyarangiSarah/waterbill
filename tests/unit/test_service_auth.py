"""Ensure legacy billing APIs cannot be opened by an absent/weak token."""
import pytest

from modules.utils.service_auth import valid_service_bearer

TOKEN = "replace-with-a-strong-64-character-example-token-do-not-use-in-prod"


def test_correct_bearer_token_accepted():
    assert valid_service_bearer("Bearer " + TOKEN, TOKEN)
    assert valid_service_bearer("bearer " + TOKEN, TOKEN)


@pytest.mark.parametrize("header", [
    None, "", TOKEN, "Basic " + TOKEN, "Bearer ",
    "Bearer wrong", "Bearer " + TOKEN[:-1], "Bearer " + TOKEN + " ",
    "Bearer " + TOKEN + "\n", "Bearer " + TOKEN + " other",
])
def test_malformed_bearer_rejected(header):
    assert valid_service_bearer(header, TOKEN) is False


@pytest.mark.parametrize("configured", [None, "", "not-long-enough", "X" * 31])
def test_unconfigured_or_weak_token_fails_closed(configured):
    assert not valid_service_bearer("Bearer " + str(configured), configured)


def test_token_not_accepted_as_substring_or_with_invisible_chars():
    assert not valid_service_bearer("Bearer prefix" + TOKEN, TOKEN)
    assert not valid_service_bearer("Bearer " + TOKEN + "\t", TOKEN)


def test_example_placeholder_tokens_fail_closed():
    configured = "REPLACE_WITH_LONG_RANDOM_SERVER_ONLY_TOKEN"
    assert not valid_service_bearer("Bearer " + configured, configured)
