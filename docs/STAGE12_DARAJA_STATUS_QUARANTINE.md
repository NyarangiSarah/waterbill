# Stage 12 — Safaricom sandbox status callback quarantine

**STATUS: local implementation tested; real Safaricom sandbox, PostgreSQL 16,
HTTPS ingress and full Flask integration still require external execution.**

**Design boundary:** the Daraja Transaction Status request is asynchronous.
The immediate `ResponseCode: "0"` means Safaricom accepted the *query*, not
that a customer paid WaterBill. An eventual callback is not a signed receipt
or an independently reconciled bank statement. **Neither the acknowledgment
nor a callback may change `payments`, `settlement_entries` or bills.**

Official API reference: <https://developer.safaricom.co.ke/apis/TransactionStatus>.

## Components and data flow

1. `modules/payment/sandbox_status_workflow.py` uses the existing sandbox-only
   `request_status`, then durably stores its **unverified** conversation IDs and
   hashed receipt via `status_quarantine.register_ack`. If the DB write fails,
   the caller receives an error; a callback arriving before this write is
   rejected and must be investigated manually, **not credited automatically**.
2. `daraja_status_queries` records both correlation IDs, merchant shortcode,
   receipt SHA-256, creation/expiry timestamps and review state. Correlation
   IDs are unique at the database level. There is no automatic ownership
   backfill, bank posting, refund, status promotion or provider verification.
3. A merchant-controlled HTTPS ingress gateway may forward responses with a
   short-lived HMAC over the exact request bytes, timestamp and callback kind.
   Only staging, only with the feature switch explicitly enabled. **This HMAC
   authenticates the merchant's gateway, NOT Safaricom.** No direct public
   route should be enabled without an independently secured gateway and abuse
   controls. The same key must not be used for a mobile API, session, recovery
   or operator credential.
4. `status_quarantine.record_untrusted_callback` validates *both* conversation
   IDs and the receipt hash against the pending query. It rejects unknown,
   conflicting identifiers, malformed JSON, invalid timestamps, late callbacks
   and oversize bodies. Identical JSON replays dedupe. Differing callbacks for
   one query are stored as `conflicted` for manual review. Four audit events
   maximum per query. We do not persist raw JSON or customer phone numbers.
5. `daraja_status_events` has a strict DB check requiring `untrusted`, a
   unique callback digest, FK to its originating query, and SQLite/PostgreSQL
   triggers rejecting UPDATE/DELETE. A migration downgrade refuses to discard
   audit records. The query state itself is mutable; the event rows are not.

## Local, no real money

```sh
python scripts/verify_revision_chain.py
python scripts/stage11_migration_check.py --sqlite-smoke
python scripts/check_stage12_contract.py
python -m pytest -q tests/unit
```

The above runs do **not** test PostgreSQL locking, a live HTTP gateway, TLS
termination, Safaricom connectivity, sandbox merchant privileges, or payment
settlement. CI job `postgres-ledger` runs the disposable PostgreSQL 16 tests,
including concurrent duplicate delivery and DB immutability. The separate
HTTP job tests the actual Flask staging endpoint and rejects skipped tests.

## Configurations (staging only)

- `PROJECT_ENV=staging`; ensure staging is physically/logically isolated from
  customer and production data.
- `STAGE12_DARAJA_STATUS_INTAKE_ENABLED=true` (default false).
- `STAGE12_DARAJA_INGRESS_SECRET`: independent random ASCII key, at least 48
  chars and sufficiently diverse. Keep in a secret manager; NEVER paste it
  into an issue, ZIP, Git history, screenshot or developer chat.
- Set up a trusted reverse proxy enforcing HTTPS and controlled forwarding.
  Do **not** trust an arbitrary client-supplied `X-Forwarded-Proto` header.
- The internal route is `POST /internal/staging/daraja/status/result` or
  `/timeout`, accepting JSON up to 16 KiB; the own-gateway headers are
  `X-WaterBill-Status-Timestamp` and `X-WaterBill-Status-Signature`.
- Keep all production financial-write endpoints disabled. A status event with
  `ResultCode: 0` is **still** an unverified observation, not a settled bill.

## External acceptance evidence required

- GitHub CI run URLs showing all PostgreSQL and HTTP jobs green with zero
  skipped tests; preserve test ledgers/logs and ensure no real customer data.
- Review the staging gateway's actual TLS, DNS, ingress key distribution,
  rate limiting, log redaction and request-size protections.
- Using **your own** Daraja developer sandbox account, run a test status query
  with sandbox credentials and an assigned test shortcode, and demonstrate a
  known test event through the ingress. Do not provide live credentials here.
  Save only sanitized request IDs, timestamps and status codes.
- Confirm a real **operator-authorized** business settlement reconciliation
  against independent provider records before any production payment postings
  could be considered. This feature does not implement that integration.
- Confirm ownership/IP rights and disclose the extent of AI-assisted
  implementation accurately. The maintainer address in `MAINTAINERS.md` is
  for contact and is not evidence of licensing rights.

**Current release decision: NOT production-ready; NOT licensing-ready.**
