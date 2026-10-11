"""Read-only, replayable accounts-receivable analysis for water invoices.

No function in this module creates a receipt, changes an invoice, submits a
payment plan, or instructs disconnection. Inputs must originate from verified
financial records; results are advisory management views only.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import Enum
from typing import Iterable, Mapping, Sequence

from .common import DomainError, as_date, bounded_int, identifier, money, unique_by


class ReceivableStatus(str, Enum):
    ISSUED = 'issued'
    DISPUTED = 'disputed'
    CANCELLED = 'cancelled'
    WRITTEN_OFF = 'written_off'


class ReceiptStatus(str, Enum):
    VERIFIED = 'verified'
    REVERSED = 'reversed'
    PENDING = 'pending'


@dataclass(frozen=True)
class Receivable:
    invoice_id: str
    customer_id: str
    branch_id: str
    issued_on: date
    due_on: date
    currency: str
    principal: Decimal
    tax: Decimal = Decimal('0')
    carried_forward: Decimal = Decimal('0')
    status: ReceivableStatus = ReceivableStatus.ISSUED
    original_evidence_id: str = ''

    def __post_init__(self):
        for name in ('invoice_id','customer_id','branch_id','currency'):
            identifier(getattr(self,name),name)
        object.__setattr__(self,'issued_on',as_date(self.issued_on))
        object.__setattr__(self,'due_on',as_date(self.due_on))
        if self.due_on < self.issued_on:
            raise DomainError('invoice due date predates issuance')
        for name in ('principal','tax','carried_forward'):
            object.__setattr__(self,name,money(getattr(self,name),field=name))
        object.__setattr__(self,'status',ReceivableStatus(self.status))
        if self.original_evidence_id:
            identifier(self.original_evidence_id,'original_evidence_id')

    @property
    def new_charges(self) -> Decimal:
        """Exclude earlier carried balance to avoid duplicate recognition."""
        return self.principal + self.tax

    @property
    def printed_total(self) -> Decimal:
        return self.new_charges + self.carried_forward


@dataclass(frozen=True)
class AppliedReceipt:
    allocation_id: str
    receipt_id: str
    invoice_id: str
    applied_on: date
    amount: Decimal
    status: ReceiptStatus
    evidence_ref: str

    def __post_init__(self):
        for name in ('allocation_id','receipt_id','invoice_id','evidence_ref'):
            identifier(getattr(self,name),name)
        object.__setattr__(self,'applied_on',as_date(self.applied_on))
        object.__setattr__(self,'amount',money(self.amount))
        if self.amount <= 0:
            raise DomainError('receipt allocation must be positive')
        object.__setattr__(self,'status',ReceiptStatus(self.status))


@dataclass(frozen=True)
class CustomerDispute:
    dispute_id: str
    invoice_id: str
    opened_on: date
    evidence_ref: str
    disputed_amount: Decimal
    closed_on: date | None = None
    resolution: str = ''

    def __post_init__(self):
        for name in ('dispute_id','invoice_id','evidence_ref'):
            identifier(getattr(self,name),name)
        object.__setattr__(self,'opened_on',as_date(self.opened_on))
        if self.closed_on is not None:
            object.__setattr__(self,'closed_on',as_date(self.closed_on))
            if self.closed_on < self.opened_on:
                raise DomainError('dispute resolved before opening')
            if self.resolution not in {'withdrawn','adjusted','confirmed','referred'}:
                raise DomainError('closed dispute needs recognized resolution')
        elif self.resolution:
            raise DomainError('unclosed dispute cannot have final resolution')
        object.__setattr__(self,'disputed_amount',money(self.disputed_amount))
        if self.disputed_amount <= 0:
            raise DomainError('disputed amount must be positive')


@dataclass(frozen=True)
class InvoicePosition:
    invoice_id: str
    customer_id: str
    branch_id: str
    currency: str
    new_charges: Decimal
    verified_allocations: Decimal
    reversed_allocations: Decimal
    outstanding: Decimal
    undisputed_outstanding: Decimal
    disputed_outstanding: Decimal
    days_overdue: int
    bucket: str
    flags: tuple[str, ...]


@dataclass(frozen=True)
class AgingBreakdown:
    scope: str
    branch_id: str
    currency: str
    current: Decimal
    days_1_30: Decimal
    days_31_60: Decimal
    days_61_90: Decimal
    days_91_plus: Decimal
    disputed: Decimal
    total: Decimal
    customers: int
    invoices: int


@dataclass(frozen=True)
class Instalment:
    sequence: int
    due_on: date
    amount: Decimal
    running_paid: Decimal
    remaining: Decimal


@dataclass(frozen=True)
class PaymentPlanPreview:
    customer_id: str
    currency: str
    principal: Decimal
    schedule: tuple[Instalment, ...]
    months: int
    interest: Decimal
    warning: str


def validate_positions(invoices: Iterable[Receivable], receipts: Iterable[AppliedReceipt],
                       disputes: Iterable[CustomerDispute]) -> None:
    invoice_map = {row.invoice_id: row for row in unique_by(invoices,lambda x:x.invoice_id)}
    allocations = unique_by(receipts,lambda x:x.allocation_id)
    unique_by(disputes,lambda x:x.dispute_id)
    for receipt in allocations:
        invoice = invoice_map.get(receipt.invoice_id)
        if invoice is None:
            raise DomainError('allocation references missing invoice')
        if receipt.applied_on < invoice.issued_on:
            raise DomainError('allocation predates invoice issuance')
    for dispute in disputes:
        invoice = invoice_map.get(dispute.invoice_id)
        if invoice is None:
            raise DomainError('dispute references missing invoice')
        if dispute.opened_on < invoice.issued_on:
            raise DomainError('dispute predates invoice issuance')
    # The same receipt could appear on several invoices legitimately, but a
    # repeated allocation ID is never legitimate. Cross-ledger receipt totals
    # must be independently checked against the authoritative receipt table.


def age_bucket(days_overdue: int) -> str:
    if days_overdue <= 0:
        return 'current'
    if days_overdue <= 30:
        return '1_30'
    if days_overdue <= 60:
        return '31_60'
    if days_overdue <= 90:
        return '61_90'
    return '91_plus'


def open_disputed_amount(invoice_id: str, disputes: Sequence[CustomerDispute],
                         as_of: date) -> Decimal:
    outstanding = [row.disputed_amount for row in disputes
                   if row.invoice_id == invoice_id and row.opened_on <= as_of
                   and (row.closed_on is None or row.closed_on > as_of)]
    return sum(outstanding,Decimal('0'))


def invoice_positions(invoices: Sequence[Receivable], receipts: Sequence[AppliedReceipt],
                      disputes: Sequence[CustomerDispute], *, as_of: date) -> tuple[InvoicePosition, ...]:
    as_of = as_date(as_of)
    validate_positions(invoices,receipts,disputes)
    by_invoice = defaultdict(list)
    for receipt in receipts:
        if receipt.applied_on <= as_of:
            by_invoice[receipt.invoice_id].append(receipt)
    rows = []
    for invoice in sorted(invoices,key=lambda x:(x.issued_on,x.invoice_id)):
        if invoice.issued_on > as_of:
            continue
        flags = []
        if invoice.carried_forward:
            flags.append('CARRY_FORWARD_NOT_DUPLICATED')
        applied = sum((r.amount for r in by_invoice[invoice.invoice_id]
                       if r.status == ReceiptStatus.VERIFIED),Decimal('0'))
        reversal = sum((r.amount for r in by_invoice[invoice.invoice_id]
                        if r.status == ReceiptStatus.REVERSED),Decimal('0'))
        # A reversal recorded as its own status offsets a previously verified
        # amount; if the source uses a different convention, quarantine it.
        if reversal > applied:
            raise DomainError(f'{invoice.invoice_id}: reversals exceed confirmed credits')
        net = applied - reversal
        if net > invoice.new_charges:
            raise DomainError(f'{invoice.invoice_id}: allocations exceed new charges')
        outstanding = invoice.new_charges - net
        if invoice.status == ReceivableStatus.CANCELLED:
            if net:
                flags.append('CANCELLED_INVOICE_WITH_PAYMENT')
            flags.append('CANCELLED_REQUIRES_CREDIT_MEMO_EVIDENCE')
        if invoice.status == ReceivableStatus.WRITTEN_OFF:
            flags.append('WRITE_OFF_REQUIRES_LEDGER_CONFIRMATION')
        dispute = open_disputed_amount(invoice.invoice_id,disputes,as_of)
        if dispute > outstanding:
            flags.append('DISPUTED_AMOUNT_EXCEEDS_BALANCE')
        dispute = min(dispute,outstanding)
        days = max(0,(as_of-invoice.due_on).days)
        rows.append(InvoicePosition(invoice.invoice_id, invoice.customer_id,
                                    invoice.branch_id,invoice.currency,invoice.new_charges,
                                    applied,reversal,outstanding,outstanding-dispute,
                                    dispute,days,age_bucket(days),tuple(flags)))
    return tuple(rows)


def aging_report(positions: Sequence[InvoicePosition], *,
                 by: str = 'branch') -> tuple[AgingBreakdown, ...]:
    if by not in {'branch','customer','all'}:
        raise DomainError('unknown aging grouping')
    positions = unique_by(positions,lambda x:x.invoice_id)
    grouped = defaultdict(list)
    for row in positions:
        scope = row.branch_id if by == 'branch' else row.customer_id if by == 'customer' else 'ALL'
        grouped[(scope,row.currency)].append(row)
    summaries = []
    for (scope,currency),rows in sorted(grouped.items()):
        values = {bucket:Decimal('0') for bucket in ('current','1_30','31_60','61_90','91_plus')}
        for row in rows:
            values[row.bucket] += row.outstanding
        summaries.append(AgingBreakdown(
            by, scope, currency, values['current'],values['1_30'],values['31_60'],
            values['61_90'],values['91_plus'],sum((r.disputed_outstanding for r in rows),Decimal('0')),
            sum((r.outstanding for r in rows),Decimal('0')),
            len({r.customer_id for r in rows}),len(rows)))
    return tuple(summaries)


def delinquency_queue(positions: Sequence[InvoicePosition], *, minimum_overdue_days: int,
                      minimum_amount: Decimal, include_disputed: bool = False) -> tuple[dict, ...]:
    bounded_int(minimum_overdue_days,field='minimum_overdue_days',low=0,high=36500)
    threshold = money(minimum_amount)
    buckets = defaultdict(lambda:{'uncontested':Decimal('0'),'disputed':Decimal('0'),
                                'oldest_days':0,'invoices':set()})
    for row in unique_by(positions,lambda x:x.invoice_id):
        if row.days_overdue < minimum_overdue_days:
            continue
        state = buckets[(row.customer_id,row.currency)]
        state['uncontested'] += row.undisputed_outstanding
        state['disputed'] += row.disputed_outstanding
        state['oldest_days'] = max(state['oldest_days'],row.days_overdue)
        state['invoices'].add(row.invoice_id)
    out = []
    for (customer,currency),item in buckets.items():
        score_amount = item['uncontested'] + item['disputed'] if include_disputed else item['uncontested']
        if score_amount < threshold or score_amount <= 0:
            continue
        out.append({'customer_id':customer,'currency':currency,
                    'uncontested':item['uncontested'],'disputed':item['disputed'],
                    'age_days':item['oldest_days'],'invoices':tuple(sorted(item['invoices'])),
                    'action':'MANUAL_REVIEW_ONLY',
                    'privacy_note':'No automatic suspension, collection or customer contact'})
    return tuple(sorted(out,key=lambda r:(-r['age_days'],-r['uncontested'],r['customer_id'])))


def hypothetical_payment_plan(customer_id: str, currency: str, principal: Decimal,
                             start: date, *, months: int,
                             monthly_interest_rate: Decimal = Decimal('0'),
                             minimum_installment: Decimal = Decimal('0')) -> PaymentPlanPreview:
    identifier(customer_id,'customer_id')
    identifier(currency,'currency')
    start = as_date(start)
    outstanding = money(principal)
    minimum = money(minimum_installment)
    bounded_int(months,field='months',low=1,high=120)
    rate = Decimal(str(monthly_interest_rate))
    if not rate.is_finite() or not Decimal('0') <= rate <= Decimal('0.5'):
        raise DomainError('unsupported monthly interest rate')
    if outstanding == 0:
        raise DomainError('payment plan requires positive principal')
    accumulated_interest = Decimal('0')
    schedule = []
    paid = Decimal('0')
    for index in range(1,months+1):
        interest = money(outstanding*rate)
        accumulated_interest += interest
        outstanding += interest
        installment = money(outstanding/(months-index+1))
        if index < months and installment < minimum:
            installment = minimum
        installment = min(installment,outstanding)
        if installment <= 0:
            raise DomainError('invalid installment schedule')
        outstanding -= installment
        paid += installment
        # Avoid month-end rollover via explicit civil-date clamping.
        year = start.year + (start.month-1+index)//12
        month = (start.month-1+index)%12+1
        if month == 12:
            first_next = date(year+1,1,1)
        else:
            first_next = date(year,month+1,1)
        due = min(date(year,month,1)+timedelta(days=start.day-1),first_next-timedelta(days=1))
        schedule.append(Instalment(index,due,installment,paid,outstanding))
    if outstanding != Decimal('0'):
        raise DomainError('payment plan failed to amortize')
    return PaymentPlanPreview(customer_id,currency,money(principal),tuple(schedule),
                              months,accumulated_interest,
                              'Illustrative only; terms and customer protections require approval')


def reconcile_ar_totals(positions: Sequence[InvoicePosition], reported_opening: Decimal,
                        *, write_offs: Decimal = Decimal('0'),
                        adjustments: Decimal = Decimal('0')) -> dict:
    invoices = unique_by(positions,lambda x:x.invoice_id)
    opening = money(reported_opening)
    write_offs = money(write_offs)
    adjustments = money(adjustments,negative=True)
    charges = sum((r.new_charges for r in invoices),Decimal('0'))
    paid = sum((r.verified_allocations-r.reversed_allocations for r in invoices),Decimal('0'))
    closing = opening+charges-paid-write_offs+adjustments
    actual = sum((r.outstanding for r in invoices),Decimal('0'))
    difference = actual-closing
    return {'reported_opening':opening,'new_charges':charges,'net_allocations':paid,
            'write_offs':write_offs,'adjustments':adjustments,'derived_closing':closing,
            'observed_positions':actual,'difference':difference,
            'balanced':difference==Decimal('0'),
            'note':'Must reconcile opening, credit notes, write-offs and allocated balances to GL'}
