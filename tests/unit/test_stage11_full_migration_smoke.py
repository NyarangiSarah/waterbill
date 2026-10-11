"""Exercise all actual Alembic upgrade bodies with SQLite foreign keys ON.

This is an offline compatibility gate; PostgreSQL still has its OWN test with
its real database-specific constraints and locking semantics.
"""
from __future__ import annotations

from datetime import datetime

import pytest
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError

from scripts.stage11_migration_check import (
    HEAD, SchemaContractError, assert_schema_contract,
    revision_chain, upgrade_chain,
)


@pytest.fixture
def sqlite_engine():
    engine = create_engine('sqlite+pysqlite:///:memory:')
    @event.listens_for(engine, 'connect')
    def enable_fk(dbapi, _):
        dbapi.execute('PRAGMA foreign_keys=ON')
    yield engine
    engine.dispose()


def test_fresh_database_upgrades_every_real_revision(sqlite_engine):
    with sqlite_engine.begin() as conn:
        assert len(upgrade_chain(conn)) == 7
        assert assert_schema_contract(conn)
        assert not conn.execute(text('SELECT 1 FROM vending_point_branch_scopes LIMIT 1')).first()
        assert not conn.execute(text('SELECT 1 FROM scope_review_requests LIMIT 1')).first()
        assert not conn.execute(text('SELECT 1 FROM settlement_entries LIMIT 1')).first()
        assert conn.execute(text('PRAGMA foreign_keys')).scalar_one() == 1


def test_duplicate_mpesa_ids_abort_upgrade_without_erasing_financial_data(sqlite_engine):
    root, unique_fix, *later = revision_chain()
    with sqlite_engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            root.upgrade()
        # Older schema allowed the same provider transaction ID across status
        # changes. The next revision must NOT silently delete these records.
        for identity, status in [('original', 'PENDING'), ('repeat', 'COMPLETED')]:
            conn.execute(text('''INSERT INTO payments
                (id,payment_reference,amount,payment_date,status,mpesa_transaction_id,
                 mpesa_phone_number,paybill_number,allocation_status,created_at,updated_at)
                VALUES (:id,:ref,10.25,:date,:status,'PROVIDER-12345',
                        '0700000000','4037977','PENDING_MANUAL',:date,:date)'''),
                {'id': identity, 'ref': identity, 'status': status,
                 'date': datetime(2026, 10, 10)})
    with sqlite_engine.begin() as conn:
        with pytest.raises(RuntimeError, match='duplicate M-Pesa'):
            with Operations.context(MigrationContext.configure(conn)):
                unique_fix.upgrade()
        rows = conn.execute(text('SELECT id,amount FROM payments ORDER BY id')).all()
        assert len(rows) == 2
        assert all(str(amount) in ('10.25', '10.2500000000') for _, amount in rows)
        # This is an explicit, TEST-ONLY resolution, not an automatic fix.
        conn.execute(text("DELETE FROM payments WHERE id='repeat'"))
    with sqlite_engine.begin() as conn:
        with Operations.context(MigrationContext.configure(conn)):
            unique_fix.upgrade()
            for revision in later:
                revision.upgrade()
        assert assert_schema_contract(conn)
        assert conn.execute(text('SELECT id FROM payments')).scalars().all() == ['original']
        with pytest.raises(IntegrityError):
            conn.execute(text('''INSERT INTO payments
                (id,payment_reference,amount,payment_date,status,mpesa_transaction_id,
                 mpesa_phone_number,paybill_number,allocation_status,created_at,updated_at)
                VALUES ('new','new',10.25,'2026-10-10','FAILED','PROVIDER-12345',
                        '0700000000','4037977','PENDING_MANUAL','2026-10-10','2026-10-10')'''))


def test_schema_enforces_review_foreign_keys_and_refuses_audit_deletion(sqlite_engine):
    with sqlite_engine.begin() as conn:
        upgrade_chain(conn)
        with pytest.raises(IntegrityError):
            conn.execute(text("""INSERT INTO scope_review_events
                (id, review_id, action, actor_id, occurred_at)
                VALUES ('e1','unknown','approved','unknown','2026-10-10')"""))
    with sqlite_engine.begin() as conn:
        conn.execute(text("""INSERT INTO staging_operator_proof_uses
              (fingerprint,operator_id,action) VALUES (:fp,'staging-user','apply_settlement')"""),
              {'fp': 'f'*64})
        # An audit row blocks destructive downgrade, even on a test database.
        stage5 = next(x for x in revision_chain() if x.revision == 'f42a0916d77c')
        with pytest.raises(RuntimeError, match='refusing audit deletion'):
            with Operations.context(MigrationContext.configure(conn)):
                stage5.downgrade()
        assert conn.execute(text('SELECT COUNT(*) FROM staging_operator_proof_uses')).scalar_one() == 1


def test_revision_graph_detects_missing_parent_or_nonexistent_stop(tmp_path, sqlite_engine):
    with sqlite_engine.begin() as conn:
        with pytest.raises(SchemaContractError):
            upgrade_chain(conn, stop_after='not-a-revision')
        assert inspect(conn).get_table_names() == []
    # The helper must detect non-linked histories, not simply sort file names.
    bad = tmp_path / 'versions'
    bad.mkdir()
    (bad / 'root.py').write_text("revision='start'\ndown_revision=None\n", encoding='utf-8')
    (bad / 'other.py').write_text("revision='e2c4b861c709'\ndown_revision='missing'\n", encoding='utf-8')
    with pytest.raises(SchemaContractError):
        revision_chain(bad)


def test_revision_chain_starts_at_baseline_and_finishes_at_stage10():
    chain = revision_chain()
    assert chain[0].down_revision is None
    assert chain[-1].revision == HEAD
    assert len({item.revision for item in chain}) == len(chain)
