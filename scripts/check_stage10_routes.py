#!/usr/bin/env python3
"""Static contract guard for Stage 10 Flask identity and mapping endpoints.

Not a security proof: complements runtime HTTP, DB and concurrency tests. CI
rejects accidental removal of login/CSRF/origin/scope restrictions or adding
an unreviewed internal HTTP operation.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APPROVED = {
    'read_grant': ("/read-grants", None),
    'propose': ("/branch-reviews", 'review_branch_scope'),
    'approve': ("/branch-reviews/<review_id>/approve", 'approve_branch_scope'),
    'reject': ("/branch-reviews/<review_id>/reject", 'approve_branch_scope'),
    'revoke': ("/branch-reviews/<review_id>/revoke", 'review_branch_scope'),
}


def inspect_stage10(source: str, app_source: str, login_source: str) -> list[str]:
    issues = []
    try:
        tree = ast.parse(source)
        app = ast.parse(app_source)
        login = ast.parse(login_source)
    except SyntaxError:
        return ['Stage 10 Flask wiring has invalid Python syntax']
    views = {}
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        path = None
        decorators = []
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                if (isinstance(dec.func.value, ast.Name) and
                        dec.func.value.id == 'stage10_bp' and dec.func.attr == 'post'):
                    path = dec.args[0].value if len(dec.args) == 1 and isinstance(dec.args[0], ast.Constant) else None
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Name) and dec.func.id == 'require_admin':
                decorators.append(('admin', dec.args[0].value if dec.args and isinstance(dec.args[0], ast.Constant) else None))
            if isinstance(dec, ast.Name) and dec.id == 'login_required':
                decorators.append(('login', None))
        if path is not None:
            views[node.name] = (path, decorators, node)
    if set(views) != set(APPROVED):
        issues.append('Internal staging route inventory changed without a reviewed audit')
    for name, (path, action) in APPROVED.items():
        if name not in views:
            continue
        actual_path, wrappers, function = views[name]
        if actual_path != path:
            issues.append(name + ': route changed')
        if ('login', None) not in wrappers:
            issues.append(name + ': Flask login guard missing')
        if (('admin', action) in wrappers) != (action is not None):
            issues.append(name + ': privilege guard missing or changed')
        invoked = {call.func.id for call in ast.walk(function) if isinstance(call, ast.Call)
                   and isinstance(call.func, ast.Name)}
        if name == 'read_grant' and '_precondition' not in invoked:
            issues.append('Read issuer bypasses staging/Origin/CSRF preconditions')
        if name != 'read_grant' and '_scope_action' not in invoked:
            issues.append(name + ': review bypasses audited workflow')
    bound = {call.func.id for call in ast.walk(tree) if isinstance(call, ast.Call)
             and isinstance(call.func, ast.Name)}
    if not {'validate_admin_csrf', 'trusted_staging_origin', 'issue_authenticated_read_grant',
            'propose_scope', 'decide_scope', 'revoke_scope'} <= bound:
        issues.append('Stage 10 issuer/reviewer security adapter or audit hook missing')
    if ('flask_app.register_blueprint(stage10_bp)' not in app_source or
            'from modules.auth.stage10_http import stage10_bp' not in app_source):
        issues.append('Stage 10 Flask blueprint not installed in factory')
    if ("session['operator_login_at'] = int(time.time())" not in login_source or
            'session.get(' in login_source and 'operator_login_id' not in login_source):
        issues.append('Fresh staff login marker is missing')
    return issues


def main() -> int:
    errors = inspect_stage10((ROOT/'modules/auth/stage10_http.py').read_text(),
                             (ROOT/'app.py').read_text(), (ROOT/'views/auth.py').read_text())
    for error in errors:
        print('Stage 10 route guard: ' + error)
    if errors:
        return 1
    print('Stage 10 route guard: authenticated, origin/CSRF-protected inventory verified')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
