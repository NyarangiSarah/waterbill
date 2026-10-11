from dataclasses import replace
from datetime import datetime, timedelta, time, timezone
from decimal import Decimal
import pytest

from water_operations.common import DomainError
from water_operations.bulk_ingestion import (
    Column,DatasetSchema,parse_value,stage_csv,approve_batch,preview_release,
    compare_imports,summarize_batch,
)
from water_operations.notification_planning import (
    Consent,NotificationTemplate,DeliveryPolicy,NotificationIntent,DeliveryRecord,
    plan_notification,next_allowed_time,effective_consent,render_template,
    summarize_delivery,
)

T=datetime(2026,10,10,8,tzinfo=timezone.utc)


def schema(partial=False):
    return DatasetSchema('METER_DIRECTORY',1,
                         (Column('meter_id','identifier'),Column('district','identifier',reference_dataset='districts'),
                          Column('capacity','decimal'),Column('active','boolean')),
                         ('meter_id',),allow_partial=partial)


def stage(contents=None, partial=False):
    return stage_csv(contents or 'meter_id,district,capacity,active\nM1,Z1,12.1,true\nM2,Z1,8.3,false\n',
                     schema(partial),batch_id='BATCH1',submitted_by='IMPORTER',submitted_at=T,
                     references={'districts':frozenset({'Z1'})})


def two_reviews(batch):
    batch=approve_batch(batch,approver='REVIEWER1',evidence_ref='E1',at=T,
                        expected_digest=batch.normalized_sha256)
    return approve_batch(batch,approver='REVIEWER2',evidence_ref='E2',at=T,
                         expected_digest=batch.normalized_sha256)


def test_bulk_exact_schema_and_independent_approval():
    batch=stage()
    assert summarize_batch(batch)['accepted']==2
    approved=two_reviews(batch)
    preview=preview_release(approved,schema())
    assert preview.accepted_rows==2
    assert preview.approval_status=='TWO_PERSON_REVIEW_COMPLETE'
    assert preview_release(approved,schema(),current_record_keys={('M1',)}).accepted_rows==1
    with pytest.raises(DomainError):
        approve_batch(batch,approver='IMPORTER',evidence_ref='E',at=T,
                      expected_digest=batch.normalized_sha256)


def test_bulk_duplicate_and_unknown_reference():
    duplicate=stage('meter_id,district,capacity,active\nM1,Z1,1,true\nM1,Z1,3,true\n')
    assert summarize_batch(duplicate)['rejected']==1
    with pytest.raises(DomainError):
        preview_release(two_reviews(duplicate),schema())
    assert preview_release(two_reviews(duplicate),schema(partial=True)).accepted_rows==1
    broken=stage('meter_id,district,capacity,active\nM1,UNVERIFIED,1,true\nM2,Z1,3,true\n')
    assert broken.rows[0].accepted is False
    assert broken.rows[1].accepted is True


@pytest.mark.parametrize('contents', [
    'meter_id,meter_id,capacity,active\nM1,Z1,2,true\n',
    'meter_id,district,capacity,active\n',
    'meter_id,district,capacity,active\nM1,Z1,"unclosed,true\n',
])
def test_bulk_malformed_csv(contents):
    with pytest.raises(DomainError):
        stage(contents)


def test_bulk_surplus_cells_are_quarantined():
    batch=stage('meter_id,district,capacity,active\nM1,Z1,2,true,extra\n')
    assert batch.rows[0].accepted is False
    assert batch.findings[0].code=='MALFORMED_CSV'


def test_bulk_value_validation_and_batch_comparison():
    with pytest.raises(DomainError):
        parse_value('=2+3',Column('label','text'))
    with pytest.raises(DomainError):
        parse_value('NaN',Column('x','decimal'))
    original=stage()
    changed=stage('meter_id,district,capacity,active\nM1,Z1,12.1,true\nM3,Z1,10,true\n')
    comparison=compare_imports(original,replace(changed,batch_id='BATCH2'))
    assert comparison['new']==1 and comparison['removed']==1


def notification():
    template=NotificationTemplate('OUTAGE1',1,'outage','en','sms','',
                                  'Water service notice for {zone}: {status}',
                                  frozenset({'zone','status'}))
    policy=DeliveryPolicy('sms','Africa/Nairobi',time(21,0),time(6,0),2,30,
                          frozenset({'outage'}))
    intent=NotificationIntent('INT1','ACC1','sms','OUTAGE1',1,'outage','OUTAGE-E1',
                              T,T,{'zone':'Z1','status':'interruption'})
    consent=Consent('ACC1','sms','outage',True,T-timedelta(days=1),None,'C1')
    return template,policy,intent,consent


def test_notification_requires_granted_consent():
    template,policy,intent,grant=notification()
    planned=plan_notification(intent,(template,),policy,(grant,),(),now=T)
    assert planned.decision=='SCHEDULE'
    assert planned.requires_provider_authorization
    assert planned.content_fingerprint
    suppressed=plan_notification(intent,(template,),policy,(),(),now=T)
    assert 'MISSING_OR_REVOKED_CONSENT' in suppressed.reasons


def test_notification_retry_and_duplicate_blocked():
    template,policy,intent,grant=notification()
    history=[DeliveryRecord('DEL1','INT1','OUTAGE-E1','ACC1','sms','outage',T,'sent')]
    decision=plan_notification(intent,(template,),policy,(grant,),history,
                               now=T+timedelta(minutes=2))
    assert 'EVENT_ALREADY_NOTIFIED' in decision.reasons
    assert 'DEBOUNCE_WINDOW_ACTIVE' in decision.reasons


def test_notification_quiet_hours_nairobi():
    template,policy,intent,grant=notification()
    quiet=T+timedelta(hours=17) # 04:00 Nairobi next day
    earliest=next_allowed_time(quiet,policy)
    assert earliest is not None and earliest>quiet
    assert earliest.astimezone(__import__('zoneinfo').ZoneInfo('Africa/Nairobi')).hour==6


def test_notification_template_rejects_expression_injection():
    with pytest.raises(DomainError):
        NotificationTemplate('X',1,'outage','en','sms','',
                             'Hello {user.__class__}',frozenset({'user'}))
    template,policy,intent,grant=notification()
    with pytest.raises(DomainError):
        render_template(template,{'zone':'Z','status':'hello\nworld'})
    assert effective_consent('ACC1','sms','outage',T,(grant,)).granted


def test_notification_summary_small_cell_suppression():
    records=[DeliveryRecord('DEL1','INT1','E1','ACC1','sms','outage',T,'sent')]
    assert summarize_delivery(records,smallest_public_cell=5)[0]['total'] is None
    assert summarize_delivery(records,smallest_public_cell=1)[0]['total']==1
