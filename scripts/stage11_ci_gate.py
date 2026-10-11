"""Fail CI if PostgreSQL/Flask integration tests were silently skipped.

A zero pytest exit code is NOT evidence that an integration actually ran:
pytest.importorskip and @skipif can produce exit 0 without executing any
service-dependent check. This gate requires a complete JUnit ledger, a
minimum test count, all required suites represented and zero skips/failures.

This runner does not connect to any database except through tests, and the
PostgreSQL mode validates the disposable loopback target first.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]

SUITES = {
    'postgres': {
        'paths': ('tests/unit',),
        'minimum': 975,
        'modules': (
            'test_postgres_full_migrations_stage11',
            'test_postgres_daraja_quarantine_stage12',
            'test_postgres_recovery_stage7',
            'test_postgres_scope_review_stage10',
            'test_postgres_scope_stage9',
            'test_postgres_stage3',
            'test_postgres_stage4',
            'test_replay_register_stage5',
            'test_settlement_ledger',
            'test_settlement_migration',
        ),
    },
    'http': {
        'paths': ('tests/http',),
        'minimum': 10,
        'modules': (
            'test_stage10_internal_review_issuer',
            'test_stage12_status_intake',
            'test_mobile_read_stage8',
            'test_branch_customer_stage9',
            'test_admin_gate_stage6',
        ),
    },
    'fullapp': {
        'paths': ('tests/integration/test_full_app_boot_stage11.py',),
        'minimum': 2,
        'modules': ('test_full_app_boot_stage11',),
    },
}


class IntegrationGateError(RuntimeError):
    pass


def evaluate_junit(xml_path: Path, suite: str) -> int:
    """Verify independently observable test execution, not summary text."""
    if suite not in SUITES:
        raise IntegrationGateError('Unknown test suite')
    try:
        root = ET.parse(xml_path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise IntegrationGateError('Missing or invalid JUnit XML ledger') from exc
    cases = root.findall('.//testcase')
    conf = SUITES[suite]
    if len(cases) < conf['minimum']:
        raise IntegrationGateError(f'{suite}: only {len(cases)} testcases, require {conf["minimum"]}')
    if any(case.find(tag) is not None for case in cases
           for tag in ('skipped', 'error', 'failure')):
        skipped = sum(c.find('skipped') is not None for c in cases)
        failed = sum(c.find('failure') is not None or c.find('error') is not None for c in cases)
        raise IntegrationGateError(f'{suite}: {skipped} skipped and {failed} failures/errors; zero required')
    observed = {case.get('classname', '') + '.' + case.get('name', '') for case in cases}
    if len(observed) != len(cases):
        raise IntegrationGateError('Duplicate or empty testcase identities in JUnit ledger')
    for module in conf['modules']:
        if not any(module in name for name in observed):
            raise IntegrationGateError(f'{suite}: required module {module} never executed')
    return len(cases)


def run_suite(suite: str) -> int:
    if suite not in SUITES:
        raise IntegrationGateError('Unknown test suite')
    if suite == 'postgres':
        import os
        from scripts.postgres_test_safety import require_disposable_postgres
        require_disposable_postgres(os.getenv('WATERBILL_TEST_DATABASE_URL'))
    with tempfile.TemporaryDirectory(prefix='waterbill_stage11_junit_') as temp:
        ledger = Path(temp) / 'results.xml'
        cmd = [sys.executable, '-m', 'pytest', '-q', '--disable-warnings',
               '--junitxml', str(ledger), *SUITES[suite]['paths']]
        finished = subprocess.run(cmd, cwd=ROOT, check=False)
        if finished.returncode != 0:
            raise IntegrationGateError(f'{suite}: pytest exited {finished.returncode}')
        checked = evaluate_junit(ledger, suite)
    print(f'Stage 11 {suite} gate PASSED: {checked} executed, 0 skipped/failed')
    return checked


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', choices=tuple(SUITES), required=True)
    args = parser.parse_args()
    try:
        run_suite(args.suite)
    except (IntegrationGateError, ValueError) as exc:
        print('Stage 11 CI GATE FAILED: ' + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
