"""Fail-closed preflight checks, without revealing configured credentials."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from sqlalchemy import create_engine

ROOT = Path(__file__).resolve().parents[2]
script = ROOT / "scripts/deploy_preflight.py"
spec = spec_from_file_location("_waterbill_deploy_preflight", script)
preflight = module_from_spec(spec)
spec.loader.exec_module(preflight)


VALID = {
    "DB_URL": "postgresql+psycopg2://account:hidden-password@127.0.0.1:5432/waterbill_staging",
    "SECRET_KEY": "S" * 40,
    "MOBILE_API_TOKEN": "T" * 40,
}


def test_valid_staging_settings_never_contact_a_database():
    assert preflight.validate_environment(VALID, "staging") == []
    assert preflight.main(["--mode", "staging"], VALID) == 0


def test_invalid_settings_fail_closed_even_if_not_connecting(capsys):
    env = {"DB_URL": "sqlite:///:memory:", "SECRET_KEY": "123", "MOBILE_API_TOKEN": "REPLACE_BAD"}
    assert preflight.main(["--mode", "staging"], env) == 1
    output = capsys.readouterr().out
    assert "NOT READY" in output
    assert "PostgreSQL" in output
    assert "REPLACE_BAD" not in output


def test_production_rejected_until_real_provider_verification_is_implemented(capsys):
    errors = preflight.validate_environment(VALID, "production")
    assert any("verification" in error for error in errors)
    assert preflight.main(["--mode", "production", "--connect"], VALID) == 1
    output = capsys.readouterr().out
    assert "hidden-password" not in output


def test_invalid_url_is_reported_without_echoing_credentials():
    env = {**VALID, "DB_URL": "not a uri with bad details"}
    errors = preflight.validate_environment(env, "staging")
    assert any("valid SQLAlchemy" in error for error in errors)


def test_staging_connect_option_checks_schema_only_when_settings_pass(monkeypatch):
    called = []
    monkeypatch.setattr(preflight, "verify_database", lambda url: called.append(url) or [])
    assert preflight.main(["--mode", "staging", "--connect"], VALID) == 0
    assert called == [VALID["DB_URL"]]
    assert preflight.main(["--mode", "staging", "--connect"], {}) == 1
    assert len(called) == 1
