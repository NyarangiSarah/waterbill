from datetime import datetime, timedelta, timezone
from decimal import Decimal
from dataclasses import replace
import pytest

from water_operations.common import DomainError
from water_operations.outage_management import (
    Outage, OutageState, OutageEvidence, advance, add_evidence,
    outage_audit, build_notice, find_outage_collisions, impact_of_outage, restoration_kpis,
)
from water_operations.network_graph import Junction, Link, Network
from water_operations.water_quality import (
    AnalytePolicy, Sample, SampleMatrix, CustodyEvent, LaboratoryResult,
    ReviewState, SamplingSite, audit_custody, review_sample,
    authorize_release, sample_schedule, summarize_quality, custody_digest,
)

T = datetime(2026, 10, 10, 8, tzinfo=timezone.utc)


def outage():
    return Outage('OUT1','Planned repair of distribution link', 'ZONE1','CREATOR',
                  T, T+timedelta(hours=5), ('L1',))


def evidence(kind, event_id, actor='REVIEWER'):
    return OutageEvidence(event_id, actor, T, kind, event_id, True)


def test_outage_requires_independent_approval_and_notice():
    o = outage()
    with pytest.raises(DomainError):
        advance(o, transition_id='EV1',actor_id='CREATOR',reviewer_id='CREATOR',
                at=T,next_state=OutageState.APPROVED,reason='Own approval')
    with pytest.raises(DomainError):
        advance(o, transition_id='EV1',actor_id='REVIEWER',reviewer_id='REVIEWER',
                at=T,next_state=OutageState.APPROVED,reason='No permit')
    o = add_evidence(o, evidence('permit','P1'))
    o = advance(o,transition_id='E1',actor_id='REVIEWER',reviewer_id='REVIEWER',
                at=T,next_state=OutageState.APPROVED,reason='Permit verified')
    with pytest.raises(DomainError):
        advance(o,transition_id='E2',actor_id='REVIEWER',at=T,
                next_state=OutageState.ANNOUNCED, reason='Need notice')
    o = add_evidence(o,evidence('public_notice','P2'))
    o = advance(o,transition_id='E2',actor_id='REVIEWER',at=T,
                next_state=OutageState.ANNOUNCED, reason='Notice issued')
    assert build_notice(o, lead_hours=24, audience='ZONE1').expected_end > T
    assert outage_audit(o).approvals_complete


def test_outage_restoration_requires_quality_and_pressure():
    o = add_evidence(outage(),evidence('permit','P1'))
    o = advance(o,transition_id='E1',actor_id='REVIEWER',reviewer_id='REVIEWER',at=T,
                next_state=OutageState.APPROVED,reason='Permit accepted')
    o = add_evidence(o,evidence('public_notice','P2'))
    o = advance(o,transition_id='E2',actor_id='REVIEWER',at=T,
                next_state=OutageState.ANNOUNCED,reason='Notice approved')
    o = advance(o,transition_id='E3',actor_id='CREW',at=T,
                next_state=OutageState.ACTIVE,reason='Crew is on site')
    with pytest.raises(DomainError):
        advance(o,transition_id='E4',actor_id='CREW',at=T,
                next_state=OutageState.PRESSURE_CHECK,reason='No flow proof')
    o = add_evidence(o,evidence('flow_isolated','P3'))
    o = advance(o,transition_id='E4',actor_id='CREW',at=T,
                next_state=OutageState.PRESSURE_CHECK,reason='Isolation confirmed')
    o = add_evidence(o,evidence('pressure_test','P4'))
    o = advance(o,transition_id='E5',actor_id='REVIEWER',at=T,
                next_state=OutageState.QUALITY_CHECK,reason='Pressure assessed')
    with pytest.raises(DomainError):
        advance(o,transition_id='E6',actor_id='REVIEWER',at=T,
                next_state=OutageState.RESTORED,reason='No quality proof')
    o = add_evidence(o,evidence('water_quality_clearance','P5'))
    o = add_evidence(o,evidence('restoration_confirmed','P6'))
    o = advance(o,transition_id='E6',actor_id='REVIEWER',at=T,
                next_state=OutageState.RESTORED,reason='Independent clearance')
    assert not outage_audit(o).open_findings
    assert restoration_kpis((o,),T-timedelta(hours=1),T+timedelta(days=1))['restored'] == 1


def test_outage_collisions_and_network_impact():
    o = outage()
    overlap = replace(o,outage_id='OUT2',planned_start=T+timedelta(hours=1),
                      planned_end=T+timedelta(hours=6))
    assert find_outage_collisions((o,overlap))[0].severity == 'critical'
    n = Network((Junction('S','source'),Junction('C','customer',10)),(Link('L1','S','C',1),))
    assert impact_of_outage(n,o).estimated_demand_weight == 10


def sample():
    return Sample('S1','SITE1',T,'COLLECTOR','treated','grab','SEAL1')


def policy():
    return AnalytePolicy('PARAM1','mg_l',0,5,'METHOD1',Decimal('0.1'),48,T-timedelta(days=2),'POLICY1')


def lab(value, qualifier='measured'):
    return LaboratoryResult('L1','S1','PARAM1',value,'mg_l',T+timedelta(hours=2),
                            'METHOD1','LAB1','ANALYST1',qualifier)


def custody():
    return (CustodyEvent('C1','S1',T+timedelta(minutes=3),
                         'COLLECTOR','COURIER',True,'transfer','FIELD'),
            CustodyEvent('C2','S1',T+timedelta(minutes=50),
                         'COURIER','LAB1',True,'receipt','LAB'))


def test_quality_release_requires_independent_clean_review():
    reviewed = review_sample(sample(), (lab(3),), custody(), (policy(),),
                             at=T+timedelta(hours=3))
    assert reviewed.state == ReviewState.ANALYSED
    with pytest.raises(DomainError):
        authorize_release(reviewed,'ANALYST1',('ANALYST1',))
    assert authorize_release(reviewed,'REVIEWER',('ANALYST1',)).state == ReviewState.RELEASED


def test_quality_alert_and_chain_of_custody():
    high = review_sample(sample(),(lab(7),),custody(),(policy(),),at=T+timedelta(hours=3))
    assert high.needs_independent_action
    assert 'INTERNAL_UPPER_BOUND' in [finding.code for finding in high.findings]
    with pytest.raises(DomainError):
        authorize_release(high,'REVIEWER',('ANALYST1',))
    bad_custody = custody()[:-1] + (replace(custody()[-1],seal_confirmed=False),)
    assert 'UNVERIFIED_SEAL' in [finding.code for finding in audit_custody(sample(),bad_custody,as_of=T+timedelta(hours=3))]
    assert custody_digest(sample(),custody()) != custody_digest(sample(),bad_custody)


def test_quality_schedule_and_suppression():
    site = SamplingSite('SITE1','Z1',SampleMatrix.TREATED,5)
    report = sample_schedule((site,), (sample(),), at=T+timedelta(days=9),
                             frequency_days={5:7})
    assert report[0]['overdue']
    high = review_sample(sample(),(lab(7),),custody(),(policy(),),at=T+timedelta(hours=3))
    summary = summarize_quality((high,),suppress_small_groups=5)
    assert summary['finding_counts']['INTERNAL_UPPER_BOUND'] is None


@pytest.mark.parametrize('bad', [
    lambda: policy().__class__('X','mg_l',4,2,'M',0,2,T,'ID'),
    lambda: Sample('S','SITE',T,'U','unknown','grab','SEAL'),
    lambda: lab(None),
    lambda: Sample('S','SITE',datetime(2026,10,1),'U','treated','grab','SEAL'),
])
def test_quality_rejects_bad_data(bad):
    with pytest.raises(DomainError):
        bad()
