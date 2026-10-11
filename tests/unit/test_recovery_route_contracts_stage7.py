"""Static fail-closed checks for recovery endpoints; HTTP execution is CI-only."""
from pathlib import Path
import ast
import re

ROOT = Path(__file__).resolve().parents[2]


def test_public_recovery_never_accepts_password_or_raw_temp_credentials():
    text = (ROOT / 'views/auth.py').read_text()
    assert 'request_staff_recovery' in text
    assert 'consume_account_link' in text
    assert 'session[\'auth_epoch\'] = user.auth_epoch' in text
    assert 'session[\'user\'] = user.serialize()' not in text
    assert 'make_response' in text and "'Cache-Control'" in text
    assert "'Referrer-Policy'" in text and 'no-referrer' in text
    assert "'Content-Security-Policy'" in text
    assert 'window.location' not in text  # browser fragment handling belongs only in JS


def test_login_loader_rechecks_status_and_db_session_revocation_epoch():
    src = (ROOT / 'app.py').read_text()
    assert "session.get('auth_epoch') != user.auth_epoch" in src
    assert 'user.user_verified is not True' in src
    assert 'user.has_reset_password is not False' in src


def test_invite_and_reset_methods_send_links_not_passwords():
    for file in ('modules/admin/users.py', 'modules/admin/clients.py'):
        src = (ROOT / file).read_text()
        assert "issue_account_link(user, purpose='reset'" in src or "issue_account_link(client, purpose='reset'" in src
        assert "issue_account_link(user, purpose='invite'" in src or "issue_account_link(client, purpose='invite'" in src
        assert "serialized_user['password']" not in src
        assert "serialized_client['password']" not in src
        assert "self.unique_id()" not in src
    mailer = (ROOT / 'modules/utils/mailer.py').read_text()
    assert 'print(' not in mailer and "kwargs.get('password')" not in mailer
    template = (ROOT / 'templates/auth/user_reg_email_template.html').read_text()
    assert '{{password}}' not in template.replace(' ', '')


def test_client_self_registration_requires_administrator_gate():
    src = (ROOT / 'views/auth.py').read_text()
    marker = src.index('def register_client_post')
    decorators = src[marker - 185:marker]
    assert '@login_required' in decorators
    assert '@require_admin("manage_accounts")' in decorators


def test_recovery_page_never_embeds_token_in_get_request():
    js = (ROOT / 'templates/auth/recover_link.html').read_text()
    assert 'window.location.hash' in js and 'window.history.replaceState' in js
    assert 'token' in js and 'name="token"' in js
    assert "nonce=\"{{ script_nonce }}\"" in js
    core = (ROOT / 'modules/auth/recovery_core.py').read_text()
    assert "'/auth/recover#'" in core
    assert not re.search(r"/auth/recover\?token", core)


def test_account_serializers_never_include_password_hash_fields():
    for file in ('db/models/admin/user.py', 'db/models/admin/client.py'):
        src = (ROOT / file).read_text()
        tree = ast.parse(src)
        metas = [klass for node in tree.body if isinstance(node, ast.ClassDef)
                 for klass in node.body if isinstance(klass, ast.ClassDef)
                 and klass.name == 'Meta']
        assert any(any(isinstance(stmt, ast.Assign) and
                       any(isinstance(target, ast.Name) and target.id == 'exclude'
                           for target in stmt.targets) and
                       isinstance(stmt.value, ast.Tuple) and
                       any(isinstance(elt, ast.Constant) and elt.value == 'password'
                           for elt in stmt.value.elts)
                       for stmt in meta.body) for meta in metas)
