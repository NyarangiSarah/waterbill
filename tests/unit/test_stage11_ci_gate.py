"""Prove the CI gate cannot treat skipped integration tests as a pass."""
from xml.etree.ElementTree import Element, SubElement, ElementTree

import pytest

from scripts.stage11_ci_gate import IntegrationGateError, SUITES, evaluate_junit


def ledger(tmp_path, suite, *, omitted=(), skipped=(), failed=(), duplicate=False):
    root = Element('testsuites')
    section = SubElement(root, 'testsuite')
    modules = [m for m in SUITES[suite]['modules'] if m not in omitted]
    length = max(SUITES[suite]['minimum'], len(modules))
    for i in range(length):
        module = modules[i % len(modules)] if modules else 'unrelated_module'
        case = SubElement(section, 'testcase', {
            'classname': 'tests.unit.' + module,
            'name': 'test_' + (str(i) if not duplicate else 'same'),
        })
        if i in skipped:
            SubElement(case, 'skipped')
        if i in failed:
            SubElement(case, 'failure')
    out = tmp_path / 'ledger.xml'
    ElementTree(root).write(out, encoding='utf-8')
    return out


@pytest.mark.parametrize('suite', ['postgres', 'http', 'fullapp'])
def test_gate_accepts_full_distinct_unskipped_ledger(tmp_path, suite):
    path = ledger(tmp_path, suite)
    assert evaluate_junit(path, suite) >= SUITES[suite]['minimum']


@pytest.mark.parametrize('suite', ['postgres', 'http', 'fullapp'])
def test_gate_rejects_skipped_and_failed_cases(tmp_path, suite):
    with pytest.raises(IntegrationGateError, match='skipped'):
        evaluate_junit(ledger(tmp_path, suite, skipped=(0,)), suite)
    with pytest.raises(IntegrationGateError, match='failure'):
        evaluate_junit(ledger(tmp_path, suite, failed=(0,)), suite)


def test_gate_rejects_duplicate_results_and_missing_required_module(tmp_path):
    with pytest.raises(IntegrationGateError, match='Duplicate'):
        evaluate_junit(ledger(tmp_path, 'http', duplicate=True), 'http')
    with pytest.raises(IntegrationGateError, match='never executed'):
        evaluate_junit(ledger(tmp_path, 'http', omitted=('test_mobile_read_stage8',)), 'http')


def test_gate_rejects_missing_and_too_small_ledger(tmp_path):
    with pytest.raises(IntegrationGateError, match='Missing'):
        evaluate_junit(tmp_path / 'absent.xml', 'postgres')
    path = tmp_path / 'few.xml'
    path.write_text('<testsuites><testsuite><testcase classname="m" name="t"/></testsuite></testsuites>')
    with pytest.raises(IntegrationGateError, match='only 1'):
        evaluate_junit(path, 'postgres')
