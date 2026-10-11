#!/usr/bin/env python3
"""Independent static release tripwire for untrusted Daraja sandbox intake.

This is NOT provider authentication or a substitute for executing Flask,
PostgreSQL and Safaricom sandbox tests. It catches accidental removal of
staging/TLS/HMAC/no-posting guards during future application edits.
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def check_sources(*, app: str, route: str, quarantine: str, migration: str,
                  configuration: str) -> list[str]:
    problems=[]
    try:
        ast.parse(app); ast.parse(route); ast.parse(quarantine)
        ast.parse(migration); ast.parse(configuration)
    except SyntaxError:
        return ['Stage 12 source contains invalid Python syntax']
    requirements={
        'Stage 12 route is registered': 'flask_app.register_blueprint(stage12_daraja_bp)' in app,
        'Stage 12 ingest requires explicit staging': "settings.get('PROJECT_ENVIRONMENT') != 'staging'" in route,
        'Stage 12 ingest requires an enabled switch': "settings.get('STAGE12_DARAJA_STATUS_INTAKE_ENABLED') is not True" in route,
        'Stage 12 ingest rejects non-HTTPS': 'request.is_secure' in route,
        'Stage 12 ingest uses signed gateway proof': 'ingest_signed_callback(' in route,
        'Stage 12 ingest is no financial write': not any(
            bad in route for bad in ('PaymentService', 'SettlementService', 'record_payment(', 'mark_completed(')),
        'No financial models are in callback journal': 'from db.models.payment' not in quarantine,
        'Status journal never marks provider notices verified': "trust_level='untrusted'" in quarantine,
        'Status journal uses durable row locking': '.with_for_update()' in quarantine,
        'Status journal persists unique provider correlations': "connection.execute(sa.insert(queries)" in quarantine,
        'Status journal has replay deduplication': 'payload_sha256 == fingerprint' in quarantine,
        'Status event trust is checked in DB': "trust_level = 'untrusted'" in migration,
        'Status event update trigger exists': 'tr_daraja_events_immutable_update' in migration,
        'Status event delete trigger exists': 'tr_daraja_events_immutable_delete' in migration,
        'Production config does not silently enable staging intake': '_flag(\'STAGE12_DARAJA_STATUS_INTAKE_ENABLED\')' in configuration,
    }
    for description, condition in requirements.items():
        if not condition:
            problems.append(description)
    return problems


def main() -> int:
    locations={
        'app': 'app.py',
        'route': 'modules/payment/status_ingress_http.py',
        'quarantine': 'modules/payment/status_quarantine.py',
        'migration': 'migrations/versions/a12f0b6c9e21_quarantined_status_callbacks.py',
        'configuration': 'config/config.py',
    }
    issues=check_sources(**{name:(ROOT/path).read_text() for name,path in locations.items()})
    for issue in issues:
        print('Stage 12 callback guard missing: '+issue)
    if issues:return 1
    print('Stage 12 contract guard: disabled-by-default, staging HTTPS/HMAC, quarantine-only')
    return 0


if __name__=='__main__':
    raise SystemExit(main())
