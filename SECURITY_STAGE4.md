# WaterBill Stage 4 — staging release security boundary

> **SUPERSEDED BY STAGE 5:** The controls below remain necessary but are no longer
> sufficient for a staging payment write. Stage 5 additionally requires a
> single-use request-bound proof and a migrated replay table. Read
> `docs/stage5-request-auth-and-provider-sandbox.md` first.


**Status:** NOT production ready. No payment receipt was verified against a live provider.

## Exact staging mutation policy

Requests to `/api/mobile/*` require the existing confidential `Authorization: Bearer <server token>` header. The shared token must **never be embedded in a mobile app**. GET/HEAD/OPTIONS remain service-protected legacy endpoints; their read access and customer-data minimization still need a full review.

Every *financial write* also requires `X-Operator-Authorization: Bearer <short-lived-operator-token>`. That token has a separate server-only key (`OPERATOR_TOKEN_SECRET`), expiry no greater than five minutes, a fixed purpose and a unique random nonce. The authorizing server looks up the **current database user** on every write. The claimed user must be verified, active and past forced password reset. No permission or role declared in a token is accepted.

Only these staging actions are allowed (with `PROJECT_ENV=staging` and `ALLOW_TEST_PAYMENT_INGESTION=true`):

| Endpoint | Verified permission flags |
| --- | --- |
| `POST /api/mobile/payments/<payment_id>/allocate` | `accounts_module`, `create_allocations`, `all_branches_data` |
| `POST /api/mobile/payments/<payment_id>/settlements` | `accounts_module`, `pay_allocations`, `all_branches_data` |

All other mobile writes, including **create-payment**, **manual status changes**, **reversals**, **customer changes** and **meter readings**, remain disabled. All mobile writes remain disabled in production regardless of flags or token validity. Direct internal service calls must not be exposed through other public API routes.

The `all_branches_data` requirement is temporary and intentionally restrictive: the current data model does not establish an auditable link from an operator's branch to a water customer's vending point or meter. **Do not** silently treat vending points as branches. The next data-model migration must add reviewed tenant ownership, with foreign keys and tests for cross-tenant reads and writes, before branch-specific operators may post funds.

### Token issuance

`modules/utils/operator_policy.py` provides a signed credential codec for an **independently authenticated, internal staging issuer**, not an HTTP login route. No minting endpoint is shipped. The issuer must authenticate the person via a trusted mechanism, decide it is appropriate to issue a token, record audit events and keep `OPERATOR_TOKEN_SECRET` in a secret manager. Calling `issue_staging_token()` with an arbitrary ID is not user authentication. The key must be long, independent of the Flask session secret and legacy service token, and rotated on exposure. Tokens are signed but **not encrypted**; they carry only an operator ID and timing/nonce claims. Do not log credentials, untrusted receipt bodies, or customer phone numbers.

The initial approach is for isolated test infrastructure only; production needs a separately reviewed identity provider/token issuance flow, CSRF/replay monitoring, rate limiting, separate per-operation permissions, resource-level authorization, and an operator audit trail. Production remains fail-closed.

## Safaricom Daraja limitations

The official Transaction Status API is **asynchronous** and requires a merchant-initiated request, an authenticated result callback, and appropriate correlation; a C2B confirmation callback cannot itself establish receipt authenticity. See [Daraja Transaction Status](https://developer.safaricom.co.ke/apis/TransactionStatus) and [C2B](https://developer.safaricom.co.ke/apis/CustomerToBusiness).

`modules/payment/provider_evidence.py` validates **untrusted** notices and compares provider-claimed properties—receipt, amount, business shortcode, phone and account reference—without inserting or completing payments. Even a perfect match has `financial_posting_permitted=False`. `scripts/compare_mpesa_evidence.py` compares two untrusted local JSON files and emits only coarse mismatch codes. **It does not authenticate Safaricom, prove a bank deposit, issue a refund, settle a bill or accept a production webhook.** Do not interpret it as a verified payment ingestion pipeline.

Before any live M-Pesa integration: secure the Daraja app and API credentials, configure authenticated merchant-originated Transaction Status queries, store correlation IDs and callback state, prevent replay, validate actual provider amount/reference/shortcode and settlement account, confirm bank/provider ledger batches, handle cancellation/reversal disputes, and demonstrate sandbox and production approval from Safaricom. Do not mark a payment completed merely because a callback claims success.

## PostgreSQL integration gate

`.github/workflows/postgres-verification.yml` provisions **a disposable PostgreSQL 16 service** on GitHub Actions and runs the real SQLAlchemy/alembic/concurrency tests. Before any DDL, `scripts/postgres_test_safety.py` enforces: local loopback host, port 5432, database `waterbill_test`, user `waterbill_test`, no query-string overrides, and explicit disposable-DB acknowledgement. The tests create random temporary schemas and attempt cleanup; they are **not** safe against a privileged connection redirected to a customer database. Never reuse the CI user's credentials in a production system.

A real local PostgreSQL server was not available in the Stage 4 preparation environment. New Postgres tests were **skipped locally**. A CI workflow definition is not evidence that the GitHub workflow has run: upload the overlay and collect a real green workflow execution, then run against a disposable copy of the actual migration baseline with a confirmed backup/restore rehearsal.

## Deployment checklist

- [ ] Rotate all secrets exposed by earlier Git commits and scan **all Git history** for credentials.
- [ ] Apply the Stage 4 cumulative overlay onto the *original* Git repository, preserving commits; review diff.
- [ ] Run Python 3.11 core tests and GitHub PostgreSQL 16 workflow; attach truthful logs.
- [ ] Run full Flask application / per-route HTTP integration tests with real auth and SQLAlchemy against staging.
- [ ] Test rejected requests from revoked, wrong-branch, low-privilege and expired operators.
- [ ] Review money-flow external provider adapter and authenticate all asynchronous callbacks.
- [ ] Verify issued invoices, older balances, data migration and reconciliation using a backed-up sample DB.
- [ ] Validate privacy controls, server error logging, HTTPS, rate limits, CSRF, immutable operator audit trail, secrets rotation and database least privilege.
- [ ] Collect contributor licensing authority, predominant human-authorship evidence and genuine Git development history before licensing review.

**Maintainer contact (user-designated, not copyright proof):** kingharryde1@gmail.com
