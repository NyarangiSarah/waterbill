# Deployment verification and release checklist — Stage 2

**Current result: BLOCKED for production.** Do not mistake test counts for
completion of security, provider verification or ownership requirements.

## Local deterministic verification

1. Target Python 3.11 for the dependency baseline; create a fresh environment.
2. Install dependencies for isolated checks: `pip install -r requirements-test.txt`.
3. Run `python -m pytest -q tests/unit`, then syntax-check all first-party `.py`
   files. SQLite SQLAlchemy service tests exercise real commits, FKs, unique
   constraints and the actual settlement model classes. SQLite ignores
   `SELECT FOR UPDATE`; the separate PostgreSQL gate is mandatory.
4. Generate two *different*, sufficiently random secrets for `SECRET_KEY` and
   `MOBILE_API_TOKEN`; do not put either into public clients or repositories.
5. Set `DB_URL` to a **disposable staging PostgreSQL database** and run:

   ```bash
   python scripts/deploy_preflight.py --mode staging
   python scripts/deploy_preflight.py --mode staging --connect
   ```

   The second command checks metadata and the Alembic revision by read-only
   queries. It does **not** migrate or verify financial data.

## PostgreSQL CI job

`.github/workflows/postgres-verification.yml` starts PostgreSQL 16 with CI-only
credentials and runs `test_settlement_ledger.py` and
`test_settlement_migration.py` using `WATERBILL_TEST_DATABASE_URL`. These tests:

- exercise transaction writes and replay protection on a real database;
- attempt two concurrent credits to the same bill and require one to fail;
- execute the actual new ledger Alembic revision in an isolated temporary
  schema and inspect its unique keys, foreign keys, check constraints and
  destructive-downgrade protection.

**Limitation:** The migration test seeds temporary parent tables to isolate the
new revision. It does NOT prove the full legacy Alembic chain matches an
existing customer deployment. The Github workflow has not been run/verified
from this offline environment. Inspect the live CI logs, not just YAML.

## Database rollout after CI

1. Back up staging and confirm a restoration (not simply a backup command).
2. Inspect existing `mpesa_transaction_id` duplicates, legacy
   `payment_allocations`, direct bill IDs, account opening balances, money
   columns and enum status values. Never auto-merge duplicate funds.
3. Rehearse **all** Alembic migrations from the actual staging schema. The
   original baseline may not represent current live deployments; review drift.
4. Validate table constraints and concurrent idempotency behavior against
   staged, anonymized financial evidence.
5. Run role/tenant authorization tests, webhook authenticity checks,
   transaction and reversal provider confirmations, audit log checks, restore
   drills, monitored rollback and operational incident response.
6. Perform a live HTTP smoke test with test credentials and a sandbox provider,
   never a real user's funds. Enable staging money-writing endpoints only under
   controlled testing by setting `ALLOW_TEST_PAYMENT_INGESTION=true`.
7. Production payment writes remain **hard-blocked** regardless of that flag.
   A new audited provider adapter, per-operator RBAC and release approval are
   required before removing the gate.

## Ownership and GitHub evidence

There are only **six original commits** in the supplied Git archive, and this
repair does not change historical timestamps, authors, or contribution counts.
Apply reviewed overlays on the authentic checkout and create new commits only
for actual dated work with true author attribution. A Git email or profile
entry does not independently establish copyright ownership. Collect documented
licensing authority, collaborator permissions, human-vs-AI authorship evidence
and third-party asset inventories before submitting to a codebase buyer.


## Stage 3 update (10 October 2026)

Use `docs/stage3-audit-runbook.md` for the stronger write gate, read-only
account audit, migration graph verification and new PostgreSQL CI tests.
Stage 3 has no new Alembic revision; the approved head remains
`f42a0916d77c`. Locally the PostgreSQL-dependent tests are skipped, not passed.


#### Stage 5 migration and operator-proof release gate

The staging database must be at `f42a0916d77c`; a clean old Stage 2 head is
not sufficient. The read-only preflight checks primary-key uniqueness,
constraint names and the audit index on `staging_operator_proof_uses`.
Only a real PostgreSQL CI run can establish cross-connection replay prevention.
A missing trusted operator-token issuer, callback verification or bank
reconciliation still blocks production enablement.


## Stage 6 admin-security release gate

- Run `python scripts/check_admin_route_guards.py` and both pytest suites
  (`tests/unit`, `tests/http`) on a controlled Python 3.11 GitHub CI runner.
- Independently exercise the **whole Flask application** with a disposable DB,
  verified admin and non-admin login, rejected cross-branch operations, missing
  CSRF, revoked permissions, and user status changes.
- Confirm that admins can still submit browser form actions with the new
  CSRF header; custom fetch clients require updates.
- Keep anonymous password-reset disabled until a safe, rate-limited,
  time-bound, one-use recovery-token design is implemented and deployed.
- Do not change production financial-write blocks without a reviewed
  payment-provider and tenant-authorization release.

## Stage 7 account recovery rollout

The current single Alembic head is now **`7b71c6d8e2f0`**, superseding
`f42a0916d77c`. The staging preflight requires recovery tables, uniqueness,
checks, expiry index and account `auth_epoch` columns. Configure independent
recovery signing secrets, trusted HTTPS public URL and SMTP; backups and a
real end-to-end email test are mandatory before switching on real account
onboarding. For details, deployment constraints and rollback refusal see
[`stage7-account-recovery.md`](stage7-account-recovery.md).

## Stage 8 read security gate (10 October 2026)

Until a verified tenant mapping and trusted operator issuer are deployed, the
old mobile API can **no longer read customer/bill/payment records** in
production/development merely with `MOBILE_API_TOKEN`. Staging read access
requires an independently signed, request-bound read proof and current database
cross-branch privileges. Production payment writes remain disabled. See
[`stage8-resource-access-and-read-controls.md`](stage8-resource-access-and-read-controls.md)
for the explicit list of changed behavior, secure key requirements, browser
property API changes, manual acceptance criteria and rollback limitations.
Run `python scripts/check_mobile_read_routes.py` in addition to the admin route
checker to reject accidental new unreviewed GETs.

## Stage 9 — reviewed branch mappings (10 October 2026)

Do not treat a successful Alembic migration as permission to enable branch data
access. The new `vending_point_branch_scopes` table starts empty and requires
independent review of each assignment; no guessed mappings may be seeded.
Run `python scripts/check_branch_scope_wiring.py`, the Stage 9 SQLite tests,
and the configured PostgreSQL 16 CI job, then independently verify trusted
operator authentication and SQL-level branch isolation in the deployed app.
A live PostgreSQL run, complete Flask HTTP run and production release approval
have not been completed in this development environment.

### Stage 10 release checks (unverified on live PostgreSQL)

The active Alembic head is `e2c4b861c709`. Before any staff approval workflow,
run the SQL schema preflight, independent Flask HTTP checks, and parallel
PostgreSQL row-lock tests against a disposable database. Configure the exact
`STAGING_ADMIN_ORIGIN` and serve staff APIs via HTTPS with secure cookies.
Preserve original evidence outside Git. Full product login, SMS/mail delivery
and Safaricom transaction authentication are not part of Stage 10 validation.

### Stage 11: executed integration gates (not merely CI configuration)

A passing offline unit suite can still skip PostgreSQL-specific tests. For live
verification, GitHub Actions **must** execute the separate `postgres-ledger` job
with its disposable PostgreSQL 16 service, and the `http-admin-gate` and
`full-app-http` jobs with real Flask dependencies. All three use
`scripts/stage11_ci_gate.py` to reject missing, skipped or failed tests based on
the JUnit case ledger. The SQLite migration smoke and real Flask-Migrate test
are distinct: neither is a substitute for PostgreSQL concurrency and backup
verification. Full procedure: `docs/stage11-integration-verification.md`.

**Do not check off these live gates until job output and successful artifacts
from the user's actual repository are available.**


## Stage 12 provider-notice evidence gate

Run `python scripts/check_stage12_contract.py`, the full eight-revision
SQLite smoke, and the unit suite. In CI, require **non-skipped** PostgreSQL 16
concurrency tests and HTTP mini-app tests before accepting the implementation.
The read-only deployment preflight inspects the two callback-immutability
triggers. Do not set `STAGE12_DARAJA_STATUS_INTAKE_ENABLED=true` until an
independent staging-only HTTPS gateway and signing secret are reviewed.
Provider callback claims remain **untrusted**; live Safaricom sandbox credentials,
merchant entitlements, correlation, request logs, TLS and trusted bank settlement
verification have **not** been executed in the local repair environment.
