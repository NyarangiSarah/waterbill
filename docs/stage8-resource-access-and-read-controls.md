# Stage 8 — resource access and mobile read lockdown

**Stage:** security hardening (10 October 2026)  
**Risk disposition:** FAIL-CLOSED pending full integration / external security review  
**Maintainer contact provided:** `kingharryde1@gmail.com` (not legal IP evidence)

## What changed and why

WaterBill previously validated a single shared `MOBILE_API_TOKEN` for *all*
legacy mobile `GET` requests. The old API retrieves cross-customer payments,
M-Pesa references, meter data, bill history, customer records and vending
points with no user or branch data-scope checks. A shared backend credential
cannot demonstrate which human is entitled to a specific record. No verified
join exists yet between the user's branch and a customer's vending point.

Stage 8 disables these legacy **data reads** in production and development.
In `PROJECT_ENV=staging`, reads require:

1. Existing independent trusted-backend `Authorization: Bearer …` service key;
2. A separate `X-Operator-Read-Proof` signed with an independent secret;
3. An explicit approved endpoint (12 currently enumerated);
4. An unexpired proof bound to the exact endpoint, path and raw query bytes;
5. A *fresh database lookup* of the operator ID from the proof;
6. Active and verified account state, completed password reset, and exact
   `accounts_module`, `all_branches_data` and `system_privileges` grants.

The read proof is **not a client/session JWT**. It has a distinct signing key,
audience and protocol from the staging financial-write token. Issuance requires
an independently authenticated, audited trusted backend and **is not
implemented as a public route**. Possessing the HMAC key does not prove the
human operator is authenticated. Tokens can be reused for their short lifetime
(up to 120 seconds); this is a strictly staging-only defense-in-depth bridge.

**No branch-restricted data access is authorized.** Even users with valid
branch IDs fail without the explicit `all_branches_data` privilege. This avoids
misrepresenting a missing resource ownership relationship as verified access.
Do not relax this constraint by filtering already-serialized data or trusting
client query parameter `branch_id`: enforce scoped SQL queries after a reviewed
schema relationship and resource-authorization suite exist.

## Browser administration

Property listings previously revealed landlord and referee contact details to
any logged-in account. Property CRUD and branch/cluster listings now pass the
same fresh-database administrator check used for high-risk admin actions.
Required explicit grants:

- `view_properties`/`manage_properties`: `admin_page`, `system_privileges`,
  `all_branches_data`.
- `view_branch`: `admin_page`, `branches_clusters`, `all_branches_data`.

PUT/POST/DELETE automatically require `X-CSRF-Token` via `require_admin`.
Property mutations now use an explicit, typed field allowlist: the old update
handler used nonexistent model columns and int IDs for UUID-backed resources.
Clients must switch to actual model field names such as `property_name`,
`floors`, `units`, `price`, and `landlord_phone`; unsupported/unknown fields
return HTTP 400 instead of reaching the ORM. Financial values are validated
as decimal input with at most two places, but the historical storage layer is
still `db.Float`: migration to `Numeric` requires a separate reviewed change.

## Manual staging acceptance criteria

1. Confirm database backup, recovery, migration and staging network isolation.
2. Set `PROJECT_ENV=staging`, a strong independent `MOBILE_API_TOKEN` and
   `MOBILE_READ_TOKEN_SECRET` (at least 40 characters with high entropy);
   never reuse `SECRET_KEY`, payment operator key or recovery key.
3. Build/verify a trusted issuer bound to a genuinely authenticated operator.
   **Do not** mint proofs by accepting a user ID supplied by the requester.
4. Read as a legitimate globally authorized active operator and confirm one
   exact resource is accessible. Try changing the path, query, operator,
   endpoint and account flags without reissuing the proof and confirm denial.
5. Confirm an unprivileged/branch-only operator cannot read any customer data,
   including a single-item resource and reports. Test missing DB and revoked
   account, as well as production even with valid credentials.
6. Exercise browser CRUD and branch lists with administrator and ordinary
   users, fresh privileges, missing/invalid CSRF and UUID property IDs. Verify
   the frontend sends real Property columns after the contract change.
7. Run full Flask and PostgreSQL integration suites and reviewed CI jobs before
   approving staging. Confirm the reverse proxy strips client spoofing headers,
   enforces HTTPS and does not log secrets or proofs.
8. Retain production mobile legacy reads and all payment **writes** disabled
   until branch-to-customer ownership, a trusted issuer and verified provider
   integration have been independently approved.

## Tests and commands

```bash
python -m pytest -q tests/unit
python scripts/check_mobile_read_routes.py
python scripts/check_admin_route_guards.py
python scripts/verify_revision_chain.py
# When Flask deps are available, run the isolated Flask adapter HTTP tests:
python -m pip install -r requirements-http.txt
python -m pytest -q tests/http
```

The unit suite uses isolated pure-Python/SQLAlchemy checks; it is **not** an
end-to-end production authorization assessment. The Flask miniapp tests run in
the GitHub Actions `http-admin-gate` job if the workflow is executed. PostgreSQL
checks require a live *disposable* CI instance. None of the configuration
steps should be performed against a live customer's financial database without
independent human review.

## Licensing disclosure

All new Stage 8 source, tests, documentation and configurations were developed
with substantial AI assistance. These files do not fabricate historical
commits, authors, issues, PRs, or evidence of predominantly human code. The
original Git archive has six genuine commits; installation overlays preserve
that history. The operator contact above does **not** prove ownership, copyright
assignment or commercial sublicensing authority. Submission thresholds remain
unverified and are not made eligible by adding tests or AI-generated lines.
