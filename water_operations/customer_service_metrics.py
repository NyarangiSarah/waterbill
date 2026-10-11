"""Customer service analytics with explicit SLA calendars and privacy guards.

The service desk supplies case, action and holiday evidence. Results are
read-only performance indicators, not determinations of staff negligence.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import Iterable, Mapping, Sequence

from .common import DomainError, as_date, as_utc, identifier, unique_by


class InteractionChannel(str, Enum):
    PHONE = 'phone'
    EMAIL = 'email'
    OFFICE = 'office'
    SMS = 'sms'
    WEB = 'web'
    COMMUNITY = 'community'


@dataclass(frozen=True)
class ServiceTicket:
    ticket_id: str
    customer_ref: str
    branch_id: str
    type_code: str
    opened_at: datetime
    channel: InteractionChannel
    severity: str
    consent_for_callback: bool = False
    vulnerability_flag: bool = False

    def __post_init__(self):
        for field in ('ticket_id', 'customer_ref', 'branch_id', 'type_code'):
            identifier(getattr(self, field), field)
        object.__setattr__(self, 'opened_at', as_utc(self.opened_at))
        object.__setattr__(self, 'channel', InteractionChannel(self.channel))
        if self.severity not in {'routine', 'high', 'urgent'}:
            raise DomainError('unsupported service severity')


@dataclass(frozen=True)
class TicketAction:
    action_id: str
    ticket_id: str
    occurred_at: datetime
    actor_id: str
    kind: str
    evidence_ref: str
    note_category: str = ''

    def __post_init__(self):
        for field in ('action_id', 'ticket_id', 'actor_id', 'evidence_ref'):
            identifier(getattr(self, field), field)
        object.__setattr__(self, 'occurred_at', as_utc(self.occurred_at))
        if self.kind not in {'assigned', 'responded', 'onsite', 'escalated',
                             'resolved', 'customer_confirmed', 'reopened', 'withdrawn'}:
            raise DomainError('unsupported customer ticket action')
        if self.note_category:
            identifier(self.note_category, 'note_category')


@dataclass(frozen=True)
class SlaPolicy:
    policy_id: str
    branch_id: str
    ticket_type: str
    severity: str
    effective_on: date
    response_business_hours: int
    resolution_business_hours: int
    workday_start_hour: int = 8
    workday_end_hour: int = 17
    weekdays: tuple[int, ...] = (0, 1, 2, 3, 4)
    timezone_offset_hours: int = 3

    def __post_init__(self):
        for name in ('policy_id', 'branch_id', 'ticket_type'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        if self.severity not in {'routine', 'high', 'urgent'}:
            raise DomainError('unknown policy severity')
        if not 0 < self.response_business_hours <= self.resolution_business_hours <= 10000:
            raise DomainError('invalid SLA hour thresholds')
        if not 0 <= self.workday_start_hour < self.workday_end_hour <= 24:
            raise DomainError('invalid service working hours')
        if not self.weekdays or len(set(self.weekdays)) != len(self.weekdays):
            raise DomainError('duplicate or absent working weekdays')
        if any(day not in range(7) for day in self.weekdays):
            raise DomainError('working weekdays outside 0..6')
        if not -12 <= self.timezone_offset_hours <= 14:
            raise DomainError('unsupported local time zone offset')


@dataclass(frozen=True)
class TicketSla:
    ticket_id: str
    response_due: datetime
    resolution_due: datetime
    first_response: datetime | None
    resolved_at: datetime | None
    response_breached: bool | None
    resolution_breached: bool | None
    reopened_count: int
    status: str
    findings: tuple[str, ...]


def _working_hours_between(start: datetime, end: datetime, policy: SlaPolicy,
                           holidays: set[date]) -> Decimal:
    """Exact overlap of UTC interval and each local business-hour window."""
    if end < start:
        raise DomainError('negative time interval')
    offset = timedelta(hours=policy.timezone_offset_hours)
    local_start = start + offset
    local_end = end + offset
    cursor = local_start.date()
    total_seconds = Decimal('0')
    if (local_end.date() - cursor).days > 4000:
        raise DomainError('SLA calculation exceeds supported horizon')
    while cursor <= local_end.date():
        if cursor.weekday() in policy.weekdays and cursor not in holidays:
            midnight = datetime(cursor.year, cursor.month, cursor.day, tzinfo=timezone.utc)
            day_start = midnight + timedelta(hours=policy.workday_start_hour)
            day_end = midnight + timedelta(hours=policy.workday_end_hour)
            overlap_start = max(local_start, day_start)
            overlap_end = min(local_end, day_end)
            if overlap_end > overlap_start:
                total_seconds += Decimal(str((overlap_end - overlap_start).total_seconds()))
        cursor += timedelta(days=1)
    return total_seconds / Decimal('3600')


def sla_due(start: datetime, business_hours: int, policy: SlaPolicy,
            holidays: Iterable[date] = ()) -> datetime:
    start = as_utc(start)
    if not 1 <= business_hours <= 10000:
        raise DomainError('invalid SLA target hours')
    holidays = {as_date(h) for h in holidays}
    day_hours = policy.workday_end_hour - policy.workday_start_hour
    max_days = (business_hours // day_hours + 1) * 7 + len(holidays) + 21
    if max_days > 5000:
        raise DomainError('SLA target exceeds supported scheduling horizon')
    # Iterate discrete daily working blocks, not every minute or hour.
    tz_offset = timedelta(hours=policy.timezone_offset_hours)
    local_start = start + tz_offset
    remaining = Decimal(business_hours)
    for d in range(max_days):
        cursor = local_start.date() + timedelta(days=d)
        if cursor.weekday() not in policy.weekdays or cursor in holidays:
            continue
        midnight = datetime(cursor.year, cursor.month, cursor.day, tzinfo=timezone.utc)
        begin = max(local_start, midnight + timedelta(hours=policy.workday_start_hour))
        end = midnight + timedelta(hours=policy.workday_end_hour)
        if begin >= end:
            continue
        capacity = Decimal(str((end - begin).total_seconds())) / Decimal('3600')
        if remaining <= capacity:
            return begin + timedelta(seconds=float(remaining * 3600)) - tz_offset
        remaining -= capacity
    raise DomainError('could not calculate SLA deadline')


def applicable_policy(ticket: ServiceTicket, policies: Iterable[SlaPolicy]) -> SlaPolicy:
    relevant = [p for p in policies if p.branch_id == ticket.branch_id
                and p.ticket_type == ticket.type_code and p.severity == ticket.severity
                and p.effective_on <= ticket.opened_at.date()]
    if not relevant:
        raise DomainError('no applicable explicit SLA policy')
    latest_date = max(p.effective_on for p in relevant)
    latest = [p for p in relevant if p.effective_on == latest_date]
    if len(latest) != 1:
        raise DomainError('ambiguous SLA policy at effective date')
    return latest[0]


def analyze_ticket(ticket: ServiceTicket, actions: Iterable[TicketAction],
                   policies: Iterable[SlaPolicy], as_of: datetime,
                   holidays: Iterable[date] = ()) -> TicketSla:
    as_of = as_utc(as_of)
    if ticket.opened_at > as_of:
        raise DomainError('service ticket opened in the future')
    actions = unique_by(actions, lambda a: a.action_id)
    actions = sorted(actions, key=lambda a: (a.occurred_at, a.action_id))
    if any(a.ticket_id != ticket.ticket_id for a in actions):
        raise DomainError('ticket action assigned to different ticket')
    if any(a.occurred_at < ticket.opened_at or a.occurred_at > as_of for a in actions):
        raise DomainError('ticket action outside review window')
    policy = applicable_policy(ticket, policies)
    response_due = sla_due(ticket.opened_at, policy.response_business_hours, policy, holidays)
    resolution_due = sla_due(ticket.opened_at, policy.resolution_business_hours, policy, holidays)
    responded = None
    resolved = None
    reopened = 0
    withdrawn = False
    findings = []
    for action in actions:
        if action.kind == 'responded' and responded is None:
            responded = action.occurred_at
        if action.kind == 'resolved':
            if resolved is not None:
                findings.append('DUPLICATE_RESOLUTION')
            resolved = action.occurred_at
        if action.kind == 'reopened':
            if resolved is None:
                findings.append('REOPEN_WITHOUT_RESOLUTION')
            resolved = None
            reopened += 1
        if action.kind == 'customer_confirmed' and resolved is None:
            findings.append('CONFIRMATION_WITHOUT_RESOLUTION')
        if action.kind == 'withdrawn':
            withdrawn = True
    status = 'withdrawn' if withdrawn else 'resolved' if resolved else 'open'
    response_breached = ((responded or as_of) > response_due)
    resolution_breached = ((resolved or as_of) > resolution_due)
    if responded is None and as_of < response_due:
        response_breached = False
    if resolved is None and as_of < resolution_due:
        resolution_breached = False
    return TicketSla(ticket.ticket_id, response_due, resolution_due, responded, resolved,
                     response_breached, resolution_breached, reopened, status, tuple(findings))


@dataclass(frozen=True)
class ServiceScorecard:
    scope_id: str
    tickets: int
    closed: int
    open: int
    response_breaches: int
    resolution_breaches: int
    reopened: int
    response_on_time_percent: Decimal | None
    resolution_on_time_percent: Decimal | None
    privacy_suppressed: bool
    severe_open: int


def aggregate_service(tickets: Iterable[ServiceTicket], assessments: Iterable[TicketSla],
                      *, group_by: str = 'branch', min_group_size: int = 5) -> tuple[ServiceScorecard, ...]:
    tickets = unique_by(tickets, lambda t: t.ticket_id)
    assessments = unique_by(assessments, lambda r: r.ticket_id)
    if group_by not in {'branch', 'type', 'channel', 'severity'}:
        raise DomainError('unsupported service analytics dimension')
    if not 2 <= min_group_size <= 1000:
        raise DomainError('invalid small-group suppression threshold')
    lookup = {r.ticket_id: r for r in assessments}
    if set(lookup) != {t.ticket_id for t in tickets}:
        raise DomainError('every ticket needs one complete SLA assessment')
    groups = defaultdict(list)
    for ticket in tickets:
        value = {'branch': ticket.branch_id, 'type': ticket.type_code,
                 'channel': ticket.channel.value, 'severity': ticket.severity}[group_by]
        groups[value].append(ticket)
    output = []
    for scope, rows in sorted(groups.items()):
        n = len(rows)
        privacy_suppressed = n < min_group_size
        records = [lookup[t.ticket_id] for t in rows]
        closed = sum(r.status == 'resolved' for r in records)
        response_breach = sum(r.response_breached is True for r in records)
        resolution_breach = sum(r.resolution_breached is True for r in records)
        if privacy_suppressed:
            output.append(ServiceScorecard(scope, n, closed, n - closed, 0, 0,
                                           0, None, None, True, 0))
            continue
        pct = Decimal('100') / Decimal(n)
        output.append(ServiceScorecard(scope, n, closed, n - closed,
                                       response_breach, resolution_breach,
                                       sum(r.reopened_count for r in records),
                                       (Decimal(n - response_breach) * pct).quantize(Decimal('.01')),
                                       (Decimal(n - resolution_breach) * pct).quantize(Decimal('.01')),
                                       False, sum(t.severity == 'urgent' and lookup[t.ticket_id].status == 'open'
                                                  for t in rows)))
    return tuple(output)


def repeated_contact_alerts(tickets: Sequence[ServiceTicket],
                            *, within_days: int = 14, threshold: int = 3) -> tuple[tuple[str, str, int], ...]:
    if not 1 <= within_days <= 365 or not 2 <= threshold <= 100:
        raise DomainError('invalid repeat-contact settings')
    tickets = unique_by(tickets, lambda t: t.ticket_id)
    grouped = defaultdict(list)
    for ticket in tickets:
        grouped[(ticket.customer_ref, ticket.type_code)].append(ticket.opened_at)
    alerts = []
    for (customer, kind), timestamps in sorted(grouped.items()):
        timestamps.sort()
        worst = 0
        left = 0
        for right, observed in enumerate(timestamps):
            while observed - timestamps[left] > timedelta(days=within_days):
                left += 1
            worst = max(worst, right - left + 1)
        if worst >= threshold:
            alerts.append((customer, kind, worst))
    return tuple(alerts)
