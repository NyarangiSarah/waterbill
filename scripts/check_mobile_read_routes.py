#!/usr/bin/env python3
"""CI route-inventory gate: every legacy mobile GET must have reviewed flags.

Static review is defense in depth, not a substitute for testing the Flask
application's real endpoint registry or resource-level database authorization.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from modules.utils.mobile_read_policy import READ_ENDPOINT_FLAGS
MODULES = {
    'views/api2/customers.py': 'mobile_customer_bp',
    'views/api2/vending_point.py': 'mobile_vending_bp',
    'views/api2/meter_reading.py': 'mobile_meter_reading_bp',
    'views/api2/payment.py': 'mobile_payment_bp',
}
REQUIRED = ('accounts_module', 'all_branches_data', 'system_privileges')


def audit_mobile_read_routes(overrides: dict[str, str] | None = None) -> list[str]:
    errors: list[str] = []
    found: set[str] = set()
    for file, blueprint in MODULES.items():
        source = (overrides or {}).get(file)
        if source is None:
            source = (ROOT / file).read_text(encoding='utf-8')
        tree = ast.parse(source)
        # A dynamic add_url_rule can escape the reviewed decorator inventory.
        if any(isinstance(node, ast.Attribute) and node.attr == 'add_url_rule'
               for node in ast.walk(tree)):
            errors.append(f'{file}: dynamic route registration requires manual review')
        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                        and dec.func.attr == 'route'):
                    continue
                if not (isinstance(dec.func.value, ast.Name) and
                        dec.func.value.id == blueprint and dec.args and
                        isinstance(dec.args[0], ast.Constant) and
                        isinstance(dec.args[0].value, str)):
                    errors.append(f'{file}:{node.lineno}: unknown mobile route shape')
                    continue
                route = dec.args[0].value
                if not route.startswith('/api/mobile/'):
                    errors.append(f'{file}:{node.lineno}: unexpected mobile route path')
                    continue
                method_kw = next((kw.value for kw in dec.keywords
                                  if kw.arg == 'methods'), None)
                # Flask defaults to GET when methods is omitted.
                if method_kw is None:
                    methods = {'GET'}
                elif isinstance(method_kw, (ast.List, ast.Tuple)) and all(
                        isinstance(item, ast.Constant) and isinstance(item.value, str)
                        for item in method_kw.elts):
                    methods = {item.value.upper() for item in method_kw.elts}
                else:
                    errors.append(f'{file}:{node.lineno}: dynamic method declaration')
                    continue
                if 'GET' in methods:
                    endpoint = blueprint + '.' + node.name
                    if endpoint in found:
                        errors.append(f'{file}:{node.lineno}: duplicate endpoint')
                    found.add(endpoint)
                    if READ_ENDPOINT_FLAGS.get(endpoint) != REQUIRED:
                        errors.append(f'{file}:{node.lineno}: unreviewed mobile GET {endpoint}')
    for stale in sorted(set(READ_ENDPOINT_FLAGS) - found):
        errors.append(f'Missing or stale mobile route inventory: {stale}')
    return errors


def main() -> int:
    issues = audit_mobile_read_routes()
    if issues:
        print('Mobile read authorization inventory FAILED')
        for issue in issues:
            print('- ' + issue)
        return 1
    print(f'Mobile read inventory: {len(READ_ENDPOINT_FLAGS)} approved GET endpoints')
    return 0


if __name__ == '__main__':
    sys.exit(main())
