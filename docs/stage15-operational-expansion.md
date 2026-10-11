# WaterBill — offline operational capabilities, extension round 2

**Created with substantial AI assistance on 10 October 2026.** This is a new development increment after the completed Stage 13 repair/audit and the first water-operations growth package. It is not part of WaterBill's original six-commit history, and no existing author attribution has been changed.

## Purpose and boundaries

The existing application processes water-service and financial records. This increment adds deterministic offline tooling to help a technical operator review infrastructure data, plan work, identify quality exceptions and prepare controlled imports. The modules do not contact the production database, take payment, send messages, or operate pumps/valves. That separation is intentional: they must not be promoted to live controls without a reviewed persistence layer, real user authorization, test-environment integration and operational approval.

| Component | Functions and operational use | Explicit limitations |
| --- | --- | --- |
| `water_operations/network_graph.py` | Supplies, connections, open/closed links, shortest routes, bridge/vulnerability review and possible isolation candidates | Connectivity is **not** pressure/flow modeling; field isolation requires engineering authority |
| `asset_management.py` | Asset condition, warranty, safety-review priority, inspections, candidate maintenance budget | Risk points are a planning heuristic, not equipment certification |
| `outage_management.py` | Outage approval, evidence-based state transitions, collision detection, impact and notice previews | No automatic valve commands, customer messaging or service restoration |
| `water_quality.py` | Custody transfer audit, lab result holds, internal threshold analysis and independent release checks | Supplied limits are **internal policies**, not statutory safe-water thresholds |
| `receivables_analysis.py` | New-charge-only aging, partial allocations, disputes, advisory installments, GL reconciliation flags | Read-only; requires authoritative posted receipts and finance approval |
| `district_metering.py` | DMA boundary matching, verified inflow/outflow, estimated water not accounted for and trending | Incomplete/estimated data does not produce a certified loss ratio |
| `field_dispatch.py` | Shift, skill and safety checks, conflict detection, staffing proposals | Dispatcher must approve; no GPS, route-time inference or live dispatch |
| `bulk_ingestion.py` | Bounded CSV, schema and FK checks, hash-based staging, two independent review records | No DB insert; a content digest is not a user signature |
| `notification_planning.py` | Consent review, template allowlists, quiet hours, deduplication and privacy-safe reporting | No SMS/email delivery; consent and lawfulness must be validated at send time |
| `scripts/waterops_cli.py` | Offline JSON review entrypoints for network, assets, DMA, receivables and imports | JSON inputs may contain private data; stdout and report files must be protected |

### Running the offline tools

Run from the repository root; only use datasets whose collection and processing you are authorized to perform.

```bash
python -m pytest -q tests/unit
python scripts/waterops_cli.py --help
python scripts/waterops_cli.py network --input /private/location/network.json --output /private/location/network-report.json
python scripts/stage13_eligibility_audit.py --repo . --output /private/location/source-audit.json --inventory /private/location/file-inventory.csv
```

Input file shape for a small connectivity example:

```json
{
  "junctions": [
    {"junction_id": "SOURCE_A", "kind": "source", "zone_id": "ZONE_A"},
    {"junction_id": "CUSTOMER_1", "kind": "customer", "zone_id": "ZONE_A", "demand_weight": "3"}
  ],
  "links": [
    {"link_id": "PIPE_1", "first": "SOURCE_A", "second": "CUSTOMER_1", "length_m": "250.00"}
  ],
  "snapshot": {"closed_links": [], "failed_links": [], "offline_sources": []}
}
```

The console can expose record identifiers. Exported reports must be restricted to staff with a legitimate reason to see them. If processing real customers, use an appropriately approved environment and follow local data-protection rules.

### Testing and release evidence

- All new code uses the Python standard library and pre-existing `water_operations.common` value validators; no external network calls are required.
- New unit tests exercise normal and adversarial inputs: topology changes, absent receipts, expiry, audit evidence, missing lab custody, duplicate CSV keys, callback-free imports, consent revocation, crew conflicts and read-only command dispatch.
- The CLI is intentionally separate from the Flask application routes; this increment does not claim end-to-end production integration.
- Live PostgreSQL and provider integration tests remain unverified until run in an authenticated deployment pipeline. The existing production payment-writing restrictions must remain in place.

### Authorship and eligibility

This increment was produced with substantial assistance from an AI model. It must be identified as such in any source-code licensing application. Adding lines to a codebase does not prove the marketplace's **predominantly human-written** requirement or verify ownership. The legacy first-party code and the new AI-assisted files require a line-by-line copyright and author review before licensing. Do not invent Git commits or edit the original authors. In the supplied repository snapshot, only six authentic historical commits have been verified.

User-designated maintainer contact: `kingharryde1@gmail.com` (not evidence of legal ownership). No additional ownership rights are claimed here.
