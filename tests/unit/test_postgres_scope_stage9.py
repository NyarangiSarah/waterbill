"""PostgreSQL 16 Stage 9 *disposable-schema* scope / read-only integration.

Automatically skipped without WATERBILL_TEST_DATABASE_URL. Safety preflight
rejects production DBs before *any* CREATE SCHEMA. No live customer data.
"""
import os
from datetime import datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, create_engine, inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext

from modules.auth.branch_scope import scoped_customer_ids

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(not os.getenv('WATERBILL_TEST_DATABASE_URL'),
                    reason='requires validated disposable PostgreSQL 16 CI database')
def test_postgres_stage9_scope_fk_independence_revocation_and_read_only():
    from scripts.postgres_test_safety import require_disposable_postgres

    url = os.environ['WATERBILL_TEST_DATABASE_URL']
    require_disposable_postgres(url)
    admin = create_engine(url)
    assert admin.dialect.name == 'postgresql'
    schema = 'waterbill_s9_' + uuid4().hex[:14]
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA {schema}'))
    engine = create_engine(url, connect_args={'options': f'-csearch_path={schema}'})
    try:
        md = MetaData()
        Table('users', md, Column('id', String(60), primary_key=True))
        Table('branches', md, Column('id', Integer, primary_key=True))
        Table('vending_points', md, Column('id', String(60), primary_key=True))
        customers = Table('customers', md,
                          Column('id', String(60), primary_key=True),
                          Column('customer_number', String(60), nullable=False),
                          Column('vending_point_id', String(60), nullable=False))
        md.create_all(engine)
        spec = spec_from_file_location('postgres_scope_revision',
                    ROOT / 'migrations/versions/b942ae8139c1_reviewed_vending_branch_scopes.py')
        migration = module_from_spec(spec)
        spec.loader.exec_module(migration)
        with engine.begin() as conn:
            with Operations.context(MigrationContext.configure(conn)):
                migration.upgrade()
            conn.execute(text("INSERT INTO users(id) VALUES ('reviewer'), ('approver')"))
            conn.execute(text('INSERT INTO branches(id) VALUES (1), (2)'))
            conn.execute(text("INSERT INTO vending_points(id) VALUES ('vp1'), ('vp2')"))
            conn.execute(text("INSERT INTO customers(id,customer_number,vending_point_id) "
                              "VALUES ('c1','C-1','vp1'), ('c2','C-2','vp2')"))
        with pytest.raises(IntegrityError):
            with engine.begin() as conn:
                conn.execute(text("INSERT INTO vending_point_branch_scopes "
                                  "(vending_point_id,branch_id,evidence_sha256,verified_by,"
                                  "approved_by,approved_at) VALUES "
                                  "('vp1',1,:e,'reviewer','reviewer',:t)"),
                             {'e': 'a'*64, 't': datetime(2026, 9, 1)})
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO vending_point_branch_scopes "
                              "(vending_point_id,branch_id,evidence_sha256,verified_by,"
                              "approved_by,approved_at) VALUES "
                              "('vp1',1,:e,'reviewer','approver',:t)"),
                         {'e': 'b'*64, 't': datetime(2026, 9, 1)})
        assert 'ix_scope_branch_active' in {
            item['name'] for item in inspect(engine).get_indexes('vending_point_branch_scopes')}
        with engine.connect() as conn:
            conn.exec_driver_sql('SET TRANSACTION READ ONLY')
            now = datetime(2026, 10, 10)
            assert conn.execute(scoped_customer_ids(
                customers, branch_id=1, customer_number='C-1', at=now)).scalars().all() == ['c1']
            assert conn.execute(scoped_customer_ids(
                customers, branch_id=2, customer_number='C-1', at=now)).scalars().all() == []
            assert conn.execute(scoped_customer_ids(
                customers, branch_id=1, customer_number='C-2', at=now)).scalars().all() == []
            with pytest.raises(DBAPIError, match='(?i)read.only'):
                conn.execute(text("DELETE FROM vending_point_branch_scopes WHERE vending_point_id='vp1'"))
            conn.rollback()
        with engine.begin() as conn:
            conn.execute(text("UPDATE vending_point_branch_scopes SET revoked_at=:t "
                              "WHERE vending_point_id='vp1'"), {'t': datetime(2026, 10, 11)})
        with engine.connect() as conn:
            assert conn.execute(scoped_customer_ids(
                customers, branch_id=1, customer_number='C-1',
                at=datetime(2026, 10, 12))).scalars().all() == []
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS {schema} CASCADE'))
        admin.dispose()
