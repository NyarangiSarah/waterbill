# Stage 9 — reviewed branch ownership for single-customer reads

**Date:** 10 October 2026  
**Rollout status:** isolated staging only; production mobile reads/writes are still disabled  
**User-designated maintainer contact:** kingharryde1@gmail.com (not ownership evidence)

## Problem

The user table associates staff with a numeric branch ID. The customer table
associates customer records with UUID-like vending-point IDs. Previously there
was no audited, verified relationship from the vending point to the branch.
Inferring it from names, counties, phone numbers or query parameters would
silently expose private customer/meter data to the wrong operator.

## Repair

Revision `b942ae8139c1` creates an **empty**
`vending_point_branch_scopes` register. Only an approved row has one vending
point, one branch, a SHA-256 evidence digest, different verifier and approver
IDs, approval timestamp and optional revocation time. Its database constraints
ensure one current assignment per vending point, enforce references to real
branches, vending points and staff IDs, and reject self-approved rows.

These database constraints cannot establish that the named humans *actually*
reviewed the evidence or that the mapping is factually correct. An independent,
audited approval workflow and source evidence must be established before any
production use. Never auto-populate this table from existing customer data.

A branch-restricted operator may access only the single-customer GET
`/api/mobile/customers/<customer_number>` in **staging**, and only with:

1. The server-to-server service bearer and independently signed short-lived,
   endpoint/path/query-bound read proof already required since Stage 8.
2. A freshly loaded active, verified operator whose password-reset state and
   `accounts_module` + `system_privileges` grants are current.
3. A positive integer branch ID from the operator's database user record.
4. A single SQL statement that joins the customer to its vending point's
   reviewed mapping, verifies branch equality, approval time, distinct
   approvers and lack of revocation **before selecting the customer**.

The code does not fetch a global customer and *then* decide whether to hide it.
A missing mapping or mismatched branch is indistinguishable from a missing
customer to the endpoint. Global system operators retain the existing tightly
controlled path; **no other branch-restricted endpoint is opened**. Lists,
reports, meter lookups, payments, allocations and all legacy mobile writes
remain under the stronger existing restrictions.

## Safe mapping review checklist

- Verify the actual deployment's `branches`, `vending_points`, and `users`
  against independently maintained business records. Confirm who can
  demonstrate authority over the relevant branch and customer records.
- Obtain a dated signed or otherwise reliable source document. Compute and
  retain a SHA-256 digest *outside* the public repository (no personal data,
  scanned IDs, customer names, API tokens or credentials in Git).
- Have a different authorized person independently approve the mapping and
  record the evidence and authentic identities; merely choosing two arbitrary
  user IDs does not count as a review.
- Make insertion/reassignment/revocation through a separately audited,
  authenticated administrative process. No public API for mapping mutations
  is provided in this stage. There is no automatic source-data backfill.
- Re-run the SQL isolation and cross-branch tests after real mappings are
  reviewed and added in an isolated staging environment. Validate the entire
  Flask app with real PostgreSQL before considering any deployment expansion.

## Verify

```bash
python scripts/verify_revision_chain.py
python scripts/check_branch_scope_wiring.py
python scripts/check_mobile_read_routes.py
python -m pytest -q tests/unit
# Executes only where Flask is installed:
python -m pytest -q tests/http
# Disposable PostgreSQL 16 is required for the PostgreSQL-only tests:
# WATERBILL_TEST_DATABASE_URL must be validated by postgres_test_safety.py
```

The GitHub PostgreSQL CI job includes
`tests/unit/test_postgres_scope_stage9.py` and the existing SQL/ledger tests.
Its execution on GitHub has **not been verified** in this environment. This
repository ships no provider credentials and does not run a production
payment posting workflow.

## Limitations and next gate

- No branch-scoped payment, meter, list or financial write authorization exists.
- The operator read-proof issuer is still an **internal cryptographic helper**,
  not a deployed identity-verifying issuance service. A real trusted login,
  session-binding and issuance audit are still needed.
- No live PostgreSQL migration/application smoke test or Safaricom verification
  has been completed. The migration is applied only against disposable SQLite
  fixtures here; a disposable PostgreSQL test is configured for CI.
- A customer/vendor relationship can change while a request is in flight.
  Before production access, enforce transaction-level consistency for mapping
  revocation and independently review the ORM joined-loading behavior.
- Ownership of the code, licensing authority, primarily human authorship and
  30+ genuine commits remain unverified. Stage 9 contributions, tests, and
  documentation were developed with substantial AI assistance.
