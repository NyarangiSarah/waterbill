"""Real PostgreSQL 16 semantics: run only in disposable GitHub CI service.

This test exercises two INDEPENDENT connections and requires Postgres's
physical row lock and unique constraint. It cannot pass on SQLite. Nothing
here connects to a customer's database or promotes synthetic receipts.
"""
import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, OperationalError


@pytest.mark.skipif(not os.getenv("WATERBILL_TEST_DATABASE_URL"),
                    reason="PostgreSQL 16 CI service is not configured locally")
def test_postgres_nowait_locks_and_unique_payment_keys():
    from scripts.postgres_test_safety import require_disposable_postgres

    url = require_disposable_postgres(os.environ["WATERBILL_TEST_DATABASE_URL"])
    schema = "waterbill_s4_" + uuid4().hex[:16]
    admin = create_engine(url, pool_pre_ping=True)
    assert admin.dialect.name == "postgresql"
    with admin.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"},
                           pool_size=2, max_overflow=0)
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE account_lock(id integer PRIMARY KEY, value integer NOT NULL)"))
            conn.execute(text("INSERT INTO account_lock(id, value) VALUES (1, 100)"))
            conn.execute(text("CREATE TABLE operation_keys(id varchar(80) PRIMARY KEY, amount numeric(10,2) NOT NULL CHECK(amount > 0))"))
            conn.execute(text("INSERT INTO operation_keys(id, amount) VALUES ('fixed-request-key', 10.25)"))
        with engine.connect() as first:
            first.execute(text("SELECT value FROM account_lock WHERE id=1 FOR UPDATE"))
            # Different connection obtains no lock: proves a true row-level
            # transaction serialization barrier rather than mocked SQL.
            with engine.connect() as second:
                with pytest.raises(OperationalError):
                    second.execute(text("SELECT value FROM account_lock WHERE id=1 FOR UPDATE NOWAIT"))
                second.rollback()
            first.execute(text("UPDATE account_lock SET value=90 WHERE id=1"))
            first.commit()
        with engine.connect() as second:
            assert second.execute(text("SELECT value FROM account_lock WHERE id=1")).scalar_one() == 90
        with engine.connect() as conn:
            trans = conn.begin()
            with pytest.raises(IntegrityError):
                conn.execute(text("INSERT INTO operation_keys(id, amount) VALUES ('fixed-request-key', 99)"))
            trans.rollback()
            assert conn.execute(text("SELECT count(*), max(amount) FROM operation_keys")).one() == (1, 10.25)
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        admin.dispose()
