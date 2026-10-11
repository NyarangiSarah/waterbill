"""Exercise the public offline CLI dispatch, not only internal helpers."""
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
import tempfile

import pytest
from scripts.waterops_cli import (
    read_input,network_command,asset_command,district_command,
    receivables_command,imports_command,json_safe,main,
)
from water_operations.common import DomainError


def test_cli_network_command(capsys,tmp_path):
    payload={'junctions':[{'junction_id':'S','kind':'source'},
                          {'junction_id':'C','kind':'customer','demand_weight':'3'}],
             'links':[{'link_id':'L1','first':'S','second':'C','length_m':'10'}]}
    source=tmp_path/'net.json'
    source.write_text(json.dumps(payload))
    assert main(['network','--input',str(source)])==0
    answer=json.loads(capsys.readouterr().out)
    assert answer['unsupplied']['estimated_demand_weight']=='0'
    assert answer['vulnerable_link_ids']==['L1']


def test_cli_network_denies_unknown_input(capsys,tmp_path):
    source=tmp_path/'broken.json'
    source.write_text(json.dumps({'junctions':[{'junction_id':'A'}],
                                  'links':[{'link_id':'E','first':'A','second':'B','length_m':10}]}))
    assert main(['network','--input',str(source)])==2
    assert 'invalid input or incomplete evidence' in capsys.readouterr().err


def test_cli_asset_analysis():
    data={'assets':[{'asset_id':'A','kind':'meter','zone_id':'Z',
                     'installed_on':'2020-01-01','replacement_cost':'1000',
                     'planned_life_years':10,'criticality':1}],
          'as_of':'2026-10-10','inspection_intervals':{'meter':365},
          'maintenance_budget':'2000'}
    result=asset_command(data)
    assert result['portfolio'].active_assets==1
    assert result['maintenance_proposals']
    assert result['proposed_spend']<=2000


def test_cli_district_analysis():
    data={'districts':[{'district_id':'Z','name':'Zone Z'}],
          'boundaries':[{'meter_id':'B','district_id':'Z','kind':'import',
                         'in_service_from':'2020-01-01'}],
          'readings':[{'observation_id':'R','meter_id':'B','period_start':'2026-09-01',
                       'period_end':'2026-10-01','measured_m3':'100',
                       'verified':True,'estimated':False,'evidence_ref':'E'}],
          'customers':[{'record_id':'C','district_id':'Z','period_start':'2026-09-01',
                        'period_end':'2026-10-01','billed_m3':'80','verified':True}],
          'start':'2026-09-01','end':'2026-10-01'}
    result=district_command(data)
    assert result['balances'][0].water_not_accounted==20


def test_cli_receivables_excludes_carry_forward():
    data={'invoices':[{'invoice_id':'I1','customer_id':'C','branch_id':'B',
                       'issued_on':'2026-01-01','due_on':'2026-02-01','currency':'KES',
                       'principal':'80','carried_forward':'100'}],
          'as_of':'2026-10-10'}
    report=receivables_command(data)
    assert report['aging'][0].total==80


def test_cli_import_preview_is_read_only():
    data={'schema':{'schema_id':'METER','version':1,'columns':[
        {'name':'meter','kind':'identifier'}, {'name':'reading','kind':'decimal'}],
        'unique_fields':['meter']},
        'csv_text':'meter,reading\nM1,12\n','batch_id':'B1',
        'submitted_by':'U1','submitted_at':'2026-10-10T08:00:00+00:00'}
    report=imports_command(data)
    assert report['summary']['accepted']==1
    assert report['summary']['status']=='staged'


def test_cli_serialization_has_no_object_reprs():
    payload={'value':Decimal('3.5'),'day':date(2026,10,10),
             'set':frozenset({'a','b'})}
    safe=json_safe(payload)
    assert safe['value']=='3.5'
    assert json.dumps(safe)


def test_cli_rejects_symlink_and_nonjson(tmp_path):
    original=tmp_path/'original.json'
    original.write_text('broken')
    linked=tmp_path/'alias'
    linked.symlink_to(original)
    with pytest.raises(DomainError):
        read_input(str(linked))
    with pytest.raises(DomainError):
        read_input(str(original))


def test_cli_output_permissions_and_refuses_overwrite(tmp_path):
    src=tmp_path/'input.json'
    src.write_text(json.dumps({'junctions':[{'junction_id':'S','kind':'source'}], 'links':[]}))
    output=tmp_path/'out.json'
    assert main(['network','--input',str(src),'--output',str(output)])==0
    assert output.stat().st_mode & 0o077==0
    assert main(['network','--input',str(src),'--output',str(output)])==2
