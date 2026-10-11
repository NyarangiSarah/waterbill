"""Privacy-aware outbound notification previews for service and billing events.

This module does not send SMS, email or push notifications. Consent, quiet
hours, lawful basis and channel capabilities must be verified at send time by
an independent provider integration. No secrets or customer contact values
are included in the preview result.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from hashlib import sha256
from string import Formatter
from typing import Iterable, Mapping, Sequence
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .common import DomainError, as_utc, identifier, unique_by


@dataclass(frozen=True)
class Consent:
    account_ref: str
    channel: str
    category: str
    granted: bool
    effective_at: datetime
    expires_at: datetime | None
    evidence_ref: str

    def __post_init__(self):
        for name in ('account_ref','channel','category','evidence_ref'):
            identifier(getattr(self,name),name)
        object.__setattr__(self,'effective_at',as_utc(self.effective_at))
        if self.expires_at is not None:
            object.__setattr__(self,'expires_at',as_utc(self.expires_at))
            if self.expires_at<=self.effective_at:
                raise DomainError('consent expiry precedes grant date')
        if self.channel not in {'sms','email','push','postal'}:
            raise DomainError('unsupported messaging channel')


@dataclass(frozen=True)
class NotificationTemplate:
    template_id: str
    version: int
    category: str
    locale: str
    channel: str
    subject: str
    body: str
    allowed_fields: frozenset[str]
    high_priority: bool = False

    def __post_init__(self):
        for name in ('template_id','category','locale','channel'):
            identifier(getattr(self,name),name)
        if not isinstance(self.version,int) or self.version<1:
            raise DomainError('template version must be >= 1')
        if not self.body.strip() or len(self.body)>2000:
            raise DomainError('template body cannot be empty/oversized')
        if len(self.subject)>200:
            raise DomainError('template subject too long')
        if self.channel not in {'sms','email','push','postal'}:
            raise DomainError('unsupported notification channel')
        for field in self.allowed_fields:
            identifier(field,'template_field')
        try:
            expressions=[field for _,field,_,_ in Formatter().parse(self.body+self.subject) if field]
        except ValueError as exc:
            raise DomainError('template formatting invalid') from exc
        if any(not field.isidentifier() for field in expressions):
            raise DomainError('attribute/index expressions prohibited in templates')
        if set(expressions)-self.allowed_fields:
            raise DomainError('template uses field outside allowlist')


@dataclass(frozen=True)
class DeliveryPolicy:
    channel: str
    timezone_name: str
    quiet_start: time
    quiet_end: time
    max_per_day: int
    debounce_minutes: int
    permissible_categories: frozenset[str]

    def __post_init__(self):
        identifier(self.channel,'channel')
        try:
            ZoneInfo(self.timezone_name)
        except (KeyError,ZoneInfoNotFoundError) as exc:
            raise DomainError('invalid delivery time zone') from exc
        if not 0<=self.max_per_day<=100:
            raise DomainError('max_per_day out of range')
        if not 0<=self.debounce_minutes<=10080:
            raise DomainError('debounce_minutes out of range')
        for category in self.permissible_categories:
            identifier(category,'permissible_category')


@dataclass(frozen=True)
class NotificationIntent:
    intent_id: str
    account_ref: str
    channel: str
    template_id: str
    template_version: int
    category: str
    event_id: str
    created_at: datetime
    preferred_at: datetime
    variables: Mapping[str,str]

    def __post_init__(self):
        for name in ('intent_id','account_ref','channel','template_id','category','event_id'):
            identifier(getattr(self,name),name)
        object.__setattr__(self,'created_at',as_utc(self.created_at))
        object.__setattr__(self,'preferred_at',as_utc(self.preferred_at))
        if self.preferred_at<self.created_at:
            raise DomainError('preferred send time precedes creation')
        if not isinstance(self.template_version,int) or self.template_version<1:
            raise DomainError('invalid requested template version')
        for key,value in self.variables.items():
            identifier(key,'variable_key')
            if not isinstance(value,str) or len(value)>200:
                raise DomainError('template variable must be short plain text')


@dataclass(frozen=True)
class DeliveryRecord:
    delivery_id: str
    intent_id: str
    event_id: str
    account_ref: str
    channel: str
    category: str
    attempted_at: datetime
    status: str

    def __post_init__(self):
        for name in ('delivery_id','intent_id','event_id','account_ref','channel','category'):
            identifier(getattr(self,name),name)
        object.__setattr__(self,'attempted_at',as_utc(self.attempted_at))
        if self.status not in {'sent','delivered','failed','suppressed'}:
            raise DomainError('unsupported delivery status')


@dataclass(frozen=True)
class DeliveryDecision:
    intent_id: str
    decision: str
    earliest_at: datetime | None
    template_version: int
    content_fingerprint: str
    reasons: tuple[str, ...]
    requires_provider_authorization: bool = True


def effective_consent(intents_account: str, channel: str, category: str,
                      at: datetime, grants: Sequence[Consent]) -> Consent | None:
    at=as_utc(at)
    eligible=[grant for grant in grants if grant.account_ref==intents_account
              and grant.channel==channel and grant.category==category
              and grant.effective_at<=at and (grant.expires_at is None or at<grant.expires_at)]
    if not eligible:
        return None
    if len({(g.effective_at,g.evidence_ref) for g in eligible}) != len(eligible):
        raise DomainError('duplicate indistinguishable consent record')
    return max(eligible,key=lambda g:(g.effective_at,g.evidence_ref))


def is_quiet(local: datetime, policy: DeliveryPolicy) -> bool:
    value=local.time().replace(tzinfo=None)
    if policy.quiet_start==policy.quiet_end:
        return False
    if policy.quiet_start<policy.quiet_end:
        return policy.quiet_start<=value<policy.quiet_end
    return value>=policy.quiet_start or value<policy.quiet_end


def next_allowed_time(utc_at: datetime, policy: DeliveryPolicy,
                      *, maximum_wait_days: int=4) -> datetime | None:
    utc_at=as_utc(utc_at)
    zone=ZoneInfo(policy.timezone_name)
    # Minute-by-minute scan handles DST folds without constructing impossible
    # local civil times. Bound the scan to protect from unbounded work.
    for minutes in range(maximum_wait_days*24*60+1):
        candidate=utc_at+timedelta(minutes=minutes)
        if not is_quiet(candidate.astimezone(zone),policy):
            return candidate
    return None


def render_template(template: NotificationTemplate,
                    values: Mapping[str,str]) -> tuple[str,str]:
    if set(values)-template.allowed_fields:
        raise DomainError('message values outside allowlisted variables')
    normalized={}
    for field in template.allowed_fields:
        value=values.get(field)
        if value is None or not isinstance(value,str) or len(value)>200:
            raise DomainError('missing or invalid template variable')
        # Treat variables as plain text; never interpret them as markup.
        if any(ord(c)<32 for c in value):
            raise DomainError('control character in message variable')
        normalized[field]=value
    try:
        return template.subject.format_map(normalized),template.body.format_map(normalized)
    except (KeyError,ValueError) as exc:
        raise DomainError('template rendering failed') from exc


def plan_notification(intent: NotificationIntent,
                     templates: Sequence[NotificationTemplate],
                     policy: DeliveryPolicy,
                     consents: Sequence[Consent],
                     history: Sequence[DeliveryRecord], *,
                     now: datetime) -> DeliveryDecision:
    now=as_utc(now)
    choices=[t for t in templates if t.template_id==intent.template_id
             and t.version==intent.template_version]
    if len(choices)!=1:
        raise DomainError('unknown or ambiguous notification template revision')
    template=choices[0]
    if (template.channel,template.category)!=(intent.channel,intent.category):
        raise DomainError('intent channel/category mismatch')
    if policy.channel!=intent.channel:
        raise DomainError('delivery policy channel mismatch')
    if intent.category not in policy.permissible_categories:
        raise DomainError('category not enabled for delivery')
    subject,body=render_template(template,intent.variables)
    # Content fingerprints intentionally do not retain personal values in the
    # decision record, though a digest is not a substitute for data protection.
    fingerprint=sha256((subject+'\n'+body).encode('utf-8')).hexdigest()
    reasons=[]
    consent=effective_consent(intent.account_ref,intent.channel,intent.category,now,consents)
    if consent is None or not consent.granted:
        reasons.append('MISSING_OR_REVOKED_CONSENT')
    previous=[record for record in history if record.account_ref==intent.account_ref
              and record.channel==intent.channel and record.category==intent.category
              and record.attempted_at<=now]
    if any(record.event_id==intent.event_id and record.status in {'sent','delivered'} for record in previous):
        reasons.append('EVENT_ALREADY_NOTIFIED')
    latest=max((record.attempted_at for record in previous
                if record.status in {'sent','delivered'}),default=None)
    if latest and now-latest<timedelta(minutes=policy.debounce_minutes):
        reasons.append('DEBOUNCE_WINDOW_ACTIVE')
    zone=ZoneInfo(policy.timezone_name)
    today=now.astimezone(zone).date()
    messages_today=sum(1 for record in previous if record.status in {'sent','delivered'}
                       and record.attempted_at.astimezone(zone).date()==today)
    if messages_today>=policy.max_per_day:
        reasons.append('DAILY_MESSAGE_LIMIT_REACHED')
    earliest=next_allowed_time(max(now,intent.preferred_at),policy)
    if earliest is None:
        reasons.append('NO_ALLOWED_SEND_WINDOW')
    # Even urgent templates remain subject to explicit consent and quiet-hour
    # policy; emergency overrides must be implemented by a separate lawful gateway.
    decision='SUPPRESS' if reasons else 'SCHEDULE'
    return DeliveryDecision(intent.intent_id,decision,earliest if not reasons else None,
                            template.version,fingerprint,tuple(reasons))


def summarize_delivery(records: Iterable[DeliveryRecord], *,
                       smallest_public_cell: int = 5) -> tuple[dict, ...]:
    if not isinstance(smallest_public_cell,int) or not 1<=smallest_public_cell<=100:
        raise DomainError('invalid reporting suppression threshold')
    unique_by(records,lambda row:row.delivery_id)
    groups=defaultdict(lambda:defaultdict(int))
    for record in records:
        groups[(record.channel,record.category)][record.status]+=1
    output=[]
    for (channel,category),statuses in sorted(groups.items()):
        total=sum(statuses.values())
        output.append({'channel':channel,'category':category,
                       'total':total if total>=smallest_public_cell else None,
                       'statuses':{name:count if count>=smallest_public_cell else None
                                   for name,count in sorted(statuses.items())},
                       'suppressed':total<smallest_public_cell})
    return tuple(output)
