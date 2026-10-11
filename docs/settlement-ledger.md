# Settlement ledger — Stage 2 (financial architecture)

**Status:** Tested on isolated SQLAlchemy/SQLite; PostgreSQL CI job supplied but
not executed in the source ZIP. No live M-Pesa provider verification. Do not
process customer funds with this implementation until all deployment gates pass.

## Financial invariants

- Money is parsed as exact decimal strings, never JSON floats; settlement entry
  amounts are `NUMERIC(10,2)` and must contain whole cents.
- A `Payment` is only **associated** with a customer/meter at intake. Its
  `allocation_status` does **not** mean it has paid an invoice. A
  `SettlementEntry(entry_type='apply')` is needed to pay a bill.
- Only a `COMPLETED` payment associated with the same customer and meter as a
  target bill can be credited. One payment may be split among several bills;
  the net of all credited entries never exceeds its received amount.
- Each bill's **water_charges** are new collectible charges for that period.
  `amount_brought_forward` repeats the earlier balance on the **issued
  statement**; it is *not* collectible again as new bill debt. Direct bill
  credits are capped at `water_charges`, not `total_amount`.
- `Bill.amount_paid` is the net ledger credit against that bill's new charges.
  `Bill.outstanding_due` is the **current rolling account balance** as of the
  last reconciled operation. Issued `Bill.total_amount` and
  `Bill.amount_brought_forward` are historical snapshots and never rewritten.
  A payment on a prior bill propagates to all subsequent outstanding balances.
- Applications and reversals are **append-only journal records**. Each reversal
  links to exactly one original application. A separate `PaymentReversal` event
  documents who initiated the full reversal and the supplied reason. Status
  changes and invoice materialized balances commit in the same transaction.
- Mutation order is **meter row, payment row, chronological bill rows** with
  `FOR UPDATE` on PostgreSQL. This serializes concurrent payments and meter
  readings for the same account. Unique idempotency keys and reversal links are
  enforced by the database, not merely by Python checks.
- The API uses `Idempotency-Key` (12–80 safe characters). A retry with the same
  payment, bill, amount and server identity returns the existing entry without
  posting twice. Reuse for another request fails.

## Transaction examples

| Stage | Jan new charge | Feb new charge | Jan paid | Feb paid | Current Feb balance |
|---|---:|---:|---:|---:|---:|
| After February billing | 80.00 | 30.00 | 0.00 | 0.00 | 110.00 |
| Pay January 10.25 | 80.00 | 30.00 | 10.25 | 0.00 | 99.75 |
| Pay remaining January 69.75 | 80.00 | 30.00 | 80.00 | 0.00 | 30.00 |
| Pay February 30.00 | 80.00 | 30.00 | 80.00 | 30.00 | 0.00 |
| Reverse these payments | 80.00 | 30.00 | 0.00 | 0.00 | 110.00 |

**Invoice snapshots remain as originally issued.** In this example the
February statement still shows brought-forward `80.00` and original total
`110.00`; the current balance field changes as later cash movements occur.
Before deploying, review account statements and communications to ensure this
semantic difference is plainly labelled in the UI.

## HTTP routes (internal token, staging-only financial writes)

All existing `/api/mobile/` routes still require the server-side bearer token.
The following money-writing endpoints are **hard-disabled in production** until
a verified provider adapter and per-operator RBAC are built; staging requires
`ALLOW_TEST_PAYMENT_INGESTION=true` (default false):

- `POST /api/mobile/payments` — **test/staging** record of an assumed verified
  transaction. The code itself does not confirm incoming M-Pesa notices.
- `POST /api/mobile/payments/<id>/settlements` with
  `Idempotency-Key: waterbill-2026-001` and JSON
  `{ "bill_id": "UUID", "amount": "10.25" }`. This is the only API that
  applies funds to a specific bill; `bill_id` is rejected at payment intake.
- `POST /api/mobile/payments/<id>/reverse` with a **different** idempotency
  key and `{ "reason": "Provider reversal transaction independently verified" }`.
  This is a full-payment reversal, not a discretionary write-off.
- `GET /api/mobile/payments/<id>/settlements` returns the append-only journal.

Do not send `actor_id` in a mobile client payload. Under the legacy shared token
all writes use the internal service identifier, **not an authenticated human**;
individual operator traceability remains a required follow-up.

Direct status PATCH/PUT can close a pending record as failed/cancelled but cannot
turn it into `COMPLETED` or reverse a completed payment; the latter must use
the journal path. Direct payment DELETE remains disabled.

## Legacy data is intentionally not rewritten

Existing records may already have received payments outside this journal.
Every new settlement checks that the complete billing history for the meter
agrees with the append-only ledger: no unexplained `Bill.amount_paid`, no
inconsistent rolled balances, no unreferenced opening balance, and no older
`payment_allocations` or `payments.bill_id` links. Any mismatch yields a
**conflict** and rolls the transaction back. This is intentional, not a bug to
bypass. Do not insert synthetic payments or fabricated reconciliation evidence
to make a real account pass.

For an existing live deployment: export source and provider settlement history;
reconcile original bank/provider transaction identifiers; quantify opening
balances and disputed invoices; preserve evidence and reviewer sign-off; then
write a separately tested data conversion with audit metadata. This stage does
not undertake that conversion.

## Remaining implementation/deployment gaps

- Independently verified provider confirmations and reversal notices (including
  merchant/paybill, provider transaction lookup and authenticated callbacks).
- Transactional outbox or provider message retry mechanism; webhook processing
  concurrency, rate limiting, and operational monitoring.
- Authenticated individual operators, branch/tenant permissions, and audit
  actor identity replacing the shared service token.
- Real PostgreSQL CI must run, including concurrent transaction tests, full
  Alembic baseline upgrade and rollback/restore rehearsal against staging data.
- Opening balances, legacy allocations, account transfers, adjustments,
  refunds to a different channel, write-offs and dispute workflows.
- UI semantics: distinguish original issued statements from live account
  balances; do not render stale invoice totals as live collection amounts.
- Signed/reconciled provider statements and accounting finance approval.


**Stage 5 clarification:** The legacy internal bearer token alone cannot
authorize even staging settlement or allocation. In addition to individual
operator permissions, callers need an exact request-bound action proof and
its unique committed redemption. See
`docs/stage5-request-auth-and-provider-sandbox.md`. Production remains blocked.
