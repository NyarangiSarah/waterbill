from pathlib import Path

from scripts.check_admin_route_guards import audit_guarded_routes, ROOT


def test_original_stage6_admin_tree_enforces_guard_decorators():
    assert audit_guarded_routes() == []


def test_audit_rejects_accidental_privilege_check_removal():
    file = 'views/api/users.py'
    source = (ROOT / file).read_text(encoding='utf-8')
    insecure = source.replace('@require_admin("manage_privileges")', '', 1)
    assert any('lacks admin security gate' in s for s in
               audit_guarded_routes({file: insecure}))


def test_audit_rejects_new_unprotected_user_write_endpoint():
    file = 'views/users.py'
    source = (ROOT / file).read_text(encoding='utf-8')
    insecure = source + '''\n@app_views.route('/users/hidden/escalate', methods=['POST'])\ndef hidden_escalate():\n    return True\n'''
    assert any('/users/hidden/escalate' in s for s in
               audit_guarded_routes({file: insecure}))


def test_audit_allows_only_explicit_legacy_read_only_listings():
    file = 'views/api/branches.py'
    source = (ROOT / file).read_text(encoding='utf-8')
    assert audit_guarded_routes({file: source}) == []
    insecure = source.replace("methods=['GET'], strict_slashes=False", "methods=['POST'], strict_slashes=False", 1)
    assert any('/api/branches' in s for s in audit_guarded_routes({file: insecure}))
