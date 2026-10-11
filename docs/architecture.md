# WaterBill architecture and data flow

## Runtime components

- `app.py`: Flask application factory, registration of the administrative and four legacy mobile API blueprints, sessions, compression, CORS, authentication gate and extension initialization.
- `config/config.py`: environment-driven configuration, development defaults and production checks.
- `db/models/`: SQLAlchemy models for users, branches, properties, customers, meters, readings, bills, payments and payment allocations.
- `modules/`: domain services, billing and meter reading logic, payment and customer workflows, administrative business rules.
- `modules/billing/rules.py`: pure mathematical rules for reading rounding, nonnegative consumption, water charges and carry-forward balances; this is the core unit-test seam.
- `views/api2/`: legacy mobile-accessible endpoints. They require a server-issued internal Bearer token pending an end-user identity system.
- `views/` and `templates/`: web-facing backoffice.
- `migrations/versions/`: Alembic baseline and a payment transaction uniqueness migration.
- `tests/unit/`: isolated tests that run without a configured database; `tests/test_*.py` are historical smoke scripts, not currently runnable tests.

## Meter reading transaction

```text
Trusted internal caller
  -> token gate
  -> parse and validate input (method, finite money/reading, optional date)
  -> lock MeterAccount row (PostgreSQL SELECT FOR UPDATE)
  -> validate active meter and customer
  -> check reading date monotonicity and nonnegative consumption
  -> insert MeterReading (single date uniqueness constraint)
  -> compute charges via Decimal (manual zero is allowed)
  -> insert Bill (previous outstanding carried forward)
  -> update current MeterAccount reading when physical reading supplied
  -> COMMIT together or ROLLBACK everything
```

`Bill` amounts are persisted as `NUMERIC(10,2)`; meter rate is `NUMERIC(10,4)`. Billing amounts round half up to cents. The database creates UUID-like string IDs. A unique suffix replaces timestamps-only invoice references. The service's response emits JSON numbers, which should **not** be treated as an exact financial serialization by downstream accounting systems: a follow-on API version should emit fixed-precision decimal strings.

## Payment notice flow

```text
Verified payment notification (external verification NOT implemented here)
  -> internal server token gate
  -> strictly positive amount and transaction reference validation
  -> lookup prior transaction ID (idempotence + conflicting replay rejection)
  -> associate an unambiguous customer and meter if possible
  -> persist completed Payment / pending manual association when ambiguous
  -> return reference for downstream review
```

M-Pesa events must be authenticated and verified upstream before entering this flow. Until verification and accounting reconciliation are implemented, this is **a record of a claim of payment**, not proof of settled funds. The code does not atomically apply amounts to invoice balances or implement reversible accounting entries. That is the next major domain feature before production use.

## Database concurrency and migration

The first migration is the original baseline, previously omitted from Git; a new revision adds uniqueness for non-NULL M-Pesa transaction IDs across all statuses. The new revision aborts if duplicate transaction IDs exist and does not attempt irreversible data cleanup. Test both migrations and concurrent duplicate notice races against a PostgreSQL staging database before deploying.

## Licensing provenance and engineering caveats

The source tree includes styles, templates, icons and other media that may be third-party. Their presence does not establish copyright ownership or count toward qualifying first-party lines. Git commits and issue/PR metadata must be authentic and verifiable on the user's actual GitHub repository. This repair does not create historical records or demonstrate human vs AI authorship.

## Stage 2: post-verification settlement ledger

See [settlement-ledger.md](settlement-ledger.md) for the accounting model,
append-only reversal events, new HTTP routes, reconciliation guards, and
statement snapshot/current balance distinction. Existing `PaymentAllocation`
rows remain legacy data and are **not** silently converted. Financial writes
are deliberately disabled at the production API boundary until M-Pesa event
verification and RBAC are built.
