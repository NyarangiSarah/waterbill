"""Review critical wiring without importing optional Flask/database libraries.

These checks complement numerical tests; they are not end-to-end security tests.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def source(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_mobile_api_guard_integrated_into_app_factory():
    tree = ast.parse(source("app.py"))
    app_factory = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "create_app")
    guards = [n for n in ast.walk(app_factory)
              if isinstance(n, ast.FunctionDef) and n.name == "protect_mobile_api"]
    assert len(guards) == 1
    guard = guards[0]
    assert any(isinstance(n, ast.Call) and getattr(n.func, "id", None) == "valid_service_bearer"
               for n in ast.walk(guard))


def test_payment_routes_use_uuid_string_converters():
    text = source("views/api2/payment.py")
    assert "<int:payment_id>" not in text
    assert "<string:payment_id>" in text


def test_payment_transactions_have_a_standalone_unique_constraint():
    assert "name='uq_mpesa_transaction_id'" in source("db/models/payment/payment.py")
    assert "Resolve duplicate M-Pesa transaction IDs" in source(
        "migrations/versions/c842e29bd1f0_unique_transaction_ids.py")


def test_config_contains_no_hardcoded_database_password_or_debug_secret():
    text = source("config/config.py")
    assert "postgresql://" not in text
    assert "SECRET_KEY = 'development'" not in text
    assert "int(os.getenv(\"MAIL_PORT\", \"465\"))" in text


def test_only_uuid_ids_in_meter_and_payment_service_signatures():
    text = source("modules/meter_reading/meter_reading.py")
    assert "meter_account_id: int" not in text
    assert "meter_account_id: str" in text
    assert "<int:meter_account_id>" not in source("views/api2/meter_reading.py")
    assert "<string:meter_account_id>" in source("views/api2/meter_reading.py")


def test_requirements_are_not_utf16_or_bom_encoded():
    data = (ROOT / "requirements.txt").read_bytes()
    assert not data.startswith((b"\xff\xfe", b"\xfe\xff"))
    data.decode("utf-8")
