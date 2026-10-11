#!/usr/bin/env python3
"""Pure metadata check for the Alembic migration repository (no DB required)."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.deploy_preflight import audit_revision_graph  # noqa: E402


def main() -> int:
    errors = audit_revision_graph()
    if errors:
        print("Alembic revision verification: FAILED")
        for issue in errors:
            print("- " + issue)
        return 1
    print("Alembic revision verification: single continuous chain at approved head")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
