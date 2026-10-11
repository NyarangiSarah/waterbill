"""Purchasing governance, supplier quotations and read-only three-way matching.

Each function performs deterministic analysis on evidence provided by a
caller. Nothing creates orders in ERP, reserves funds, or pays a supplier.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, decimal_number, identifier, money, unique_by


class RequestState(str, Enum):
    DRAFT = 'draft'
    TECHNICAL_REVIEW = 'technical_review'
    BUDGET_REVIEW = 'budget_review'
    APPROVED = 'approved'
    REJECTED = 'rejected'
    CANCELLED = 'cancelled'


@dataclass(frozen=True)
class PurchaseLine:
    line_id: str
    sku: str
    quantity: Decimal
    estimated_unit_price: Decimal
    description: str
    cost_centre: str

    def __post_init__(self):
        for name in ('line_id', 'sku', 'cost_centre'):
            identifier(getattr(self, name), name)
        if not self.description.strip():
            raise DomainError('item description required')
        object.__setattr__(self, 'quantity', decimal_number(self.quantity, field='quantity'))
        object.__setattr__(self, 'estimated_unit_price', money(self.estimated_unit_price))
        if self.quantity <= 0:
            raise DomainError('requested quantity must be positive')

    @property
    def estimated_amount(self) -> Decimal:
        return money(self.quantity * self.estimated_unit_price)


@dataclass(frozen=True)
class PurchaseRequest:
    request_id: str
    created_on: date
    requester_id: str
    currency: str
    lines: tuple[PurchaseLine, ...]
    justification_ref: str
    state: RequestState = RequestState.DRAFT
    technical_reviewer: str = ''
    budget_reviewer: str = ''
    decided_on: date | None = None

    def __post_init__(self):
        for name in ('request_id', 'requester_id', 'currency', 'justification_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'created_on', as_date(self.created_on))
        object.__setattr__(self, 'state', RequestState(self.state))
        if not self.lines:
            raise DomainError('empty purchase request')
        unique_by(self.lines, lambda line: line.line_id)
        if self.decided_on is not None:
            object.__setattr__(self, 'decided_on', as_date(self.decided_on))
            if self.decided_on < self.created_on:
                raise DomainError('review date predates request')

    @property
    def estimated_amount(self) -> Decimal:
        return money(sum((line.estimated_amount for line in self.lines), Decimal('0')))


@dataclass(frozen=True)
class ReviewEvent:
    event_id: str
    request_id: str
    actor_id: str
    occurred_on: date
    decision: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('event_id', 'request_id', 'actor_id', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'occurred_on', as_date(self.occurred_on))
        if self.decision not in {'submit', 'technical_pass', 'budget_pass',
                                 'reject', 'cancel'}:
            raise DomainError('unsupported purchase review action')


def transition_request(request: PurchaseRequest, event: ReviewEvent,
                       earlier_events: Iterable[ReviewEvent] = ()) -> PurchaseRequest:
    if event.request_id != request.request_id:
        raise DomainError('event targets different purchase request')
    if event.occurred_on < request.created_on:
        raise DomainError('review event predates creation')
    if any(e.event_id == event.event_id for e in earlier_events):
        raise DomainError('duplicate review event')
    if request.state in {RequestState.APPROVED, RequestState.CANCELLED, RequestState.REJECTED}:
        raise DomainError('terminal purchase request')
    if event.decision == 'submit' and request.state == RequestState.DRAFT:
        return replace_request(request, state=RequestState.TECHNICAL_REVIEW)
    if event.decision == 'technical_pass' and request.state == RequestState.TECHNICAL_REVIEW:
        if event.actor_id == request.requester_id:
            raise DomainError('requester may not review own technical need')
        return replace_request(request, state=RequestState.BUDGET_REVIEW,
                               technical_reviewer=event.actor_id)
    if event.decision == 'budget_pass' and request.state == RequestState.BUDGET_REVIEW:
        if event.actor_id in {request.requester_id, request.technical_reviewer}:
            raise DomainError('budget approver must be independent')
        return replace_request(request, state=RequestState.APPROVED,
                               budget_reviewer=event.actor_id, decided_on=event.occurred_on)
    if event.decision == 'reject' and request.state != RequestState.DRAFT:
        if event.actor_id == request.requester_id:
            raise DomainError('requester cannot reject submitted request')
        return replace_request(request, state=RequestState.REJECTED, decided_on=event.occurred_on)
    if event.decision == 'cancel' and event.actor_id == request.requester_id:
        return replace_request(request, state=RequestState.CANCELLED, decided_on=event.occurred_on)
    raise DomainError('invalid purchase review state transition')


def replace_request(request: PurchaseRequest, **changes) -> PurchaseRequest:
    from dataclasses import replace
    return replace(request, **changes)


@dataclass(frozen=True)
class SupplierQuote:
    quote_id: str
    request_id: str
    supplier_id: str
    submitted_on: date
    valid_until: date
    currency: str
    line_prices: tuple[tuple[str, Decimal], ...]
    lead_days: int
    warranty_months: int
    compliance_evidence: str
    conflict_declared: bool = False

    def __post_init__(self):
        for name in ('quote_id', 'request_id', 'supplier_id', 'currency'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'submitted_on', as_date(self.submitted_on))
        object.__setattr__(self, 'valid_until', as_date(self.valid_until))
        if self.valid_until < self.submitted_on:
            raise DomainError('quote expiry before submission')
        if not 0 <= self.lead_days <= 3650:
            raise DomainError('invalid lead time')
        if not 0 <= self.warranty_months <= 1200:
            raise DomainError('invalid warranty duration')
        seen = set()
        prices = []
        for line_id, price in self.line_prices:
            identifier(line_id, 'line_id')
            if line_id in seen:
                raise DomainError('duplicate quotation line')
            seen.add(line_id)
            prices.append((line_id, money(price, field='quoted_price')))
        object.__setattr__(self, 'line_prices', tuple(prices))
        if self.compliance_evidence:
            identifier(self.compliance_evidence, 'compliance_evidence')


@dataclass(frozen=True)
class QuoteReview:
    quote_id: str
    supplier_id: str
    total: Decimal | None
    price_score: Decimal | None
    lead_score: Decimal | None
    warranty_score: Decimal | None
    eligible: bool
    reasons: tuple[str, ...]


def compare_quotations(request: PurchaseRequest, quotes: Iterable[SupplierQuote],
                       as_of: date, *, price_weight: Decimal = Decimal('0.6'),
                       lead_weight: Decimal = Decimal('0.3'),
                       warranty_weight: Decimal = Decimal('0.1')) -> tuple[QuoteReview, ...]:
    """Produce transparent dimensions, not an automatic supplier award."""
    as_of = as_date(as_of)
    quotes = unique_by(quotes, lambda q: q.quote_id)
    suppliers = set()
    quote_prices = {}
    reasons_by_quote = {}
    for q in quotes:
        if q.supplier_id in suppliers:
            raise DomainError('multiple quotes from same supplier in one comparison')
        suppliers.add(q.supplier_id)
        reasons = []
        if q.request_id != request.request_id or q.currency != request.currency:
            reasons.append('SCOPE_OR_CURRENCY_MISMATCH')
        if q.valid_until < as_of:
            reasons.append('EXPIRED_QUOTE')
        if not q.compliance_evidence:
            reasons.append('MISSING_COMPLIANCE')
        if q.conflict_declared:
            reasons.append('CONFLICT_REQUIRES_REVIEW')
        prices = dict(q.line_prices)
        if set(prices) != {line.line_id for line in request.lines}:
            reasons.append('INCOMPLETE_PRICE_SCHEDULE')
        if any(v < 0 for v in prices.values()):
            reasons.append('NEGATIVE_UNIT_PRICE')
        if not reasons:
            quote_prices[q.quote_id] = money(sum((line.quantity * prices[line.line_id]
                                        for line in request.lines), Decimal('0')))
        reasons_by_quote[q.quote_id] = reasons
    eligible = [q for q in quotes if q.quote_id in quote_prices]
    lowest = min((quote_prices[q.quote_id] for q in eligible), default=Decimal('0'))
    shortest = min((q.lead_days for q in eligible), default=0)
    longest_warranty = max((q.warranty_months for q in eligible), default=0)
    results = []
    for q in sorted(quotes, key=lambda v: v.quote_id):
        total = quote_prices.get(q.quote_id)
        if total is None:
            results.append(QuoteReview(q.quote_id, q.supplier_id, None, None, None,
                                       None, False, tuple(reasons_by_quote[q.quote_id])))
            continue
        price_score = Decimal('100') if total == 0 else Decimal('100') * lowest / total
        lead_score = Decimal('100') if q.lead_days == 0 else Decimal('100') * Decimal(shortest) / q.lead_days
        warranty_score = (Decimal('100') if longest_warranty == 0 else
                          Decimal('100') * Decimal(q.warranty_months) / longest_warranty)
        results.append(QuoteReview(q.quote_id, q.supplier_id, total,
                                   price_score.quantize(Decimal('.01')),
                                   lead_score.quantize(Decimal('.01')),
                                   warranty_score.quantize(Decimal('.01')), True, ()))
    weights = [decimal_number(w, field='weight') for w in (price_weight, lead_weight, warranty_weight)]
    if sum(weights) != Decimal('1'):
        raise DomainError('quotation evaluation weights must sum to one')
    return tuple(results)


@dataclass(frozen=True)
class PurchaseOrderLine:
    order_line_id: str
    request_line_id: str
    quantity: Decimal
    unit_price: Decimal

    def __post_init__(self):
        identifier(self.order_line_id, 'order_line_id')
        identifier(self.request_line_id, 'request_line_id')
        object.__setattr__(self, 'quantity', decimal_number(self.quantity, field='quantity'))
        object.__setattr__(self, 'unit_price', money(self.unit_price))
        if self.quantity <= 0:
            raise DomainError('order quantity must be positive')


@dataclass(frozen=True)
class GoodsReceipt:
    receipt_id: str
    order_line_id: str
    quantity: Decimal
    accepted_quantity: Decimal
    received_on: date
    received_by: str
    inspected_by: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('receipt_id', 'order_line_id', 'received_by', 'inspected_by', 'evidence_ref'):
            identifier(getattr(self, name), name)
        if self.received_by == self.inspected_by:
            raise DomainError('receiving and inspection must use different actors')
        object.__setattr__(self, 'received_on', as_date(self.received_on))
        for name in ('quantity', 'accepted_quantity'):
            object.__setattr__(self, name, decimal_number(getattr(self, name), field=name))
        if self.accepted_quantity > self.quantity:
            raise DomainError('accepted quantity exceeds delivered quantity')


@dataclass(frozen=True)
class SupplierInvoiceLine:
    invoice_line_id: str
    order_line_id: str
    quantity: Decimal
    unit_price: Decimal
    tax: Decimal
    invoice_ref: str

    def __post_init__(self):
        for name in ('invoice_line_id', 'order_line_id', 'invoice_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'quantity', decimal_number(self.quantity, field='quantity'))
        object.__setattr__(self, 'unit_price', money(self.unit_price))
        object.__setattr__(self, 'tax', money(self.tax))
        if self.quantity <= 0:
            raise DomainError('invoice line quantity must be positive')


@dataclass(frozen=True)
class ThreeWayFinding:
    code: str
    order_line_id: str
    expected: Decimal
    actual: Decimal


@dataclass(frozen=True)
class ThreeWayMatch:
    findings: tuple[ThreeWayFinding, ...]
    accepted_receipts: Decimal
    invoiced_quantity: Decimal
    invoiced_gross: Decimal
    eligible_for_manual_review: bool


def three_way_match(order_lines: Sequence[PurchaseOrderLine],
                    receipts: Iterable[GoodsReceipt], invoices: Iterable[SupplierInvoiceLine],
                    *, unit_price_tolerance: Decimal = Decimal('0')) -> ThreeWayMatch:
    """Compare purchase order, inspected receipts, invoices, never release payment."""
    lines = unique_by(order_lines, lambda x: x.order_line_id)
    receipts = unique_by(receipts, lambda x: x.receipt_id)
    invoices = unique_by(invoices, lambda x: x.invoice_line_id)
    tolerance = decimal_number(unit_price_tolerance, field='unit_price_tolerance')
    known = {line.order_line_id: line for line in lines}
    received = defaultdict(lambda: Decimal('0'))
    invoiced = defaultdict(lambda: Decimal('0'))
    gross = Decimal('0')
    findings = []
    for receipt in receipts:
        if receipt.order_line_id not in known:
            findings.append(ThreeWayFinding('UNKNOWN_RECEIPT_LINE', receipt.order_line_id, Decimal('0'), receipt.quantity))
            continue
        received[receipt.order_line_id] += receipt.accepted_quantity
    for invoice in invoices:
        if invoice.order_line_id not in known:
            findings.append(ThreeWayFinding('UNKNOWN_INVOICE_LINE', invoice.order_line_id, Decimal('0'), invoice.quantity))
            continue
        invoiced[invoice.order_line_id] += invoice.quantity
        gross += money(invoice.quantity * invoice.unit_price) + invoice.tax
        order_line = known[invoice.order_line_id]
        if abs(invoice.unit_price - order_line.unit_price) > tolerance:
            findings.append(ThreeWayFinding('PRICE_MISMATCH', invoice.order_line_id,
                                            order_line.unit_price, invoice.unit_price))
    for line in lines:
        if received[line.order_line_id] > line.quantity:
            findings.append(ThreeWayFinding('OVER_RECEIPT', line.order_line_id,
                                            line.quantity, received[line.order_line_id]))
        if invoiced[line.order_line_id] > received[line.order_line_id]:
            findings.append(ThreeWayFinding('UNRECEIVED_INVOICE', line.order_line_id,
                                            received[line.order_line_id], invoiced[line.order_line_id]))
        if invoiced[line.order_line_id] > line.quantity:
            findings.append(ThreeWayFinding('OVER_INVOICE', line.order_line_id,
                                            line.quantity, invoiced[line.order_line_id]))
    return ThreeWayMatch(tuple(findings), sum(received.values(), Decimal('0')),
                         sum(invoiced.values(), Decimal('0')), money(gross), not findings)
