"""Hard safety gate for PostgreSQL tests that CREATE and DROP schemas.

Use only with a disposable LOCAL PostgreSQL server and CI-generated test DB.
Refuse remote hosts, alternate users/databases, DSN query overrides and
missing explicit acknowledgement. Intended to run before any DDL occurs.
"""
from __future__ import annotations

import os

from sqlalchemy.engine import make_url


class UnsafeTestDatabase(ValueError):
    pass


def require_disposable_postgres(url: str | None, *, env=None) -> str:
    data = os.environ if env is None else env
    if data.get("WATERBILL_PG_DISPOSABLE") != "confirmed-temporary-loopback-only":
        raise UnsafeTestDatabase("Refusing schema-changing tests: disposable DB acknowledgement required")
    if not url:
        raise UnsafeTestDatabase("Disposable DB URL is missing")
    try:
        parsed = make_url(url)
    except Exception:
        raise UnsafeTestDatabase("Invalid disposable PostgreSQL test URL") from None
    if (parsed.drivername not in {"postgresql+psycopg2", "postgresql+psycopg"}
            or parsed.host not in {"localhost", "127.0.0.1", "::1"}
            or parsed.port != 5432
            or parsed.database != "waterbill_test"
            or parsed.username != "waterbill_test"
            or bool(parsed.query)):
        raise UnsafeTestDatabase("Tests require local waterbill_test database and isolated test user")
    return url
