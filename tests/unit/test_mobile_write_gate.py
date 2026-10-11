"""Enforce fail-closed behavior for all mutable legacy mobile API surfaces."""
from pathlib import Path
import ast

import pytest
from modules.utils.service_auth import mobile_write_block_reason

MANAGED = ("mobile_customer_bp", "mobile_vending_bp", "mobile_meter_reading_bp", "mobile_payment_bp")


@pytest.mark.parametrize("blueprint", MANAGED)
@pytest.mark.parametrize("method", ("POST", "PUT", "PATCH", "DELETE"))
@pytest.mark.parametrize("opt_in", (True, False))
def test_production_never_allows_shared_token_mobile_write(blueprint, method, opt_in):
    assert mobile_write_block_reason(
        deployment="production", blueprint=blueprint, method=method,
        staging_payment_enabled=opt_in)


@pytest.mark.parametrize("method", ("GET", "HEAD", "OPTIONS"))
@pytest.mark.parametrize("blueprint", MANAGED)
def test_write_gate_delegates_read_only_methods_to_separate_stage8_read_gate(blueprint, method):
    assert mobile_write_block_reason(
        deployment="production", blueprint=blueprint, method=method,
        staging_payment_enabled=False) is None


@pytest.mark.parametrize("method", ("POST", "PUT", "PATCH", "DELETE"))
def test_payment_writes_require_staging_opt_in_not_just_shared_token(method):
    assert mobile_write_block_reason(
        deployment="staging", blueprint="mobile_payment_bp", method=method,
        staging_payment_enabled=False)
    assert mobile_write_block_reason(
        deployment="staging", blueprint="mobile_payment_bp", method=method,
        staging_payment_enabled=True) is None


def test_non_mobile_web_routes_are_not_accidentally_blocked():
    assert mobile_write_block_reason(
        deployment="production", blueprint="app_views", method="POST",
        staging_payment_enabled=False) is None


def test_app_factory_integrates_full_write_gate_not_only_old_payment_endpoint_list():
    tree = ast.parse((Path(__file__).resolve().parents[2] / "app.py").read_text())
    factory = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "create_app")
    guard = next(n for n in ast.walk(factory) if isinstance(n, ast.FunctionDef)
                 and n.name == "protect_mobile_api")
    assert any(isinstance(n, ast.Call) and getattr(n.func, "id", None) ==
               "mobile_write_block_reason" for n in ast.walk(guard))
