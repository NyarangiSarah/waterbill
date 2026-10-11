#!/usr/bin/env python3
"""Static route-registration gate for WaterBill's high-risk admin endpoints.

This checks whether a new route in an administration namespace has BOTH
login_required and a reviewed database-backed require_admin decorator.
It is a defense-in-depth check, not a full Flask integration/security audit.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVILEGED_PREFIXES = (
    '/users', '/api/users/', '/api/branches', '/api/clusters', '/api/company',
    '/dashboard/admin', '/auth/register/user',
    '/auth/register/resend_verification_email', '/auth/reset_password',
    '/auth/activate_or_deactivate_user', '/auth/register/client',
)
FILES = (
    'views/users.py', 'views/auth.py', 'views/api/users.py',
    'views/api/branches.py', 'views/api/clusters.py', 'views/api/company.py',
    'views/admin.py', 'views/dashboard.py',
)
# Backend read-only listings for non-administrators are outside this stage.
# They must remain GET-only and require login; don't silently extend this list.
READ_ONLY_ALLOWED = frozenset({
    '/api/branches', '/api/clusters', '/api/clusters/<int:cluster_id>',
})


def _decorator_name(decorator) -> str | None:
    if isinstance(decorator, ast.Name):
        return decorator.id
    if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Name):
        return decorator.func.id
    return None


def audit_guarded_routes(source_overrides: dict[str, str] | None = None) -> list[str]:
    violations = []
    overrides = source_overrides or {}
    for file in FILES:
        src = overrides.get(file)
        if src is None:
            src = (ROOT / file).read_text(encoding='utf-8')
        for node in ast.parse(src).body:
            if not isinstance(node, ast.FunctionDef):
                continue
            for dec in node.decorator_list:
                if not (isinstance(dec, ast.Call) and
                        isinstance(dec.func, ast.Attribute) and
                        dec.func.attr == 'route' and dec.args and
                        isinstance(dec.args[0], ast.Constant) and
                        isinstance(dec.args[0].value, str)):
                    continue
                route = dec.args[0].value
                if not any(route.startswith(prefix) for prefix in PRIVILEGED_PREFIXES):
                    continue
                methods = {'GET'}
                for kw in dec.keywords:
                    if kw.arg == 'methods' and isinstance(kw.value, (ast.List, ast.Tuple)):
                        methods = {item.value for item in kw.value.elts
                                   if isinstance(item, ast.Constant)}
                if (route in READ_ONLY_ALLOWED and methods == {'GET'}):
                    if not any(_decorator_name(other) == 'login_required'
                               for other in node.decorator_list):
                        violations.append(f'{file}:{node.lineno}: {route} lacks login_required')
                    continue
                names = {_decorator_name(d) for d in node.decorator_list}
                if not {'require_admin', 'login_required'} <= names:
                    violations.append(f'{file}:{node.lineno}: {route} lacks admin security gate')
    return violations


def main() -> int:
    violations = audit_guarded_routes()
    if violations:
        print('Admin route guard audit FAILED')
        for issue in violations:
            print('- ' + issue)
        return 1
    print('Admin route guard audit: all tracked privileged routes guarded')
    return 0


if __name__ == '__main__':
    sys.exit(main())
