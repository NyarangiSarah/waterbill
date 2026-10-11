"""Run the *actual* shipped Alembic upgrades against disposable connections.

This is an integration-test utility, not a deploy command. It never reads
DB_URL, DATABASE_URL, or production settings and has no remote-URL CLI mode.
The caller must supply a connection to an isolated database/schema. Only the
`--sqlite-smoke` CLI entry point is exposed locally.

We run Alembic's Operations, not a hand-maintained DDL approximation. Flask's
migrations/env.py is intentionally not imported: application secrets and
production databases must never be consulted by this test utility.
"""
from __future__ import annotations

import argparse
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, event, inspect, text

ROOT = Path(__file__).resolve().parents[1]
REVISIONS = ROOT / 'migrations' / 'versions'
HEAD = 'a12f0b6c9e21'


class SchemaContractError(AssertionError):
    """The migrated schema differs from the established security contract."""


def revision_chain(directory: Path = REVISIONS):
    """Dynamically load and validate a single root-to-head revision chain."""
    versions = {}
    for index, path in enumerate(sorted(directory.glob('*.py'))):
        if path.name == '__init__.py':
            continue
        spec = spec_from_file_location(f'_waterbill_s11_rev_{index}', path)
        if spec is None or spec.loader is None:
            raise SchemaContractError('Cannot load a migration revision')
        module = module_from_spec(spec)
        spec.loader.exec_module(module)
        revision = getattr(module, 'revision', None)
        if not revision or revision in versions:
            raise SchemaContractError('Missing or duplicate revision identifier')
        versions[revision] = module
    if not versions or HEAD not in versions:
        raise SchemaContractError('Unexpected migration head')
    roots = [m for m in versions.values() if m.down_revision is None]
    if len(roots) != 1:
        raise SchemaContractError('Multiple migration roots')
    children = {}
    for m in versions.values():
        if m.down_revision is not None:
            if m.down_revision not in versions or m.down_revision in children:
                raise SchemaContractError('Missing parent or diverging migration branches')
            children[m.down_revision] = m.revision
    result = []
    seen = set()
    rev = roots[0].revision
    while rev is not None:
        if rev in seen:
            raise SchemaContractError('Cycle in migration revisions')
        seen.add(rev)
        result.append(versions[rev])
        rev = children.get(rev)
    if set(versions) != seen or result[-1].revision != HEAD:
        raise SchemaContractError('Incomplete or unexpected migration head')
    return tuple(result)


def upgrade_chain(connection, *, stop_after: str | None = None):
    """Apply real revision upgrade() functions to a CALLER-owned connection.

    Caller exclusively controls the database. This function must never be
    invoked with a production URL and is used only in disposable test fixtures.
    """
    if connection.dialect.name not in ('sqlite', 'postgresql'):
        raise SchemaContractError('Only test SQLite or PostgreSQL are supported')
    chain = revision_chain()
    if stop_after is not None and stop_after not in {m.revision for m in chain}:
        raise SchemaContractError('Requested revision does not exist')
    applied = []
    with Operations.context(MigrationContext.configure(connection)):
        for version in chain:
            version.upgrade()
            applied.append(version.revision)
            if version.revision == stop_after:
                break
    return applied


def assert_schema_contract(connection):
    """Check independent SQL schema invariants, not just migration HEAD text."""
    inspector = inspect(connection)
    tables = set(inspector.get_table_names())
    expected = {
        'payments', 'bills', 'settlement_entries', 'payment_reversals',
        'staging_operator_proof_uses', 'account_recovery_tokens',
        'account_recovery_limits', 'vending_point_branch_scopes',
        'scope_review_requests', 'scope_review_events',
        'staging_read_grant_issues', 'users', 'clients',
        'daraja_status_queries', 'daraja_status_events',
    }
    if not expected <= tables:
        raise SchemaContractError('Missing tables: ' + ', '.join(sorted(expected - tables)))
    unique_payment = inspector.get_unique_constraints('payments')
    if not any(x.get('name') == 'uq_mpesa_transaction_id'
               and x.get('column_names') == ['mpesa_transaction_id']
               for x in unique_payment):
        raise SchemaContractError('Payment transaction uniqueness not installed')
    for table, column in [('settlement_entries', 'operation_key'),
                          ('payment_reversals', 'operation_key')]:
        if not any(column in x.get('column_names', []) for x in
                   inspector.get_unique_constraints(table)):
            raise SchemaContractError('Missing unique ' + table + '.' + column)
    expected_fk = {
        'vending_point_branch_scopes': {'vending_points', 'branches', 'users'},
        'scope_review_requests': {'vending_points', 'branches', 'users'},
        'scope_review_events': {'scope_review_requests', 'users'},
        'staging_read_grant_issues': {'users'},
        'settlement_entries': {'payments', 'bills', 'settlement_entries'},
        'daraja_status_events': {'daraja_status_queries'},
    }
    for table, targets in expected_fk.items():
        refs = {x['referred_table'] for x in inspector.get_foreign_keys(table)}
        if not targets <= refs:
            raise SchemaContractError('Missing foreign keys: ' + table)
    for table in ('users', 'clients'):
        if 'auth_epoch' not in {x['name'] for x in inspector.get_columns(table)}:
            raise SchemaContractError(table + ': missing account session epoch')
    checks = {c.get('name') for c in inspector.get_check_constraints('scope_review_requests')}
    if not {'ck_scope_review_independence', 'ck_scope_review_decision'} <= checks:
        raise SchemaContractError('Two-person review is not DB-enforced')
    index_names = {idx['name'] for idx in inspector.get_indexes('scope_review_requests')}
    if 'ux_scope_one_pending_per_point' not in index_names:
        raise SchemaContractError('Missing one-pending-review unique index')
    # Even a valid provider callback can only be recorded as UNTRUSTED.
    daraja_checks = {x.get('name') for x in inspector.get_check_constraints('daraja_status_events')}
    if 'ck_daraja_event_untrusted' not in daraja_checks:
        raise SchemaContractError('Daraja callback trust invariant not installed')
    daraja_uniques = {tuple(x.get('column_names') or ()) for x in inspector.get_unique_constraints('daraja_status_events')}
    if ('query_id', 'event_kind', 'payload_sha256') not in daraja_uniques:
        raise SchemaContractError('Daraja callback replay uniqueness not installed')
    for table in ('daraja_status_queries', 'daraja_status_events',
                  'vending_point_branch_scopes', 'scope_review_requests',
                  'scope_review_events', 'staging_read_grant_issues',
                  'settlement_entries', 'payment_reversals'):
        if connection.execute(text('SELECT 1 FROM ' + table + ' LIMIT 1')).first() is not None:
            raise SchemaContractError(table + ' not empty on a new test database')
    return True


def sqlite_smoke() -> None:
    """Run all eight upgrades in disposable memory with FK enforcement."""
    engine = create_engine('sqlite+pysqlite:///:memory:')
    @event.listens_for(engine, 'connect')
    def enforce_foreign_keys(dbapi_connection, _):
        dbapi_connection.execute('PRAGMA foreign_keys=ON')
    try:
        with engine.begin() as connection:
            applied = upgrade_chain(connection)
            assert_schema_contract(connection)
        print('SQLite migration smoke PASSED: ' + ' -> '.join(applied))
        print('PostgreSQL and Flask HTTP verification NOT performed by this command')
    finally:
        engine.dispose()


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--sqlite-smoke', action='store_true', required=True)
    cli.parse_args()
    sqlite_smoke()
