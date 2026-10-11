# Stage 10 — internal identity-bound read grants and independently reviewed branch ownership

**Status:** Local unit and isolated SQLite transactional tests available; **staging only**. Production mobile reads and payment writes remain closed. **No Safaricom verification or production approval is represented.**

**User-designated maintainer:** kingharryde1@gmail.com. This address identifies a contact, not the owner of historical authorship or commercial licensing rights.

## What is now implemented

1. A short-lived **staff-login-bound** proof issuer under `POST /api/internal/staging/read-grants` for the existing allowlisted mobile **GET** endpoints. It derives its subject from the Flask-Login user loaded from the current database. Issuance is permitted only within **180 seconds of an actual password login** and requires the same account's unchanged `auth_epoch`, current active/verified status and existing read privileges. There is no route to submit an arbitrary subject, mint financial-write operator credentials or produce M-Pesa receipts.
2. Only on an isolated environment with `PROJECT_ENV=staging`, exact `STAGING_ADMIN_ORIGIN=https://...` and independent `MOBILE_READ_TOKEN_SECRET`, routes require HTTPS, same-origin `Origin`, CSRF header, JSON and an authenticated server session. In staging, session cookies are marked `Secure`. A proof has a **60-second TTL**, is bound to the exact destination endpoint, path and query and still requires the separate confidential server bearer at the protected mobile service. It must never be put into a public mobile app.
3. Every successful issuance inserts a durable row into `staging_read_grant_issues` *before* the proof leaves the server. The row stores only a SHA-256 digest of the proof and read destination, staff ID, session revocation epoch and expiry. Rate limit: **12 grants per staff member per rolling five-minute window**, protected by a fresh PostgreSQL user-row lock in the real HTTP adapter. Failure to commit the audit row means the proof is **not returned**.
4. Branch ownership review uses `POST /api/internal/staging/branch-reviews` (propose) and `/branch-reviews/<id>/{approve,reject,revoke}`. An authenticated administrator with `admin_page`, `branches_clusters`, `system_privileges`, `all_branches_data` submits a vending-point ID, target branch ID and canonical SHA-256 evidence digest; **only** an independently logged-in second administrator with `admin_page`, `update_permissions`, `system_privileges`, `all_branches_data` can approve or reject. The proposer cannot approve their own request.
5. Approval atomically creates the Stage 9 reviewed scope with the reviewers' authenticated DB identities and a durable audit event. An audit history records submission, decision and revocation, and cross-branch reads retain their existing SQL-level join protection. The original invoice/payment records are untouched. No current branch ownership is automatically assigned by migration or inferred from address fields. Revocation is fail-closed; scope reassignment remains explicitly unsupported.
6. Alembic revision `e2c4b861c709` installs empty review, event and proof-issuance audit tables, referential/check constraints and a partial unique index allowing only one pending review per vending point.

## Operation and identity constraints

- Require real credentials verified through the *existing* staff login. A person with a valid session must have freshly reauthenticated before requesting a proof. A signed session value alone is not a permission; every request reloads current staff permissions, verification state and account epoch.
- Keep CSRF secret in the authenticated browser session and pass it via `X-CSRF-Token`. Do not export it into a public client. The origin is **fixed by operator configuration**, not the `Host` or proxy's `X-Forwarded-Host` header.
- The secure endpoint is internal-only. Never publish browser proof endpoints to untrusted networks without an independently audited gateway, TLS and access policy. A successful staging request is **not** the same as completed end-to-end user, audit and infrastructure verification.
- Evidence is not in Git. Obtain genuine dated proof of vending-point jurisdiction, keep it securely outside the repository, compute SHA-256, and have an **actual independent person** review it before approving. The database can prove different authenticated user IDs, **not** that independent humans investigated the evidence.
- If an approved record is revoked, the original Stage 9 row remains for traceability and cannot be silently replaced. An authorized migration/reassignment procedure, with retention policy and independent review, is future work. If a proposal becomes stale, another authorized reviewer can reject it to free the unique pending slot.
- Configure `PROJECT_ENV`, `STAGING_ADMIN_ORIGIN` and separate signing/service secrets via a secret manager. If any piece is missing or origin/proxy TLS is misconfigured, issuance and mapping writes fail closed. Staging DB should be **disposable PostgreSQL**, with migration backup and restore rehearsals before touching non-test data.

## Verification commands

```bash
python -m pytest -q tests/unit
python scripts/check_stage10_routes.py
python scripts/verify_revision_chain.py
python scripts/deploy_preflight.py --mode staging
# GitHub CI installs Flask/Flask-Login to exercise the actual mini-app adapter:
python -m pytest -q tests/http/test_stage10_internal_review_issuer.py
# PostgreSQL CI requires an isolated disposable 16 server and test URL:
python -m pytest -q tests/unit/test_postgres_scope_review_stage10.py
```

The SQLite tests verify constraints, transactional rollback, revocation, applicant independence, grant hashing and rate limits. They do **not** demonstrate PostgreSQL row-lock behavior. The Flask tests require Flask installed and do not replace full WaterBill application deployment testing; the PostgreSQL tests remain unexecuted locally where the server is absent.

## Never infer licensing eligibility from technical tests

Current archive starts with **six verified authentic Git commits**. Stage 10 code and tests were developed with substantial **AI assistance**. All edits must be truthfully attributed if committed. A maintainer email by itself is not legal IP proof, and there is no basis to claim the new code is primarily human-written. Eligibility for the 30+ commit / 30,000+ owned-line licensing program requires independent evidence and cannot be created by rewriting history, padding files or relabeling AI work.
