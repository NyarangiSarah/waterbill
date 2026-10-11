#!/usr/bin/env python3
"""Offline, side-effect-free water operations analysis from reviewed JSON.

This CLI deliberately never imports Flask, models, or a payment gateway and
never connects to a database. It is not an operator action channel.

Examples (run from repository root):

    python scripts/waterops_cli.py network --input review/network.json
    python scripts/waterops_cli.py assets --input review/asset_register.json
    python scripts/waterops_cli.py district --input review/dma.json
    python scripts/waterops_cli.py receivables --input review/receivables.json

Only the explicitly requested input file is read, with a size cap. Output
contains aggregated advisory findings and should be treated as internal.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from decimal import Decimal
import json
from pathlib import Path
import sys
from typing import Any, Mapping

# Allow `python scripts/waterops_cli.py` from any working directory.
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from water_operations.common import DomainError, as_date, identifier
from water_operations.network_graph import (
    Junction, Link, Network, NetworkSnapshot, unsupplied_impact,
    bridge_links, vulnerable_links, summarize_zones,
)
from water_operations.asset_management import (
    Asset, Inspection, portfolio_summary, inspection_calendar, plan_maintenance,
)
from water_operations.district_metering import (
    District, BoundaryMeter, IntervalObservation, CustomerVolume,
    district_balance, compare_districts,
)
from water_operations.receivables_analysis import (
    Receivable, AppliedReceipt, CustomerDispute, invoice_positions,
    aging_report, delinquency_queue,
)
from water_operations.bulk_ingestion import (
    Column, DatasetSchema, stage_csv, summarize_batch,
)

MAX_INPUT_BYTES=4_000_000
MAX_OBJECTS=10000


def read_input(path: str) -> dict:
    file=Path(path).expanduser()
    if file.is_symlink() or not file.is_file() or file.stat().st_size>MAX_INPUT_BYTES:
        raise DomainError('input must be a regular JSON file below the size limit')
    try:
        raw=file.read_bytes()
        if len(raw)>MAX_INPUT_BYTES or b'\x00' in raw:
            raise DomainError('input data exceeds configured limit or contains binary')
        parsed=json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError,ValueError) as exc:
        raise DomainError('input contains invalid UTF-8/JSON') from exc
    if not isinstance(parsed,dict):
        raise DomainError('input root must be a JSON object')
    return parsed


def require_object(source: Mapping[str, Any], field: str) -> dict:
    value=source.get(field, {})
    if not isinstance(value,dict):
        raise DomainError(f'{field} must be a JSON object')
    return value


def require_records(source: Mapping[str, Any], field: str) -> list[dict]:
    value=source.get(field,[])
    if not isinstance(value,list) or len(value)>MAX_OBJECTS:
        raise DomainError(f'{field} must be a bounded JSON array')
    if any(not isinstance(item,dict) for item in value):
        raise DomainError(f'{field} items must be JSON objects')
    return value


def unpack(records: list[dict], model, *, allowed: set[str]) -> tuple:
    instances=[]
    for index,item in enumerate(records):
        extras=set(item)-allowed
        if extras:
            raise DomainError(f'{model.__name__}[{index}]: unexpected keys')
        try:
            instances.append(model(**item))
        except (ValueError,TypeError,KeyError) as exc:
            raise DomainError(f'{model.__name__}[{index}]: invalid record') from exc
    return tuple(instances)


def network_command(payload: dict) -> dict:
    junctions=unpack(require_records(payload,'junctions'),Junction,
                     allowed={'junction_id','kind','demand_weight','critical','zone_id'})
    links=unpack(require_records(payload,'links'),Link,
                 allowed={'link_id','first','second','length_m','kind','normally_open','capacity_weight','condition'})
    network=Network(junctions,links)
    details=require_object(payload,'snapshot')
    if set(details)-{'closed_links','failed_links','offline_sources'}:
        raise DomainError('unknown snapshot field')
    snapshot=NetworkSnapshot(frozenset(details.get('closed_links',())),
                             frozenset(details.get('failed_links',())),
                             frozenset(details.get('offline_sources',())))
    impacted=unsupplied_impact(network,snapshot)
    return {'module':'network','junctions':len(junctions),'links':len(links),
            'unsupplied':impacted,'bridge_links':bridge_links(network,snapshot),
            'vulnerable_link_ids':[name for name,_ in vulnerable_links(network,snapshot)],
            'zones':summarize_zones(network,snapshot),
            'review_required':'Connectivity only, not a hydraulic simulation'}


def asset_command(payload: dict) -> dict:
    assets=unpack(require_records(payload,'assets'),Asset,
                  allowed={'asset_id','kind','zone_id','installed_on','replacement_cost',
                           'planned_life_years','criticality','condition','failure_count',
                           'manufacturer','model','warranty_until','retired_on'})
    inspections=unpack(require_records(payload,'inspections'),Inspection,
                       allowed={'inspection_id','asset_id','occurred_on','inspector_id',
                                'observed_condition','findings','evidence_ref','unsafe_to_operate'})
    when=as_date(payload['as_of'],'as_of')
    intervals=require_object(payload,'inspection_intervals')
    schedule=inspection_calendar(assets,inspections,when,intervals)
    summary=portfolio_summary(assets,inspections,when)
    if 'maintenance_budget' in payload:
        proposals,spent=plan_maintenance(assets,inspections,as_of=when,
                                         budget=payload['maintenance_budget'])
    else:
        proposals,spent=(),Decimal('0')
    return {'module':'assets','as_of':when,'portfolio':summary,
            'inspection_calendar':schedule,'maintenance_proposals':proposals,
            'proposed_spend':spent,'warning':'No work authorized or dispatched'}


def district_command(payload: dict) -> dict:
    districts=unpack(require_records(payload,'districts'),District,
                     allowed={'district_id','name','parent_id','authorized_unmetered_m3','coverage_ratio'})
    boundaries=unpack(require_records(payload,'boundaries'),BoundaryMeter,
                      allowed={'meter_id','district_id','kind','in_service_from',
                               'in_service_through','meter_error_fraction'})
    readings=unpack(require_records(payload,'readings'),IntervalObservation,
                    allowed={'observation_id','meter_id','period_start','period_end',
                             'measured_m3','verified','estimated','evidence_ref','calibration_on'})
    customers=unpack(require_records(payload,'customers'),CustomerVolume,
                     allowed={'record_id','district_id','period_start','period_end',
                              'billed_m3','verified','unbilled_authorized_m3'})
    start,end=as_date(payload['start']),as_date(payload['end'])
    balances=tuple(district_balance(d,boundaries,readings,customers,start=start,end=end)
                   for d in districts)
    return {'module':'district','start':start,'end':end,
            'balances':balances,'comparison':compare_districts(balances),
            'note':'Partial boundaries never yield a certified NRW figure'}


def receivables_command(payload: dict) -> dict:
    invoices=unpack(require_records(payload,'invoices'),Receivable,
                    allowed={'invoice_id','customer_id','branch_id','issued_on','due_on','currency',
                             'principal','tax','carried_forward','status','original_evidence_id'})
    allocations=unpack(require_records(payload,'allocations'),AppliedReceipt,
                       allowed={'allocation_id','receipt_id','invoice_id','applied_on','amount',
                                'status','evidence_ref'})
    disputes=unpack(require_records(payload,'disputes'),CustomerDispute,
                    allowed={'dispute_id','invoice_id','opened_on','evidence_ref',
                             'disputed_amount','closed_on','resolution'})
    positions=invoice_positions(invoices,allocations,disputes,as_of=payload['as_of'])
    aging=aging_report(positions,by=payload.get('group_by','branch'))
    return {'module':'receivables','as_of':as_date(payload['as_of']),
            'invoice_count':len(positions),'aging':aging,
            'collection_review':delinquency_queue(positions,minimum_overdue_days=30,
                                                  minimum_amount=1),
            'note':'Read-only; does not change debtor status, send notices or post payments'}


def imports_command(payload: dict) -> dict:
    definition=require_object(payload,'schema')
    columns=unpack(require_records(definition,'columns'),Column,
                   allowed={'name','kind','required','max_length','choices',
                            'negative_allowed','reference_dataset'})
    if set(definition)-{'schema_id','version','columns','unique_fields','sensitive_fields','allow_partial'}:
        raise DomainError('unknown import schema settings')
    contract=DatasetSchema(definition['schema_id'],definition['version'],columns,
                           tuple(definition.get('unique_fields',())),
                           frozenset(definition.get('sensitive_fields',())),
                           bool(definition.get('allow_partial',False)))
    csv_text=payload.get('csv_text')
    if not isinstance(csv_text,str):
        raise DomainError('csv_text required inside input JSON')
    references=require_object(payload,'reference_datasets')
    ref_ids={key:frozenset(value) for key,value in references.items()}
    batch=stage_csv(csv_text,contract,batch_id=payload['batch_id'],
                    submitted_by=payload['submitted_by'],
                    submitted_at=datetime.fromisoformat(payload['submitted_at']),
                    references=ref_ids)
    return {'module':'imports','summary':summarize_batch(batch),
            'note':'Staging preview only; no database mutation'}


COMMANDS={'network':network_command,'assets':asset_command,
          'district':district_command,'receivables':receivables_command,
          'imports':imports_command}


def json_safe(value: Any) -> Any:
    if isinstance(value,Decimal):
        return str(value)
    if isinstance(value,(date,datetime)):
        return value.isoformat()
    if is_dataclass(value):
        return json_safe(asdict(value))
    if isinstance(value,Mapping):
        return {str(key):json_safe(val) for key,val in value.items()}
    if isinstance(value,(tuple,list,set,frozenset)):
        return [json_safe(x) for x in value]
    return value


def main(argv=None) -> int:
    parser=argparse.ArgumentParser(description='Offline water-utility analysis (no DB writes)')
    parser.add_argument('analysis',choices=sorted(COMMANDS))
    parser.add_argument('--input',required=True,help='Reviewed JSON snapshot on the local filesystem')
    parser.add_argument('--output',help='Optional local report filename; do not publish customer data')
    args=parser.parse_args(argv)
    try:
        payload=read_input(args.input)
        report=COMMANDS[args.analysis](payload)
        result=json.dumps(json_safe(report),indent=2,ensure_ascii=True,sort_keys=True)+'\n'
        if args.output:
            path=Path(args.output)
            if path.is_symlink() or path.exists():
                raise DomainError('output target must be a new regular filename')
            path.write_text(result,encoding='utf-8')
            path.chmod(0o600)
        else:
            sys.stdout.write(result)
        return 0
    except (DomainError,KeyError,ValueError,TypeError,OSError) as exc:
        # Keep error output free of original input values (potential customer PII).
        sys.stderr.write('Water operations analysis failed: invalid input or incomplete evidence\n')
        return 2


if __name__=='__main__':
    raise SystemExit(main())
