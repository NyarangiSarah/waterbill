#!/usr/bin/env python3
"""Static regression gate for Stage 9 single-customer scoped authorization.

This is defense-in-depth; behavioral SQL/Flask tests also run in CI.
"""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]


def functions(path: str):
    tree = ast.parse((ROOT / path).read_text(encoding='utf-8'))
    return {fn.name: fn for fn in ast.walk(tree) if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))}


def calls(fn) -> set[str]:
    names = set()
    for node in ast.walk(fn):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name):
            names.add(node.func.id)
        elif isinstance(node.func, ast.Attribute):
            names.add(node.func.attr)
    return names


def run() -> list[str]:
    issues = []
    policy = (ROOT / 'modules/utils/mobile_read_policy.py').read_text()
    # AST rather than import: policy should not need Flask to audit its whitelist.
    tree = ast.parse(policy)
    whitelist = None
    for assignment in tree.body:
        if not isinstance(assignment, ast.Assign):
            continue
        if any(isinstance(t, ast.Name) and t.id == 'BRANCH_SCOPED_ENDPOINTS'
               for t in assignment.targets):
            if isinstance(assignment.value, ast.Call) and assignment.value.args:
                seq = assignment.value.args[0]
                if isinstance(seq, (ast.Set, ast.Tuple, ast.List)):
                    whitelist = {e.value for e in seq.elts if isinstance(e, ast.Constant)}
    if whitelist != {'mobile_customer_bp.get_customer'}:
        issues.append('Branch scopes must approve only the reviewed single-customer GET')
    http = functions('modules/utils/mobile_read_http.py').get('enforce_staging_read')
    if http is None or 'authorize_branch_customer_read' not in calls(http):
        issues.append('Flask read gate no longer checks branch operator permissions')
    routes = functions('views/api2/customers.py').get('get_customer')
    if routes is None or 'get_customer_by_number_scoped' not in calls(routes):
        issues.append('Single-customer route no longer calls scoped lookup')
    service = functions('modules/customer/customer.py').get('get_customer_by_number_scoped')
    if service is None or 'scoped_customer_ids' not in calls(service):
        issues.append('Scoped lookup no longer constrains customer SELECT')
    select_stmt = functions('modules/auth/branch_scope.py').get('scoped_customer_ids')
    if select_stmt is None or 'join' not in calls(select_stmt) or 'where' not in calls(select_stmt):
        issues.append('Customer scoped query must join to mapping inside SQL')
    return issues


if __name__ == '__main__':
    result = run()
    if result:
        for error in result:
            print('FAIL:', error)
        raise SystemExit(1)
    print('Stage 9 scoped customer route audit: only approved single GET')
