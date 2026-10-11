# Test coverage and next validation gates

## Current checks

From repository root:

```bash
python -m pip install -r requirements-test.txt
python -m pytest -q tests/unit
```

- **Pure billing rules:** nonnegative and zero consumption, manual charges, half-up rounding, decimal range, invalid types and NaN/Infinity, carry-forward totals.
- **Billing service:** new bill details, past due carry-forward, manual-zero charges, duplicate invoice protection, reference uniqueness, invalid rate behavior.
- **Meter service:** successful reading atomic flow against a test double, zero and manual readings, rejected rollback paths, stale dates, and baseline initialization guards.
- **Payment service:** valid completed notice, unchanged transaction replay, changed data conflict, invalid notices, cross-customer meter rejection, manual state and deletion restrictions.
- **API gate:** bearer prefix/malformed tokens/weak configuration/placeholders, constant-time comparison helper contract and Flask wiring source check.
- **Source checks:** UUID-based payment route converters, database uniqueness schema/migration wiring, clean UTF-8 requirements, config credentials absent in current file.

These tests are useful but intentionally **do not assert a real deployed Flask app or PostgreSQL state**. In particular, the fake sessions cannot prove DB row locking, cross-request transaction isolation, migration compatibility or complete authorization.

## Remaining release gates (must pass before production or licensing claims)

1. **Reproducible environment:** Install the exact production dependencies on a clean Python 3.11 machine; start app and services without module import errors; resolve and lock dependency graph.
2. **PostgreSQL schema:** Upgrade from empty DB and from a representative sanitized existing DB; verify currency precision and enum migration behavior; rehearse rollback and backup restore.
3. **Billing integration:** Test multiple readings for the same meter, equal dates, same-day duplicate, simultaneous updates, month rollover, manual charges, negative deltas and refunds/adjustments.
4. **Payment reconciliation:** Verify provider signature/authorization, idempotent webhook retries under concurrency, duplicate/conflicting IDs, bank/M-Pesa reconciliation, partial payments, overpayments, out-of-order events, transaction reversal, immutable audit logs and balance updates.
5. **Authorization:** Verify staff and customer scopes, impersonation, branch access, mobile token leakage, 401/403/503 responses, rate limits and role escalation.
6. **Secure deployment:** Secret rotation, signed builds, dependency vulnerabilities, HTTPS, database TLS, structured logs without PII, backups/restore, monitoring and incident response.
7. **GitHub history/ownership:** Reconcile the original six historical commits, real branches/PRs, intellectual-property ownership, third-party licenses, source line counts and accurate AI assistance percentage.
8. **Legacy scripts:** Replace the three database-mutating `tests/test_*.py` files with isolated integration tests rather than counting them as regression coverage.

**No CI job, Pytest result or line count here is evidence that any of these remaining gates passed.**

## Stage 2 targeted scenarios

- SQLAlchemy-backed SQLite transactions and actual new settlement ORM classes:
  split payments, carried-forward balances, over-allocation rejection,
  partial invoices, exact-cent validation, transaction replay, cross-meter
  misuse, status immutability, account corruption and audited full reversals.
- New migration upgrade/downgrade/foreign-key/index/check constraint tests in
  SQLite. Legacy financial history is not fabricated or rewritten.
- Two PostgreSQL-only cases: real migration/constraint validation and
  two-thread concurrent attempt to spend the same funds twice. These are
  skipped locally when `WATERBILL_TEST_DATABASE_URL` is absent, and executed
  by the PostgreSQL GitHub Actions workflow when connected.
- Read-only deployment configuration and metadata preflight; **production
  payment writes remain blocked** because provider authentication and RBAC
  have not been implemented.
