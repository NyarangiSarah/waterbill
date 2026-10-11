# Stage 11: actual migration and integration verification

**State:** Locally verified: Alembic revision-body migrations on SQLite; dependency-free unit suite. **NOT locally verified:** PostgreSQL 16, the actual Flask application, Flask-Migrate, SMTP and Safaricom. Do not use a green SQLite run as proof of PostgreSQL concurrency, network authentication or production readiness.

## Why the earlier test totals were not enough

Earlier stages had eight database tests marked `skipif(WATERBILL_TEST_DATABASE_URL is missing)` and HTTP tests using `pytest.importorskip('flask')`. Ordinary `pytest` can finish with exit code zero even if every integration test is skipped. Stage 11 adds a CI verifier that reads pytest's *JUnit testcase ledger*, checks required module coverage, requires a minimum test count, and rejects **any skip**, test error, failure or duplicate testcase identity. The success of these tests cannot be inferred from source-code or YAML syntax alone.

## What Stage 11 actually runs locally

```bash
python scripts/stage11_migration_check.py --sqlite-smoke
python -m pytest -q tests/unit
python scripts/verify_revision_chain.py
python scripts/check_admin_route_guards.py
python scripts/check_mobile_read_routes.py
python scripts/check_branch_scope_wiring.py
python scripts/check_stage10_routes.py
```

The first command creates a **fresh in-memory SQLite database**, enables foreign keys and runs all seven shipped Alembic upgrade bodies in revision order. It asserts SQL constraints, payment transaction uniqueness, settlement ledger foreign keys, session revocation columns, independent ownership review checks, indices and the absence of manufactured payments or ownership mappings. Separate regression tests introduce conflicting historical payment rows to prove the uniqueness upgrade fails *before changing those records*. These are compatibility checks, **not** real Flask-Migrate or PostgreSQL deployment tests.

## GitHub Actions checks that must execute before Stage 11 sign-off

1. **Core test and syntax audit / core:** offline tests and SQLite migration smoke. PostgreSQL-specific skips are expected **in this job only**.
2. **Core test and syntax audit / http-admin-gate:** installs Flask and Flask-Login; `python scripts/stage11_ci_gate.py --suite http` must execute all existing HTTP mini-app tests with zero skipped/failed cases.
3. **Core test and syntax audit / full-app-http:** installs `requirements.txt` and the test dependencies. The gate runs the actual WaterBill `create_app()` factory, checks authenticated API protection and calls Flask-Migrate `upgrade()` on a disposable SQLite database, confirming the `alembic_version` table is at the approved revision. This job is **not an SMTP/M-Pesa or PostgreSQL verification**.
4. **PostgreSQL settlement verification / postgres-ledger:** runs a disposable, local PostgreSQL 16 service with `waterbill_test` role and database. `WATERBILL_PG_DISPOSABLE=confirmed-temporary-loopback-only` is required and the PostgreSQL test target guard rejects remote/non-test databases. `python scripts/stage11_ci_gate.py --suite postgres` must execute the whole unit suite and all nine PostgreSQL-specific integration checks **without skipped tests**. It applies every historical migration to a random isolated schema, inspects constraints, tests provider-transaction uniqueness and checks concurrency using independent connections. No customer data is connected, read, copied or modified.

Run the GitHub Actions checks against the actual GitHub repository containing these changes, and retain job URLs/artifacts. **Merely including workflow YAML does not mean the job passed.** Do not use the standard full unit-suite exit code alone as proof of live PostgreSQL testing.

## Remaining release blockers

- Run the GitHub Actions jobs and fix any real PostgreSQL/Flask failures. CI is not executed by merely extracting the ZIPs.
- Independently verify migration behavior against a sanitized, representative schema **only with permission**, with a backup-and-restore rehearsal. Never test against production or an actual customer ledger.
- Configure and validate an individual operator identity provider, production-specific branch mapping approvals, SMTP, reverse-proxy TLS, callback authentication and independent Safaricom M-Pesa settlement confirmation. Production posting remains disabled.
- Confirm legitimate licensing authority and original human authorship. Automated new work is AI-assisted; do not misrepresent it as inherited human work or invent past commits/PRs.
- User-designated maintainer contact: **kingharryde1@gmail.com** (contact information, not proof of IP ownership).

## Applying files without rewriting Git history

Use **either** the Stage 10→11 delta on a repo already upgraded through Stage 10 **or** the Stage 11 cumulative overlay on the original WaterBill repo. Do not apply both. Neither contains `.git` and neither creates/fakes historical commits. Review the Git diff, run checks, and commit genuinely authored changes prospectively.
