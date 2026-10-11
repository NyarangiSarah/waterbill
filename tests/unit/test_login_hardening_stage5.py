"""Tests for local redirects and source contracts pending live Flask HTTP tests."""
from pathlib import Path

import pytest

from modules.auth.redirect_policy import safe_login_next

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize('url', [
    '/', '/dashboard', '/dashboard?tab=balances', '/admin/users?next=done',
    '/members/final-report#section2', '/my_account',
])
def test_same_origin_absolute_paths_are_allowed(url):
    assert safe_login_next(url) == url


@pytest.mark.parametrize('url', [
    None, '', 'dashboard', 'https://other.example.com', 'http://localhost:5000',
    '//evil.example/path', '///evil.example/path', '/\\evil.example',
    '/%2f%2fhost/path', '/%5cevil', '/%0dLocation:evil', '/%00none',
    '/%252f%252fhidden', '/path\r\nLocation:https://evil',
    '/path\u007f', '/' + ('z' * 512),
])
def test_external_or_encoded_login_redirects_are_refused(url):
    assert safe_login_next(url) is None


def test_actual_login_handler_requires_password_before_reset_and_checks_next():
    source = (ROOT / 'views/auth.py').read_text(encoding='utf8')
    assert 'safe_login_next(request.args.get(' in source
    assert 'return redirect(next_link or url_for(' in source
    assert source.index('not check_password(password, user.password)') < source.index('if user.has_reset_password:')
    assert "['Invalid login credentials']" in source
    assert 'if next_link:' not in source


def test_cookie_hardening_enabled_for_production_session():
    src = (ROOT / 'config/config.py').read_text()
    for line in ("SESSION_COOKIE_HTTPONLY = True", "SESSION_COOKIE_SAMESITE = 'Lax'",
                 'SESSION_COOKIE_SECURE = True', 'REMEMBER_COOKIE_SECURE = True'):
        assert line in src
