# Stage 3 — read-only reconciliation and controlled database rehearsal

## Release status

**NOT production-ready.** No live PostgreSQL or M-Pesa credentials were used
for the offline Stage 3 test run. The GitHub Actions PostgreSQL job is defined,
but must be run against your real GitHub repository before any claim of a
successful PostgreSQL deployment. Production legacy mobile writes stay blocked
pending individually authenticated operators, tenant-scoped RBAC, a provider-
verified payment intake, and external financial evidence.

## What changed

- The API now rejects **all** legacy mobile mutations in production; this
  includes customer, vending-point, meter-reading, payment allocation and
  status-changing requests. Read-only methods still require the temporary
  server-only bearer token. In development/staging, **all** legacy payment
  mutations (not just creation, settlement or reversal) require the explicit
  test opt-in flag. This gate is not a complete authorization system; admin
  web routes and customer-level access still require separate review.
- Manual allocation now requires both a valid customer and matching meter.
  Previously established customer/meter associations cannot be reassigned
  merely by supplying new IDs in a request.
- `scripts/deploy_preflight.py` checks schema columns, index/unique/FK/check
  constraints, current Alembic head and a handful of cross-record invariants
  using a server-enforced read-only PostgreSQL transaction.
- `scripts/audit_meter.py` performs an independent, no-write **per-meter**
  reconciliation, returning aggregates and structured issue codes without
  printing account IDs, customer identities, numbers or credentials. The
  accounting checker refuses to infer missing historical balances.
- A new Python-only revision-chain test catches missing/disconnected Alembic
  revisions. The PostgreSQL CI job provisions PostgreSQL 16 and tests real
  migration constraints, concurrent writes and read-only enforcement.

## Local checks (do not require a DB)

With Python 3.11 and dependencies from `requirements-test.txt`:

```bash
python scripts/verify_revision_chain.py
python -m pytest -q tests/unit
python scripts/deploy_preflight.py --mode staging
```

The final preflight command requires valid `DB_URL`/`DATABASE_URL`,
`SECRET_KEY` and `MOBILE_API_TOKEN`, and is **configuration-only** unless
`--connect` is passed. Both secrets must be strong and different. If the two
DB environment variables are both set they must agree. Do not print or commit
these values. The full web application requires separate application
requirements and a live database startup test.

## Authorized staging PostgreSQL rehearsal

1. Provision an empty PostgreSQL 16 **disposable staging database**, isolated
   from any real customer data. Ensure migrations are appropriate for its
   baseline (the old baseline may differ from an actual deployed schema).
2. Use a temporary read-only database role for inspection and supply its
   connection URL through secret management as `DB_URL` or `DATABASE_URL`.
   Test using demo meter IDs only. Do **not** point tests at a production DB.
3. Run:

   ```bash
   python scripts/verify_revision_chain.py
   python scripts/deploy_preflight.py --mode staging --connect
   python scripts/audit_meter.py --meter-id YOUR_TEST_METER_ID
   ```

4. Expect a nonzero exit status on missing metadata, conflicting settlement
   records, unknown legacy balances or mismatch between historic statements
   and append-only events. The report contains no auto-fixes.
5. Review the published GitHub Actions **PostgreSQL** job logs. Three local
   tests are skipped without `WATERBILL_TEST_DATABASE_URL`; those checks are
   designed to run against temporary schemas in the CI PostgreSQL service.
6. Keep a human-reviewed account of any historic payment discrepancies and
   only reconcile them against verified provider/bank statements. Never insert
   fake settlement rows to make a test pass.
7. Rehearse backup/restore, full migration chain, operator/tenant boundaries,
   secret rotation and live provider sandbox events before discussing release.

## Forensic finding codes

`ACCOUNT_BALANCES_INCONSISTENT`, `BROKEN_SETTLEMENT_JOURNAL`,
`PAYMENT_REVERSAL_STATUS_MISMATCH`, `ENTRY_TO_FOREIGN_BILL`,
`FOREIGN_METER_PAYMENT`, `PAYMENT_CUSTOMER_MISMATCH`,
`LEGACY_ALLOCATION_EVIDENCE`, `LEGACY_DIRECT_PAYMENT_LINK`,
`MISSING_PAYMENT_FOR_ENTRY`, `PAYMENT_OVERALLOCATED` and
`REVERSE_ENTRY_MISSING_EVENT` are blocking findings, not correction commands.
Other codes may also be returned by the program.

## Licensing and provenance

The primary maintainer contact is listed in `MAINTAINERS.md` as user-declared,
**not legally verified**. Repair work was AI-assisted; preserve the untouched
original six commits, real contributor identities and dates. A repaired ZIP
without `.git` does not establish authentic development history. The platform
minimum of 30+ real commits and 30,000+ ownable, primarily human-written lines
remains unverified/unmet. No material here substitutes for IP due diligence.
