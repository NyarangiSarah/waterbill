"""Ensure the Stage 12 static CI safety checker rejects common regressions."""
from pathlib import Path

import pytest
from scripts.check_stage12_contract import check_sources

ROOT=Path(__file__).resolve().parents[2]
SOURCES={
    'app': (ROOT/'app.py').read_text(),
    'route': (ROOT/'modules/payment/status_ingress_http.py').read_text(),
    'quarantine': (ROOT/'modules/payment/status_quarantine.py').read_text(),
    'migration': (ROOT/'migrations/versions/a12f0b6c9e21_quarantined_status_callbacks.py').read_text(),
    'configuration': (ROOT/'config/config.py').read_text(),
}


def test_shipped_sources_meet_static_no_payment_promotion_rules():
    assert check_sources(**SOURCES)==[]


@pytest.mark.parametrize('source,original,replacement', [
    ('app','flask_app.register_blueprint(stage12_daraja_bp)','pass'),
    ('route',"settings.get('PROJECT_ENVIRONMENT') != 'staging'",'False'),
    ('route','request.is_secure','True'),
    ('route','ingest_signed_callback(','ignore_callback('),
    ('quarantine','trust_level=\'untrusted\'','trust_level=\'verified\''),
    ('quarantine','.with_for_update()','.all()'),
    ('migration',"trust_level = 'untrusted'","trust_level = 'verified'"),
    ('migration','tr_daraja_events_immutable_delete','tr_daraja_events_missing_delete'),
    ('configuration',"_flag('STAGE12_DARAJA_STATUS_INTAKE_ENABLED')","True"),
])
def test_security_contract_mutations_are_rejected(source,original,replacement):
    altered=dict(SOURCES)
    assert original in altered[source]
    altered[source]=altered[source].replace(original,replacement)
    assert check_sources(**altered)


def test_callback_handler_with_payment_service_is_rejected():
    altered=dict(SOURCES)
    altered['route']+='\n# PaymentService\n'
    assert check_sources(**altered)
