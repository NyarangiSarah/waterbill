"""Tests must not be able to CREATE/DROP schemas on a production DSN."""
import pytest
from scripts.postgres_test_safety import require_disposable_postgres, UnsafeTestDatabase

PG = "postgresql+psycopg2://waterbill_test:ci-pass@127.0.0.1:5432/waterbill_test"
ACK = {"WATERBILL_PG_DISPOSABLE": "confirmed-temporary-loopback-only"}


def test_explicit_safe_local_database_passes():
    assert require_disposable_postgres(PG, env=ACK) == PG


@pytest.mark.parametrize("data", [{}, {"WATERBILL_PG_DISPOSABLE": "true"},
                                    {"WATERBILL_PG_DISPOSABLE": "YES"}])
def test_default_refuses_destructive_db_tests(data):
    with pytest.raises(UnsafeTestDatabase):
        require_disposable_postgres(PG, env=data)


@pytest.mark.parametrize("url", [
    "postgresql+psycopg2://owner:p@mydb.example:5432/waterbill_test",
    "postgresql+psycopg2://waterbill_test:p@10.1.1.8:5432/waterbill_test",
    "postgresql+psycopg2://waterbill_test:p@127.0.0.1:5432/production",
    "postgresql+psycopg2://postgres:p@127.0.0.1:5432/waterbill_test",
    "postgresql+psycopg2://waterbill_test:p@127.0.0.1:5433/waterbill_test",
    "postgresql+psycopg2://waterbill_test:p@127.0.0.1:5432/waterbill_test?host=prod",
    "postgresql://waterbill_test:p@127.0.0.1:5432/waterbill_test",
    "sqlite:///waterbill_test", "not-a-database-url", "",
])
def test_unsafe_database_dsn_fails_even_if_acknowledged(url):
    with pytest.raises(UnsafeTestDatabase):
        require_disposable_postgres(url, env=ACK)


def test_staging_payment_preflight_requires_independent_operator_secret():
    from importlib.util import module_from_spec, spec_from_file_location
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "scripts/deploy_preflight.py"
    spec = spec_from_file_location("_deploy_stage4", path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    env = {
        "DB_URL": PG, "SECRET_KEY": "S" * 40,
        "MOBILE_API_TOKEN": "T" * 40,
        "ALLOW_TEST_PAYMENT_INGESTION": "true",
    }
    errors = module.validate_environment(env, "staging")
    assert any("OPERATOR_TOKEN_SECRET" in e for e in errors)
    env["OPERATOR_TOKEN_SECRET"] = "S" * 40
    assert module.validate_environment(env, "staging")
    env["OPERATOR_TOKEN_SECRET"] = "4t5z7d-nonreused-verystrong-operator-secret-Ax9q"
    assert not module.validate_environment(env, "staging")
