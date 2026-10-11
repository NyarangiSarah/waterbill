# Security and ownership review — WaterBill

**Status: Security-sensitive work in progress, not approved for public deployment.**

## Immediate actions for repository owner

1. **Rotate the database password.** The original `config/config.py` contained a hard-coded PostgreSQL URI with an embedded password. Removing it from the current file does **not** remove that secret from the original Git history or past public clones. Assume compromise if the history was published. Use a new database user with least-privilege access and revoke the old password.
2. **Review the original ignored `config/.env`.** A runtime `.env` existed in the submitted ZIP. It was not included in this repair distribution. Rotate any active API, mail, database, M-Pesa or Flask secrets it contained; do not copy it to GitHub or issue attachments.
3. **Do not rely on the temporary shared mobile API token for mobile users.** An untrusted mobile app would expose it. Implement individually authenticated users, roles, tenant/branch data scoping, rate limits and write audit trails before publishing the endpoints.
4. **Verify M-Pesa payment confirmations out of band.** Only a trusted gateway connector should invoke payment creation, after the provider transaction and merchant/paybill have been validated. The current code does not prove the payment was received.
5. **Do not treat an attached customer/meter as applied funds.** Stage 2 has
   added a separate append-only settlement ledger, atomic reversals and
   bill-balance materialization. It is not approved for real funds: it requires
   verified provider events, real PostgreSQL CI, historical data review and
   authenticated individual operators. Production payment writes fail closed.
6. **Review authorization on the administrative web routes.** Session authentication may not imply permission to change another customer's records. Test branch and tenant scoping, CSRF protections, and privilege escalation.
7. **Review dependencies and external assets.** The supplied legacy requirements contained conflicting version generations; the new direct dependency baseline is not a fully resolved lock file. Audit package advisories before production. Review third-party icon, font, image, and template licenses before offering source-code licensing.

## Secrets and historical commits

The repository's existing history has **not** been rebased, synthesized, rewritten or scrubbed. A legitimate security incident response may require coordinating credential rotation and publication controls. Before any further distribution, use a trusted secrets scanner (for example, Gitleaks) against the **entire** original Git history, plus runtime logs and deployment files. Do not publish unredacted scan output; it may reproduce the secret.

The repair package contains source files but **does not include `.git`, credential files, local virtual environments, or caches**. Apply the companion patch against the authentic original repo and independently review the changes before committing them with accurate authorship and date metadata. The old six commits are not 30 commits and nothing here changes that fact.

## Security behaviors introduced here

- Production configuration refuses to start without `SECRET_KEY`, `DB_URL`, and `MOBILE_API_TOKEN` and rejects example placeholder tokens.
- Sensitive legacy API routes fail closed when the shared server token is absent; comparisons are constant time.
- Financial payment deletion returns HTTP 405 to preserve accounting evidence.
- Payment replay is idempotent by the provider transaction ID after the new database migration, and conflicting replays are rejected.
- Decimal parsing rejects NaN, infinity, negative inputs and storage-range overflow.

## Unverified attack surfaces

- Payment-provider callback signature/source verification and reconciliation against actual settled bank/M-Pesa statements.
- Endpoint rate limiting, CSRF on cookie-authenticated forms, token revocation, token rotation, API role scopes, account access isolation.
- File uploads, document rendering, Jinja escaping, stored cross-site scripting, command injection, shell cron jobs and request logging.
- Concurrent DB isolation (PostgreSQL `SELECT FOR UPDATE`), schema migration behavior, deployment credentials, backups and recovery.
- Compromised third-party packages or repository history containing older credentials.

**Never declare this application safe for real payments solely because the unit tests pass.**

## Stage 2 financial safety controls

- New ledger operations explicitly forbid double crediting a carry-forward,
  posting above bill charges, spending payment funds twice, assigning a payment
  to a different meter, or changing a completed payment's status directly.
- Reversals preserve the original applications as historical evidence; each
  counter-entry references an original posting, and a unique payment reversal
  event prevents multiple full reversals.
- The shared-token API **does not prove provider payment authenticity**.
  Production `create_payment`, bill settlement, and payment reversal HTTP
  endpoints are disabled independent of environment feature flags. Staging is
  opt-in only. Real payment processing remains a release blocker.
- Mismatched historic amounts, opening debt and old payment allocations are
  blocked instead of silently altered. Treat these as a reconciliation project
  requiring source-of-funds evidence, not a configuration switch.
- Two skipped local tests specifically require a PostgreSQL database. A CI
  workflow was added to execute them; it has not yet been run in GitHub.

## Stage 3 protection changes and contact

The shared mobile server-token API is now read-only in production across all
legacy mobile blueprints; all non-read-only payment requests require explicit
staging opt-in even when the server token is valid. This temporary rule is
more restrictive than Stage 2 but still does **not** establish per-user
identity, permissions, customer scoping, CSRF defenses or provider trust.

Stage 3 adds a read-only schema/financial consistency audit and rejects manual
reassignment of an existing payment's known meter/customer IDs. It does not
backfill older data, prove an M-Pesa transaction or validate a real deployment.

**User-designated contact for maintenance/security reports:**
kingharryde1@gmail.com (unverified contact, not proof of copyright ownership).
See `MAINTAINERS.md` for provenance and licensing limitations. This address
will be publicly visible if this source is published.

## Stage 4 superseding security gate (10 October 2026)

See [SECURITY_STAGE4.md](SECURITY_STAGE4.md) for the exact staging endpoint
allowlist, separate individual operator authentication, real branch-scoping
limitations, untrusted M-Pesa evidence checks and safe PostgreSQL CI policy.
Staging no longer permits general shared-token mobile writes. Four
PostgreSQL-specific checks were skipped in the Stage 4 local run; the actual
GitHub PostgreSQL workflow must execute before database behavior can be
asserted. **All production money-writing routes still fail closed.**

### Stage 5: additional staging request-binding protections

Staging financial writes now require a short-lived signed request proof in
addition to the individual identity token. Each proof is bound to one payment
resource, exact JSON bytes, endpoint and idempotency key, and redeemed once in
the database. A missing migration or replay-register outage blocks the action.
This does not establish secure identity issuance, branch-based tenant scoping,
a trusted M-Pesa callback or production payment authorization. The new
sandbox status-query adapter never credits funds. See
`docs/stage5-request-auth-and-provider-sandbox.md` before deployment.

## Stage 6 — administrative authorization (10 October 2026)

Stage 6 introduces explicit permission gates and CSRF for browser-based user,
roles, branch and company mutations, blocks mass assignment of user-sensitive
columns, revokes permission flags correctly, and closes unauthenticated account
activation/password-reset vectors. Self-service password recovery now returns
503 until a secure token-based replacement exists. The local audit has not
verified the entire Flask site against a real database or browser. See
[Stage 6 administration security notes](docs/stage6-admin-hardening.md).

Production payment writing is still disabled. Stage 6 does not fix the absence
of an audited operator identity issuer, actual Safaricom verification, reliable
customer resource scoping, or proof of ownership. The contact address in this
repository remains user-designated, not independently verified.

### Stage 7: credential recovery and access limitations

The self-service staff recovery and administrator invitation flow uses HMACed,
30-minute, single-use links, per-address/IP throttling and DB-backed session
revocation. Never put tokens in URL queries, log message bodies or screenshots.
Report a lost key, suspected token leakage or unexpected reset message to the
maintainer address above; rotate credentials via an authorized operator.
Legacy emailed-password flows are intentionally retired. Production payment
writes are still blocked. Full Flask/PostgreSQL/SMTP verification is pending;
see `docs/stage7-account-recovery.md`.


## Stage 12: untrusted Daraja status callbacks (10 October 2026)

Stage 12 records sandbox status queries and callbacks in a quarantined,
replay-protected, immutable event audit. A short-lived ingress HMAC is from a
merchant-controlled proxy, **not** from Safaricom and not evidence that money
settled. The staging endpoint is opt-in and refuses production and plain HTTP.
The audit records cannot mark a bill paid; production payment posting remains
disabled. See `docs/STAGE12_DARAJA_STATUS_QUARANTINE.md` for trust boundaries
and mandatory real PostgreSQL/Flask/HTTPS/Safaricom tests.
