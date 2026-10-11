"""Run the ACTUAL WaterBill application factory, not an isolated mini-app.

This CI-only test installs every declared runtime dependency and uses a
throwaway SQLite database. It does not provide evidence of real PostgreSQL,
SMTP, payment-provider or production authorization integration.
"""
import pytest
from sqlalchemy import text


@pytest.fixture
def actual_app(monkeypatch, tmp_path):
    # Explicitly override database connection settings BEFORE importing app.
    # Never read local .env or connect to a real payment-provider endpoint.
    monkeypatch.setenv('PROJECT_ENV', 'development')
    monkeypatch.setenv('DB_URL', 'sqlite+pysqlite:///' + str(tmp_path / 'http-smoke.sqlite'))
    monkeypatch.delenv('DATABASE_URL', raising=False)
    monkeypatch.setenv('SECRET_KEY', 'CI-test-app-session-KEY-nonproduction-123456789')
    monkeypatch.setenv('MOBILE_API_TOKEN', 'CI-only-shared-test-token-1234567890-ABCDEFG')
    monkeypatch.setenv('ALLOW_TEST_PAYMENT_INGESTION', 'false')
    monkeypatch.delenv('STAGING_ADMIN_ORIGIN', raising=False)
    from app import create_app
    webapp = create_app()
    webapp.config.update(TESTING=True, PROPAGATE_EXCEPTIONS=True)
    yield webapp
    from db.create import db
    with webapp.app_context():
        db.session.remove()
        db.engine.dispose()


def test_real_app_registers_mobile_and_admin_routes_without_external_services(actual_app):
    from db.create import db
    registered = {rule.endpoint.split('.')[0] for rule in actual_app.url_map.iter_rules()}
    assert {'mobile_customer_bp', 'mobile_payment_bp', 'mobile_vending_bp',
            'mobile_meter_reading_bp', 'stage10_bp'} <= registered
    with actual_app.app_context():
        assert db.session.execute(text('SELECT 1')).scalar_one() == 1


@pytest.mark.parametrize('url', [
    '/api/mobile/customers',
    '/api/mobile/payments',
    '/api/mobile/vending-points',
    '/api/mobile/meter-readings',
])
def test_real_app_blocks_unauthenticated_mobile_reads_before_database_access(actual_app, url):
    with actual_app.test_client() as client:
        response = client.get(url)
    assert response.status_code == 401, (url, response.status_code)
    assert response.get_json().get('error') == 'Authentication required'


def test_real_app_blocks_financial_writes_in_development_even_with_service_token(actual_app):
    with actual_app.test_client() as client:
        response = client.post('/api/mobile/payments',
                               headers={'Authorization': 'Bearer ' + actual_app.config['MOBILE_API_TOKEN']},
                               json={'amount': '10.00'})
    assert response.status_code == 503
    assert response.get_json().get('error')


def test_actual_flask_migrate_upgrade_reaches_stage10_head_on_disposable_db(actual_app):
    """Unlike Operations-only tests, use the registered Flask-Migrate env.py."""
    from flask_migrate import upgrade
    from db.create import db
    from scripts.stage11_migration_check import HEAD
    from scripts.deploy_preflight import REQUIRED_TABLES
    from sqlalchemy import inspect

    with actual_app.app_context():
        upgrade(directory='migrations')
        assert db.session.execute(text('SELECT version_num FROM alembic_version')).scalar_one() == HEAD
        assert REQUIRED_TABLES <= set(inspect(db.engine).get_table_names())
        assert db.session.execute(text('SELECT COUNT(*) FROM scope_review_requests')).scalar_one() == 0
        assert db.session.execute(text('SELECT COUNT(*) FROM settlement_entries')).scalar_one() == 0
