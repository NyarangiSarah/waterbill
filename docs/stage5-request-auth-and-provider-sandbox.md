# Stage 5 — single-use payment authorization and Daraja sandbox status queries

**Status:** partial security hardening, **NOT production-approved**  
**User-designated maintainer contact:** kingharryde1@gmail.com  
**Development provenance:** Stage 5 modifications are AI-assisted; do not represent them as principally human-authored.

## 1. What changed

The original staging payment gate used a service bearer plus a short-lived
operator identity token (`wbop1`). That identity credential identified a user
but could be reused during its lifetime and was not bound to one specific
payment, request body, endpoint or idempotency key. Stage 5 adds a required
**single-use request proof** (`wbpr1`) and a durable redemption register.

A staging financial operation now requires all of the following:

1. A confidential server-to-server `Authorization: Bearer ...` service token.
2. An independently signed short-lived identity token in
   `X-Operator-Authorization: Bearer ...`.
3. A signed companion `X-Operator-Action-Proof` for the exact HTTP `POST`,
   Flask endpoint, payment-ID path, raw JSON request bytes and `Idempotency-Key`.
4. A freshly queried active, verified user with explicit action permissions.
   Existing resource scoping still requires `all_branches_data` because no
   trustworthy customer/vending-point/branch association exists.
5. A successfully committed, unique SHA-256 proof fingerprint in the
   `staging_operator_proof_uses` database table **before** the payment service
   runs. A repeated fingerprint cannot authorize a second operation.

The proof has a maximum 90-second TTL, the identity token has a maximum
five-minute TTL, and both independently expire. The ID token + proof signing
key uses HMAC domain separation. Signatures alone do not prevent replay;
uniqueness is enforced by a database primary key across workers/processes.

**No public issuance endpoint exists.** The `issue_staging_token` and
`issue_action_proof` helpers must be invoked only by a separately authenticated,
reviewed INTERNAL staging issuer. Neither a user-selected ID nor possession
of the legacy shared service token establishes identity. Therefore this work
**does not complete trusted user login or production authorization**.

No payment creation, reversal, status promotion, customer mutation, meter
mutation or vending-point write was enabled. Existing production payment-write
lockout remains fully in force.

## 2. One-time proof processing and failure behavior

Proofs are bound to **exact raw request bytes**, not a canonical JSON document.
The operator and issuing backend must sign the same bytes that will be sent.
Content length is restricted to 1–65536 bytes. No query string is allowed on
staging financial write requests. The settlement endpoint requires a valid
idempotency key, matching the actual ledger's idempotency expectations.

A proof is **consumed before the financial service call**. If the business
operation fails validation or crashes, the proof stays spent. A new, properly
authenticated request needs a new proof; blindly replaying the old request is
rejected with HTTP 409. If the replay database is absent, behind, offline or
rejects inserts for reasons other than duplication, no payment service runs.

Only the proof's SHA-256 fingerprint and the actual user ID, action and
consumption time are stored: no raw bearer credentials, payment amounts or
customer phone numbers are placed in the redemption table. The migration
refuses destructive rollback once authorization events have been recorded.

## 3. Database migration and test plan

Current Alembic head: `f42a0916d77c`, following `d591e367a442`.

A trusted operator must back up the staging database and inspect the revision
graph before applying the new migration. Never run against production or
customer data for a test rehearsal.

```powershell
py -3.11 -m pip install -r requirements-test.txt
py -3.11 -m pytest -q tests/unit
py -3.11 scripts/verify_revision_chain.py
```

The `postgres-verification.yml` workflow provisions a **disposable PostgreSQL
16 service** and runs PostgreSQL-only migration, row-lock, proof uniqueness,
read-only auditing and concurrency checks. Locally, SQLite validates migration
DDL and tests real unique-index inserts; it cannot establish PostgreSQL's
row-lock/transaction behavior. An actual GitHub Actions run is still required.

The existing browser login was also hardened: it now checks the password
before exposing the account's reset status, rejects third-party login redirect
URLs and applies Secure, HttpOnly and SameSite session-cookie protections in
production. This is **not** a verified financial identity issuer.

## 4. Daraja Transaction Status sandbox adapter

`modules/payment/daraja_status_sandbox.py` contains a read-only-by-design,
**sandbox-only** transport for the official asynchronous Transaction Status
endpoint. It obtains a Daraja OAuth access token and sends a
`TransactionStatusQuery` using an encrypted initiator credential. Network
requests use timeouts, TLS HTTPS endpoints fixed to `sandbox.safaricom.co.ke`
and disabled redirect-following. Result and timeout URLs must be public HTTPS
names. A fake injectable transport makes request-shape, failure and anti-leak
behavior testable without live credentials.

**Important:** the immediate HTTP success result means only that Safaricom
accepted a query for asynchronous processing. `payment_verified` and
`financial_posting_permitted` are always **False**. No payment record or bill
is created or changed and the adapter has no access to the settlement service.

This module **does not** authenticate later provider callbacks, persist query
correlation IDs, verify bank settlement, securely expose a callback receiver,
handle refund evidence or constitute independent financial verification.
Those features require actual Safaricom sandbox credentials and documented
provider/business controls. Do not put API keys or initiator passwords in Git.

Official developer reference:
https://developer.safaricom.co.ke/apis/TransactionStatus

## 5. Required next work and licensing limitations

- Run CI on an authorized GitHub repository and collect actual PostgreSQL 16
  logs. Do not claim its skipped checks passed locally.
- Stand up a trusted per-operator issuer/SSO with MFA, issuance audit,
  revocation and branch-to-customer/vending-point ownership verification.
- Provision authorized Safaricom sandbox credentials; persist requests, verify
  callback origin, correlate async results and reconcile merchant settlement.
- Run actual Flask HTTP integration tests and deployment/restore rehearsals.
- Scan the entire real Git history for historical secrets; rotate exposed keys.
- Confirm ownership and licensing authority for every contributor and
  third-party component. Restore only real history, and disclose AI assistance.

The original repository contains six genuine commits. No staged patch is a
replacement for 30+ historical commits or for evidence that most of the
submitted first-party source was written by people. Email addresses alone
never prove ownership or authorize retrospective commit re-attribution.
