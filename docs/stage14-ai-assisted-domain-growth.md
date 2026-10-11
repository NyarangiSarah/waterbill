# AI-assisted domain development — post Stage 13

Maintainer contact: kingharryde1@gmail.com

This work was developed with AI assistance in October 2026. It must not be described as predominantly human-authored without a separately verified source-composition assessment.

## Added modules

- `water_operations/common.py`: strict decimal and identifier normalization
- `water_operations/tariffs.py`: versioned stepped-tariff evaluation and comparisons
- `water_operations/meter_quality.py`: meter-reading quality findings and outlier review
- `water_operations/water_balance.py`: accountable non-revenue-water balance computations
- `water_operations/payment_matching.py`: offline, non-posting remittance matching
- `water_operations/customer_cases.py`: immutable customer-service case transitions
- `water_operations/import_validation.py`: bounded, strict CSV import preflight
- `water_operations/service_orders.py`: independently verified field-work workflow
- `water_operations/demand_forecast.py`: explainable daily-demand planning forecasts

These are newly developed domain tools, **not production endpoints**. They do not write to the database, validate real provider payments, or establish ownership rights in the pre-existing repository. A human developer should review them, map them to approved data contracts, and add authenticated HTTP integrations only after authorization and migration review.

## Test scope

Use `PYTHONPATH=. python -m pytest -q tests/unit/test_water_operations_growth.py`.
The suite exercises representative happy paths, replay rejection, edge cases, and invalid input. Further property tests and external integration testing are recommended before deploying.

## Honest line counting

Core programming code for the Stage 13 baseline was reported as 23,307 nonblank lines. New lines are calculated separately from `water_operations/*.py`, excluding tests, documentation, dependencies and generated assets. This partial extension does **not** establish the user's requested 35,123 core-line target. Existing code, including any legacy loan-management material, remains subject to source provenance and licensing review.
