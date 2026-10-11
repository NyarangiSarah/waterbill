"""Real business invariants for advisory finance, water-loss, and dispatch logic."""
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import pytest

from water_operations.common import DomainError
from water_operations.receivables_analysis import (
    Receivable,AppliedReceipt,CustomerDispute,ReceivableStatus,ReceiptStatus,
    invoice_positions,aging_report,delinquency_queue,hypothetical_payment_plan,
    reconcile_ar_totals,
)
from water_operations.district_metering import (
    District,BoundaryMeter,IntervalObservation,CustomerVolume,BoundaryKind,
    district_ancestors,validate_hierarchy,select_observations,district_balance,
    compare_districts,rolling_loss_signal,
)
from water_operations.field_dispatch import (
    Qualification,Crew,Shift,FieldJob,JobPriority,eligible_crew,crew_valid_skills,
    propose_dispatch,detect_shift_conflicts,detect_member_conflicts,
    verify_dispatch_plan,dispatch_utilization,
)

T=datetime(2026,10,10,8,tzinfo=timezone.utc)
D=date(2026,10,10)


def invoices():
    return [Receivable('INV1','C1','B1',date(2026,1,1),date(2026,2,1),'KES',100,16,80),
            Receivable('INV2','C1','B1',date(2026,2,1),date(2026,3,1),'KES',50,8,116)]


def test_receivables_carry_forward_not_double_counted():
    applied=[AppliedReceipt('AL1','RE1','INV1',date(2026,2,15),50,'verified','E1')]
    rows=invoice_positions(invoices(),applied,(),as_of=D)
    assert rows[0].new_charges == 116
    assert rows[0].outstanding == 66
    assert rows[1].new_charges == 58
    assert sum(r.new_charges for r in rows)==174
    assert aging_report(rows)[0].days_91_plus==124


def test_receivables_dispute_flags_and_reversal():
    receipts=[AppliedReceipt('A1','R1','INV1',date(2026,2,15),50,ReceiptStatus.VERIFIED,'E1'),
              AppliedReceipt('A2','R1','INV1',date(2026,3,1),30,ReceiptStatus.REVERSED,'E2')]
    disputes=[CustomerDispute('DS1','INV1',date(2026,4,1),'CASE1',30)]
    rows=invoice_positions(invoices(),receipts,disputes,as_of=D)
    assert rows[0].outstanding==96
    assert rows[0].disputed_outstanding==30
    queue=delinquency_queue(rows,minimum_overdue_days=120,minimum_amount=1)
    assert queue[0]['uncontested']==124
    assert queue[0]['disputed']==30


def test_receivables_reject_invalid_reversal_and_duplicate():
    with pytest.raises(DomainError):
        invoice_positions(invoices(),
                          [AppliedReceipt('A1','R1','INV1',D,10,'reversed','E')],(),as_of=D)
    with pytest.raises(DomainError):
        invoice_positions(invoices(),
                          [AppliedReceipt('A1','R1','INV1',D,10,'verified','E')]*2,(),as_of=D)


def test_payment_plan_amortizes_and_audit_differentiates_gl():
    preview=hypothetical_payment_plan('C1','KES',100,date(2026,1,31),months=4,
                                       monthly_interest_rate=Decimal('0.01'))
    assert preview.schedule[-1].remaining==0
    assert preview.schedule[-1].running_paid==preview.principal+preview.interest
    rows=invoice_positions(invoices(),(),(),as_of=D)
    assert not reconcile_ar_totals(rows,100)['balanced']
    with pytest.raises(DomainError):
        hypothetical_payment_plan('C1','KES',10,D,months=3,monthly_interest_rate=Decimal('NaN'))


def dma():
    district=District('DMA1','Eastern meter zone')
    boundaries=[BoundaryMeter('M1','DMA1','import',date(2020,1,1)),
                BoundaryMeter('M2','DMA1','export',date(2020,1,1))]
    readings=[IntervalObservation('O1','M1',date(2026,9,1),date(2026,10,1),100,True,False,'E1'),
              IntervalObservation('O2','M2',date(2026,9,1),date(2026,10,1),10,True,False,'E2')]
    usage=[CustomerVolume('R1','DMA1',date(2026,9,1),date(2026,10,1),70,True,10)]
    return district,boundaries,readings,usage


def test_dma_balance_and_missing_sensor():
    district,boundaries,readings,usage=dma()
    balance=district_balance(district,boundaries,readings,usage,
                              start=date(2026,9,1),end=date(2026,10,1))
    assert balance.net_input==90
    assert balance.water_not_accounted==10
    assert balance.non_revenue_fraction==Decimal(10)/Decimal(90)
    assert compare_districts([balance])[0]['status']=='REVIEWED_ESTIMATE'
    incomplete=district_balance(district,boundaries,readings[:-1],usage,
                                start=date(2026,9,1),end=date(2026,10,1))
    assert incomplete.water_not_accounted is None
    assert 'M2' in incomplete.missing_boundary_meters


def test_dma_unverified_and_ambiguous_reads_are_excluded():
    district,boundaries,readings,usage=dma()
    bad=replace(readings[0],estimated=True,verified=False)
    report=select_observations(boundaries,[bad,readings[1]],date(2026,9,1),date(2026,10,1))
    assert report[0]['status']=='ESTIMATED_INTERVAL'
    with pytest.raises(DomainError):
        validate_hierarchy((District('X','a','Y'),District('Y','b','X')))
    validate_hierarchy((District('TOP','top'),District('CHILD','child','TOP')))
    assert district_ancestors('CHILD',(District('TOP','top'),District('CHILD','child','TOP')))==('TOP',)


def test_dma_rising_loss_signal():
    district,boundaries,readings,usage=dma()
    rows=[]
    for i,charged in enumerate([80,78,76,30],1):
        starts=date(2026,i,1)
        end=date(2026,i+1,1)
        rs=[replace(readings[0],observation_id=f'A{i}',period_start=starts,period_end=end),
            replace(readings[1],observation_id=f'B{i}',period_start=starts,period_end=end)]
        customers=[CustomerVolume(f'C{i}','DMA1',starts,end,charged,True)]
        rows.append(district_balance(district,boundaries,rs,customers,start=starts,end=end))
    signals=rolling_loss_signal(rows,window=3,increase_threshold=Decimal('0.1'))
    assert 'POTENTIAL_LOSS_INCREASE' in [signal['code'] for signal in signals]


def crews_and_jobs():
    skill=Qualification('PIPE_REPAIR',T-timedelta(days=10),T+timedelta(days=10),'CERT1')
    crew=Crew('CREW1','SUP1',('A','B'),(skill,),'ZONE1',8,'truck')
    shift=Shift('SHIFT1','CREW1',T,T+timedelta(hours=8),'SUP1')
    job=FieldJob('JOB1','ZONE1',T,'high',('PIPE_REPAIR',),2,T,T+timedelta(hours=7),2,'truck')
    return crew,shift,job


def test_dispatch_assigns_qualified_crew():
    crew,shift,job=crews_and_jobs()
    plan=propose_dispatch((job,),(crew,),(shift,))
    assert len(plan.assignments)==1
    assert plan.assignments[0].crew_id=='CREW1'
    assert plan.assignments[0].human_approval_required
    assert not verify_dispatch_plan(plan,(job,),(crew,),(shift,))
    assert dispatch_utilization(plan,(shift,))[0]['utilization']==Decimal('0.25')


def test_dispatch_denies_expired_skill():
    crew,shift,job=crews_and_jobs()
    expired=replace(crew,qualifications=(replace(crew.qualifications[0],expires_at=T-timedelta(days=1)),))
    assert not eligible_crew(job,expired,shift)[0]
    plan=propose_dispatch((job,),(expired,),(shift,))
    assert plan.unassigned[0][1]=='NO_ELIGIBLE_AVAILABLE_CREW'


def test_dispatch_detects_double_booking():
    crew,shift,job=crews_and_jobs()
    second_crew=replace(crew,crew_id='CREW2')
    second_shift=replace(shift,shift_id='SHIFT2',crew_id='CREW2')
    assert detect_member_conflicts((crew,second_crew),(shift,second_shift))
    plan=propose_dispatch((job,),(crew,second_crew),(shift,second_shift))
    assert plan.conflicts
    assert not plan.assignments


def test_dispatch_unknown_travel_fails_closed():
    crew,shift,job=crews_and_jobs()
    different_zone=replace(job,zone_id='ZONE2')
    assert not propose_dispatch((different_zone,),(crew,),(shift,)).assignments
    plan=propose_dispatch((different_zone,),(crew,),(shift,),
                          travel_minutes_by_zone={('ZONE1','ZONE2'):30})
    assert len(plan.assignments)==1


def test_dispatch_never_auto_dispatches_public_safety_case():
    crew,shift,job=crews_and_jobs()
    unsafe=replace(job,public_safety_review_required=True)
    plan=propose_dispatch((unsafe,),(crew,),(shift,))
    assert plan.unassigned[0][1]=='SAFETY_REVIEW_REQUIRED'
