# Stage 7 — credential recovery, invitations and session revocation

**10 October 2026 · AI-assisted repair · not yet production-approved**

Contact designated by the project submitter: **kingharryde1@gmail.com** (not proof of IP ownership). Existing Git authors and dates were not changed.

## What is implemented

- **No emailed passwords.** Staff/client registration creates an unguessable provisional password hash, then attempts to send a single-use *invitation* URL. Administrative resets do **not** mail or reveal the original or a replacement password. The generic mail helper rejects credential-bearing arguments and no longer prints email bodies or secrets. The Marshmallow user/client serializers explicitly exclude password hashes.
- **One-time credential proof.** A URL contains 32 random bytes encoded as a URL-safe token. The database stores only a purpose-separated HMAC-SHA256 digest of the token and a digest of the current credential hash. Password changes invalidate earlier links; redeeming one token consumes all outstanding tokens for that subject within the same transaction. Accepted purposes are `invite` and `reset` for staff or clients, not a generic admin grant.
- **Expiry and rate limits.** Links expire after **30 minutes**. Persistent SQL counters limit request attempts per normalized email (3/hour) and observed source IP (10/hour). Unknown and known staff email addresses get the same HTTP success message when the subsystem is operational. This is not a guarantee of identical response timing. Buckets store HMACed keys, not raw email/IP. Reverse proxies must pass a reliable client address through trusted configuration; never accept an untrusted X-Forwarded-For header.
- **Atomic redemption.** The server locks the subject account (PostgreSQL `SELECT ... FOR UPDATE`), then uses a conditional SQL `UPDATE ... RETURNING` to claim the token before replacing the hashed password, clearing the reset flag, bumping `auth_epoch` and committing. Any exception rolls back both token and credential changes. The old Flask login session loader checks `auth_epoch`, account active/verified state and reset status from the live database, invalidating earlier sessions. Administrators initiating a reset force session revocation immediately; self-service reset revokes when the password is actually changed.
- **Private browser link.** The token is delivered after the URL **fragment** (`#token=`) rather than a query parameter. Fragments are not sent in HTTP GET requests or ordinary reverse-proxy access logs. A nonce-restricted, self-contained page copies it into a POST form and removes it from browser history. The page has no external resources, disables caching and referrers, and uses a strict CSP. Mail clients and browser extensions may still access visible URLs; keep links confidential.
- **Fail-closed.** No recovery feature can modify an account if the signing key, trusted public URL, mail server, schema or database is missing/unavailable. If email delivery reports failure, the token is revoked, though a registration record may already exist. Historical email+temporary-password verification endpoints now return HTTP 410. The old `/auth/reset` form redirects to the recovery request; legacy invitation links require reissue. Client registration is restricted to a current authorized administrator, and public staff recovery only applies to currently active, verified staff accounts.

## Required deployment settings

- Migrate staging schema **after a verified backup/restore rehearsal** from `f42a0916d77c` to the new single Alembic head **`7b71c6d8e2f0`**; never run migrations against customer data just for this validation.
- Create a cryptographically random, independent `PASSWORD_RECOVERY_KEY` at least 40 characters long. Do **not** reuse the Flask `SECRET_KEY`, shared mobile API token, or staging operator signer. Keep it out of Git and log files. Rotate it only with a plan: rotation invalidates all outstanding links.
- Set `PASSWORD_RECOVERY_BASE_URL=https://<approved-domain>` for production; no path, query, user-info or fragment is allowed. Development may use only `http://localhost` or `http://127.0.0.1` as an HTTP base. This prevents Host-header injection into reset URLs.
- Configure `MAIL_SERVER`, `MAIL_DEFAULT_SENDER` and authenticated TLS SMTP settings. Test sender reputation/delivery with designated test accounts. Never put mail credentials in the repository. Check the trusted reverse proxy, its access-log redaction and its accurate client-IP configuration.
- Confirm `users` and `clients` each have the new `auth_epoch` column, `account_recovery_tokens` has its checks and subject index, and `account_recovery_limits` has an enforced unique primary key. Migration downgrade is **blocked** if any recovery records or session epoch changes exist.
- Stage 7 migration requires both legacy parent tables (`users` and `clients`) to exist. Live deployment may have schema drift: perform read-only inspection before applying anything.

## Run and verify

```bash
python -m pip install -r requirements-test.txt
python -m pytest -q tests/unit
python scripts/check_admin_route_guards.py
python scripts/verify_revision_chain.py
python scripts/deploy_preflight.py --mode staging
# On approved CI, also run the actual Flask HTTP suite and PostgreSQL 16 job.
```

The new `tests/unit/test_recovery_migration_stage7.py` executes the real Alembic upgrade and downgrade checks on disposable SQLite, alongside cryptographic and SQL transaction tests. The PostgreSQL CI regression adds cross-connection token redemption and shared rate-limit contention. Local SQLite success **cannot establish PostgreSQL concurrency, actual email delivery or full Flask app behavior**.

### Retention

`account_recovery_tokens` and `account_recovery_limits` are operational security metadata, not financial ledgers. The bounded housekeeping script prints counts by default; deleting events older than 90 days requires PostgreSQL, `--apply` and a separate exact confirmation. It forbids production writes from the script: production retention requires an approved, separately reviewed database-operator procedure. Only expired token metadata and stale rate-limit windows are eligible for deletion. No payment entries are altered.

## Remaining release blockers

1. The full Flask application still needs integration smoke tests with an actual test SMTP recipient, verified admin, public recovery account and approved PostgreSQL 16 instance. Unit and source-contract checks do not substitute for this. CI workflow definitions themselves have not been executed from this session.
2. Verify account/session behavior across multiple workers, clock drift, reverse-proxy IP handling, bounced or delayed emails, stale recovery links and manual administrator resets; monitor for malicious reset-request floods.
3. Build branch-scoped authorization for customer/billing endpoints, trusted staging identity issuance, real payment-provider origin verification, callback correlation, account settlement and restore drills. **Production money-writing operations stay blocked.**
4. Obtain documented code/licensing ownership, contributor permissions, and truthful human-vs-AI development provenance. Six original Git commits do not meet the licensing request's 30-commit threshold, and source-size eligibility remains unverified. Do not fabricate activity, authors, PRs or historical timelines.

## Breaking changes

- Old temporary-password emails and `/auth/register/verify`, `/auth/reset/verify` credential submissions are retired. Administrators must reissue invitation or reset links after configuring recovery.
- Pre-Stage-7 browser sessions are forced to sign in again because `auth_epoch` is absent from old sessions.
- Public client sign-up is disabled until identity and abuse controls are independently reviewed; current administrators can create accounts.
- When email/recovery infrastructure is unavailable, registrations may leave locked, unverified records and must be retried after remediation. Never reactivate by emailing passwords.
