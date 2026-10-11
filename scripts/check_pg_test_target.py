#!/usr/bin/env python3
"""Abort CI before test suite touches any unsafe PostgreSQL connection."""
from __future__ import annotations

import os
from postgres_test_safety import require_disposable_postgres, UnsafeTestDatabase


def main():
    try:
        require_disposable_postgres(os.getenv("WATERBILL_TEST_DATABASE_URL"))
    except UnsafeTestDatabase as exc:
        print(f"POSTGRES TEST TARGET BLOCKED: {exc}")
        return 1
    print("PostgreSQL test target meets local disposable database policy")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
