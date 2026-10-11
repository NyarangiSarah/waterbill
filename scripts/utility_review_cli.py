#!/usr/bin/env python3
"""Offline utility operations review: read bounded JSON; emit non-PII reports.

Example:
  python scripts/utility_review_cli.py stock fixtures/stock.json
  python scripts/utility_review_cli.py supplier fixtures/contract_delivery.json

Never run this tool as a payment processor or against a production database.
Only input passed explicitly on disk is read; no credentials or network calls.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from water_operations.common import DomainError
from water_operations.inventory_supply import (StockLot, StockEvent, Reservation,
                                               stock_snapshot, propose_pick,
                                               stock_summary)
from water_operations.supplier_performance import (Supplier, DeliveryRecord,
                                                   SupplierIssue, ScoringPolicy,
                                                   score_supplier)
from water_operations.tariff_scenarios import (ScenarioTariff, ScenarioBand,
                                               evaluate_scenario)
from water_operations.service_geography import (Coordinate, ServicePolygon,
                                                LocatedAsset, locate_assets,
                                                zone_asset_coverage)
from water_operations.revenue_integrity import (AccountSnapshot, MeterUsagePeriod,
                                                BilledConsumption, billing_coverage)
from water_operations.data_reliability import (DataFeed, FeedDelivery, assess_data_feed)


COMMANDS = ('stock', 'supplier', 'tariff', 'zone', 'billing', 'feed')


def load_document(path: Path, *, max_bytes: int = 2_000_000) -> dict:
    """Reject excessive, symlinked and malformed input before domain parsing."""
    if path.is_symlink() or not path.is_file():
        raise DomainError('review input must be a regular local file')
    if path.stat().st_size > max_bytes:
        raise DomainError('review input exceeds bounded two-megabyte size')
    try:
        document = json.loads(path.read_text(encoding='utf-8'))
    except (UnicodeError, OSError, json.JSONDecodeError) as exc:
        raise DomainError('input is not a valid UTF-8 JSON object') from exc
    if not isinstance(document, dict):
        raise DomainError('review JSON document must be an object')
    return document


def require_mapping(document: dict, field: str) -> dict:
    value = document.get(field)
    if not isinstance(value, dict):
        raise DomainError(f'{field} must be a JSON object')
    return value


def object_list(document: dict, field: str, constructor, *, limit: int = 10000):
    rows = document.get(field, [])
    if not isinstance(rows, list) or len(rows) > limit:
        raise DomainError(f'{field} must be an array with at most {limit} entries')
    if any(not isinstance(row, dict) for row in rows):
        raise DomainError(f'{field} rows must be JSON objects')
    return tuple(constructor(**row) for row in rows)


def evaluate_stock(document: dict) -> dict:
    snapshot = stock_snapshot(object_list(document, 'lots', StockLot),
                              object_list(document, 'events', StockEvent),
                              object_list(document, 'reservations', Reservation),
                              date.fromisoformat(document['as_of']))
    output = stock_summary(snapshot)
    request = document.get('pick')
    if request is not None:
        if not isinstance(request, dict):
            raise DomainError('stock pick proposal must be an object')
        proposal = propose_pick(snapshot, request['sku'], Decimal(str(request['quantity'])),
                                request.get('warehouse'))
        output['advisory_pick'] = asdict(proposal)
    return output


def evaluate_supplier(document: dict) -> dict:
    supplier = Supplier(**require_mapping(document, 'supplier'))
    policy = ScoringPolicy(**require_mapping(document, 'policy'))
    score = score_supplier(supplier,
                           object_list(document, 'deliveries', DeliveryRecord),
                           object_list(document, 'issues', SupplierIssue),
                           policy, as_of=date.fromisoformat(document['as_of']))
    return asdict(score)


def evaluate_tariff(document: dict) -> dict:
    data = require_mapping(document, 'tariff')
    values = dict(data)
    values['blocks'] = tuple(ScenarioBand(**row) for row in data['blocks'])
    tariff = ScenarioTariff(**values)
    volumes = document.get('volumes_m3', [])
    if not isinstance(volumes, list) or len(volumes) > 1000:
        raise DomainError('tariff volumes must be a bounded array')
    return {'scenario_id': tariff.scenario_id, 'quotes':
            [asdict(evaluate_scenario(tariff, Decimal(str(v)))) for v in volumes]}


def evaluate_zones(document: dict) -> dict:
    polygons = []
    for row in document.get('polygons', []):
        props = dict(row)
        props['vertices'] = tuple(Coordinate(**point) for point in props['vertices'])
        polygons.append(ServicePolygon(**props))
    assets = []
    for row in document.get('assets', []):
        props = dict(row)
        props['location'] = Coordinate(**props['location'])
        assets.append(LocatedAsset(**props))
    return zone_asset_coverage(locate_assets(assets, polygons))


def evaluate_billing(document: dict) -> dict:
    result = billing_coverage(object_list(document, 'accounts', AccountSnapshot),
                              object_list(document, 'usage', MeterUsagePeriod),
                              object_list(document, 'bills', BilledConsumption),
                              as_of=date.fromisoformat(document['as_of']))
    return {'accounts': result.accounts, 'meters': result.meters,
            'reviewed_usage_periods': result.usage_periods,
            'reviewed_bills': result.bills,
            'exception_codes': tuple(x.exception_code for x in result.exceptions),
            'requires_manual_review': result.requires_manual_review}


def evaluate_feed(document: dict) -> dict:
    feed = DataFeed(**require_mapping(document, 'feed'))
    result = assess_data_feed(feed, object_list(document, 'deliveries', FeedDelivery),
                              start=datetime.fromisoformat(document['start']),
                              end=datetime.fromisoformat(document['end']),
                              as_of=datetime.fromisoformat(document['as_of']))
    return asdict(result)


DISPATCH = {
    'stock': evaluate_stock,
    'supplier': evaluate_supplier,
    'tariff': evaluate_tariff,
    'zone': evaluate_zones,
    'billing': evaluate_billing,
    'feed': evaluate_feed,
}


def json_safe(value):
    if is_dataclass(value):
        return json_safe(asdict(value))
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, (bool, str, int, float)) or value is None:
        return value
    raise DomainError('cannot render unsupported report value')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=COMMANDS)
    parser.add_argument('input_json', type=Path)
    parser.add_argument('--output', type=Path,
                        help='optional local JSON output path (must not be symlink)')
    args = parser.parse_args(argv)
    try:
        document = load_document(args.input_json)
        result = json_safe(DISPATCH[args.command](document))
        encoded = json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False) + '\n'
        if args.output:
            if args.output.is_symlink():
                raise DomainError('output may not be a symlink')
            if args.output.resolve() == args.input_json.resolve():
                raise DomainError('report may not overwrite source input')
            args.output.write_text(encoded, encoding='utf-8')
        else:
            sys.stdout.write(encoded)
        return 0
    except (DomainError, KeyError, TypeError, ValueError, OSError) as exc:
        # Print only error type, not exception text: input may contain personal data.
        sys.stderr.write('review rejected: ' + type(exc).__name__ + '\n')
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
