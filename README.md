# WaterBill — water-meter reading, billing and payment management

**Stage 3 status:** Read-only account reconciliation, stronger production write
blocking, manual allocation safeguards, migration graph verification and
expanded PostgreSQL CI tests are included. **Not production-ready.**

[Stage 3 audit and deployment runbook](docs/stage3-audit-runbook.md) ·
[Maintainer contact and provenance notice](MAINTAINERS.md)

**Important:** Stage 2 adds a real payment-to-invoice settlement ledger,
append-only reversals, domain tests, a new migration, and a PostgreSQL CI job.
Production payment-writing endpoints are deliberately **disabled**, because
provider authenticity verification and individual operator authorization have
not been implemented. Do not deploy for real customer funds.

[Stage 2 financial design](docs/settlement-ledger.md) ·
[Deployment verification](docs/deployment-verification.md) ·
[Security review](SECURITY.md)

## Application overview

WaterBill is a Flask/SQLAlchemy application for managing customers, vending points, water-meter accounts, meter readings, customer bills, and payment records. It includes an administrative web interface and legacy `/api/mobile/*` endpoints. The repository is under technical review; it is **not certified production-ready**.

> **Origin and licensing:** The existing Git history, original contributors, and third-party static assets must be verified separately from this AI-assisted repair. This patch does not represent a new history or make ownership claims.

## What this repair does

- Separates exact-decimal billing rules from database I/O and corrects zero readings, manual zero charges, negative consumption, and overflow behavior.
- Serializes meter updates with a row lock on PostgreSQL and keeps recording a reading, creating its bill, and advancing its meter within one transaction.
- Uses randomly suffixed bill references rather than second-resolution timestamps.
- Corrects UUID route IDs, payment enum comparisons, transaction replay handling, customer-to-meter matching, and the pending manual-allocation report.
- Adds a unique transaction ID migration that **refuses to run if duplicate transaction IDs already exist**.
- Removes hard-coded database credentials from current configuration and rejects production start-up when essential secrets are missing.
- Blocks the legacy mobile API when no sufficiently long server-side token is configured. This is **not** a substitute for per-user mobile authentication.
- Disables payment deletion, preserves the original Git objects unchanged, and adds isolated regression tests and CI.

## Developer quick start

Use **Python 3.11** for the dependency baseline (dependency compatibility with other Python versions is unverified):

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell
# .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -r requirements-test.txt
python -m pytest -q tests/unit
```

Create your local `.env` from `.env.example` and replace every placeholder. A generated secret can be obtained using:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Use that command **separately** to generate the `SECRET_KEY` and `MOBILE_API_TOKEN` values; they must be different. Never put a shared service token in a public Android, iOS, or browser bundle. `MOBILE_API_TOKEN` is only for trusted server-to-server callers.

A development database URI is provided for offline experimentation; the current schema and Alembic migrations were designed around PostgreSQL. **Running the full application against SQLite, including schema creation, has not been verified.** To run the actual site, configure a disposable PostgreSQL database and confirm migrations, seed data, and all optional integrations. The Python-only regression suite above needs neither Flask nor PostgreSQL.

Web entry point: `flask --app 'app:create_app' run` (after installing all application dependencies and configuring the database). Do not run it with debug mode on an externally reachable interface.

## Authentication and mobile API

All `views/api2` blueprints (`customers`, `vending_point`, `meter_reading`, `payment`) now require:

```http
Authorization: Bearer <SERVER_ONLY_MOBILE_API_TOKEN>
```

An absent/weak token fails closed. These endpoints include financial writes and personal data; a shared token should be used only on a controlled internal service. **Direct native-mobile use requires a replacement OAuth/JWT identity and role-authorization design with per-customer record scoping**. Changing one header is not equivalent to secure end-user authentication. Existing mobile clients will need integration changes.

A `POST /api/mobile/payments` event is recorded as paid only on the assumption that **your trusted backend has already verified the actual M-Pesa provider event**. This repository does not validate a provider-signed callback; do not expose this method directly to untrusted gateway/client traffic.

When the caller supplies `customer_id`, it must be valid; an explicitly named meter must belong to that customer. Unknown/ambiguous allocations remain pending for manual review. Customer/meter association is **not a ledger allocation**. Stage 2 adds an
explicit bill-level settlement endpoint in staging, backed by immutable journal
entries; see `docs/settlement-ledger.md`. Production financial writes remain
disabled until a verified provider connector exists.

## Database changes

`migrations/versions/c842e29bd1f0_unique_transaction_ids.py` is a new migration. It replaces the original compound uniqueness constraint `(mpesa_transaction_id, status)` with transaction-ID uniqueness regardless of payment status. **Before running**: back up your database; list duplicate IDs; reconcile each conflict with supporting payment-provider evidence; apply migrations to staging; run the database integration suite. The migration aborts rather than deleting duplicate financial records.

```sql
SELECT mpesa_transaction_id, COUNT(*)
FROM payments
WHERE mpesa_transaction_id IS NOT NULL
GROUP BY mpesa_transaction_id
HAVING COUNT(*) > 1;
```

The original baseline migration was present locally but excluded from Git by the old `.gitignore`. The ignore rule is corrected so all migration revisions can be versioned going forward. Do **not** assume the baseline migration matches every already-deployed database; review with the DBA.

## Tests, CI and remaining work

Run `python -m pytest -q tests/unit`. The GitHub Actions workflow executes this suite and syntax-checks the first-party Python files. Tests in `tests/test_*.py` from the original archive are **legacy scripts** that performed DB I/O at import time or imported stale modules. They have been retained for provenance but are excluded from the clean unit suite until reworked as genuine integration tests.

See `docs/architecture.md`, `docs/test-plan.md`, and `SECURITY.md` for known limitations, threats, testing gaps, and deployment checklists. A passing unit suite is **not** a completed deployment test, a security certification, an ownership determination, or evidence of human authorship.

## Stage 2 additional tests and database changes

`migrations/versions/d591e367a442_append_only_settlement_ledger.py` adds
`settlement_entries` and `payment_reversals`, retaining legacy payment rows
and statements. Apply only after a staging migration rehearsal and backups.

```bash
python -m pytest -q tests/unit
python scripts/deploy_preflight.py --mode staging
# After configuring a disposable staging PostgreSQL database:
python scripts/deploy_preflight.py --mode staging --connect
```

A second CI workflow provisions PostgreSQL 16 and runs the row-lock and
migration tests that cannot be validated by SQLite. Do not claim that workflow
has passed until GitHub reports success on the authentic repository.

## Stage 4 — per-operator staging authorization and evidence-based payment review

**Production remains blocked.** Even with `ALLOW_TEST_PAYMENT_INGESTION=true`, a shared
service bearer alone no longer permits any mutable `/api/mobile` operation.

The **only** staging mutation endpoints enabled are payment allocation and
bill-level settlement, and both require a separately signed individual operator
credential plus fresh database verification of granular permissions. Operators
without `all_branches_data` are denied while branch ownership of vending points
and meter accounts remains unmapped; this is deliberate, not a workaround.
`POST /api/mobile/payments` and all new/mutable customer, meter and reversal
endpoints remain disabled.

Read [SECURITY_STAGE4.md](SECURITY_STAGE4.md) before configuring staging. Set
`PROJECT_ENV=staging`, `ALLOW_TEST_PAYMENT_INGESTION=true`, and a strong,
**independent** `OPERATOR_TOKEN_SECRET` in the isolated secret store. Do not
ship that key or the server service bearer in a mobile app. The token issuer is
an internal trust component **not included** here; do not impersonate users by
minting credentials for arbitrary IDs. Live identity-provider sign-in, full
per-record authorization and provider verification are still required.

The read-only command `python scripts/compare_mpesa_evidence.py --help`
performs a data-consistency check on *untrusted* M-Pesa JSON files. Even a
matching comparison is not evidence that Safaricom paid the merchant and cannot
create or complete a payment. Daraja's status query is asynchronous and requires
independent request/callback correlation; it was not connected in this release.

The PostgreSQL GitHub Actions job now refuses test URLs unless they target the
acknowledged disposable loopback `waterbill_test` database and user. A separate
Stage 4 test validates real `SELECT ... FOR UPDATE NOWAIT` and provider-operation
uniqueness under PostgreSQL 16. These checks remain skipped outside a real
PostgreSQL job. Keep the original Git history intact when applying the overlays;
AI-assisted Stage 4 additions do not establish human-authored development history.

### Stage 5 security hardening (10 October 2026)

Staging payment mutations now require an additional **one-time action-bound
proof**; the user ID and proof are validated against current database
permissions and a durable unique redemption record. The new schema requires
Alembic migration `f42a0916d77c`. The sandbox-only Daraja Transaction Status
client can request asynchronous status information but **never posts a payment**.
Existing production financial writes remain disabled. Login redirects and
production cookie settings have been hardened. These changes have no trusted
operator issuance endpoint or live provider certification.

Full operating and safety instructions: [Stage 5 security runbook](docs/stage5-request-auth-and-provider-sandbox.md).
The contact address `kingharryde1@gmail.com` is user-designated for
maintenance, **not** verified copyright ownership. The Stage 1–5 changes
were AI-assisted and require truthful authorship disclosure.

## Stage 6 — administration authorization and CSRF

Stage 6 addresses high-risk browser administration weaknesses. Existing login-only
user, role and privileges routes now require a fresh per-request database-backed
privilege check and same-origin, per-session CSRF header. Unknown profile fields
and permission flags are rejected. Account activation/reset and user creation
are admin-only; the legacy anonymous password-rotation endpoint is disabled.

Review [the Stage 6 security and compatibility runbook](docs/stage6-admin-hardening.md)
before updating deployed clients. Admin jQuery pages receive the CSRF header
through `static/js/admin/csrf.js`; independently authored HTTP clients must be
updated. The running app and real DB/browser pathways still require verification.

```bash
python -m pytest -q tests/unit
python scripts/check_admin_route_guards.py
# With Flask dependencies installed on a CI/dev host:
python -m pip install -r requirements-test.txt -r requirements-http.txt
python -m pytest -q tests/http
```

**This does not authorize production payment posting or establish licensing
eligibility, original human authorship or Git history.**

### Stage 7 security changes (10 October 2026)

Password recovery and invitations now use database-backed, 30-minute, single-use
email links rather than plaintext temporary passwords. A new migration
`7b71c6d8e2f0` adds credential-recovery audit/rate-limit tables and session
revocation epochs; see [the Stage 7 operations guide](docs/stage7-account-recovery.md).
Run the unit tests and the real PostgreSQL/Flask CI jobs before using a staging
instance. This AI-assisted patch does not establish source ownership, license
eligibility, real contributor history, successful SMTP delivery or payment readiness.

### Stage 9 — evidence-backed branch ownership (staging only)

The single-customer mobile GET can now enforce a **database join** to an
independently reviewed branch/vending-point mapping. The new mapping table
starts **empty**; no customer ownership is inferred from addresses, names or
existing records. Branch-restricted list/payment/write APIs remain disabled.
Read [the Stage 9 security and release notes](docs/stage9-reviewed-branch-ownership.md)
for tests, the approval evidence workflow and remaining limitations.

### Stage 10 internal identity and reviewed branch ownership

For isolated staging-only staff read proofs and independently reviewed branch mapping,
see [Stage 10 operator identity and branch review](docs/stage10-operator-identity-and-branch-review.md).
This does not enable production mobile/financial operations; the required
PostgreSQL concurrency and full Flask/SMTP/provider checks remain release gates.
The designated contact is **kingharryde1@gmail.com** (not proof of legal ownership).

## Stage 11: disposable integration checks (not a production sign-off)

The Stage 11 checks apply every shipped migration in an isolated SQLite database and
add fail-closed GitHub CI gates for PostgreSQL 16 and actual Flask HTTP startup.
Run `python scripts/stage11_migration_check.py --sqlite-smoke` followed by
`python -m pytest -q tests/unit`. See
[`docs/stage11-integration-verification.md`](docs/stage11-integration-verification.md)
for the GitHub Actions jobs that **must actually execute** before claiming live
PostgreSQL, Flask or Flask-Migrate verification. Payment-provider integration and
real-database sign-off remain pending; production payment writes remain disabled.

The historical six Git commits have not been rewritten by these repair patches.
Stage 11 includes substantial AI-assisted tests and scripts; licensing submissions
must describe authorship and permission to license accurately. Maintainer contact:
`kingharryde1@gmail.com` (not evidence of ownership).


## Stage 12 — M-Pesa callback quarantine (NOT payment verification)

The codebase now has a **staging-only, disabled-by-default** status inquiry
journal and strict callback replay controls. A returned Daraja query reference
or result code does not settle a bill or authorize any financial posting.
See [Stage 12 integration and rollout limits](docs/STAGE12_DARAJA_STATUS_QUARANTINE.md).
PostgreSQL, HTTPS ingress, Flask HTTP and real Safaricom sandbox execution still
require their own CI/deployment evidence. The application remains production-
locked for financial posting.

## Offline water operations (AI-assisted development increment)

An additional `water_operations` package provides advisory connectivity,
asset-maintenance, outage, lab-quality, receivables, district-metering,
field-service, import and notification planning. Its offline JSON CLI is
`scripts/waterops_cli.py`. This package **does not** authorize database writes,
field commands, payment postings, or actual customer messages. See
[`docs/stage15-operational-expansion.md`](docs/stage15-operational-expansion.md)
for sample input, operational boundaries, tests and explicit AI disclosure.

## AI-assisted operational expansion, round 3

The optional `water_operations` package now includes additional offline
inventory, procurement, meter, leakage, field evidence, finance-oversight,
quality, privacy, and operational-resilience reviews, plus the read-only
`scripts/utility_review_cli.py`. See
[`docs/operational-expansion-round3.md`](docs/operational-expansion-round3.md)
for module boundaries, tests and explicit AI-authorship disclosure. This
addition is **not** a substitute for verified deployment, legal ownership,
30 genuine historical commits or evidence of predominantly human-written code.
