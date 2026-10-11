"""Typed parsing, decimal arithmetic, date normalization and immutable records."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from enum import Enum
from typing import Any, Iterable, Mapping
import re

CENT = Decimal('0.01')
LITRE = Decimal('0.001')

class DomainError(ValueError):
    """User-supplied domain input is inconsistent or unsupported."""

class Severity(str, Enum):
    INFO = 'info'
    WARNING = 'warning'
    ERROR = 'error'
    CRITICAL = 'critical'

@dataclass(frozen=True)
class Finding:
    code: str
    severity: Severity
    record_id: str
    message: str
    field: str = ''


def decimal_number(value: Any, *, field: str, negative: bool = False) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise DomainError(f'{field}: expected decimal number')
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise DomainError(f'{field}: invalid decimal') from exc
    if not number.is_finite():
        raise DomainError(f'{field}: non-finite decimal')
    if not negative and number < 0:
        raise DomainError(f'{field}: negative value')
    return number


def money(value: Any, field: str = 'money', negative: bool = False) -> Decimal:
    return decimal_number(value, field=field, negative=negative).quantize(CENT, rounding=ROUND_HALF_UP)


def volume(value: Any, field: str = 'volume', negative: bool = False) -> Decimal:
    return decimal_number(value, field=field, negative=negative).quantize(LITRE, rounding=ROUND_HALF_UP)


def as_date(value: Any, field: str = 'date') -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        raise DomainError(f'{field}: expected ISO date')
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise DomainError(f'{field}: expected YYYY-MM-DD') from exc


def as_utc(value: datetime, field: str = 'timestamp') -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise DomainError(f'{field}: timezone required')
    return value.astimezone(timezone.utc)


def identifier(value: Any, field: str = 'identifier') -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9:_./-]{0,127}', value):
        raise DomainError(f'{field}: invalid identifier')
    return value


def bounded_int(value: Any, *, field: str, low: int = 0, high: int = 10**9) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise DomainError(f'{field}: outside allowed integer range')
    return value


def unique_by(records: Iterable[Any], key) -> tuple[Any, ...]:
    seen = set()
    result = []
    for record in records:
        k = key(record)
        if k in seen:
            raise DomainError(f'duplicate key: {k}')
        seen.add(k)
        result.append(record)
    return tuple(result)


def required_keys(record: Mapping[str, Any], fields: Iterable[str]) -> None:
    missing = [name for name in fields if name not in record]
    if missing:
        raise DomainError('missing fields: ' + ', '.join(missing))


def clamp_decimal(value: Decimal, low: Decimal, high: Decimal) -> Decimal:
    if low > high:
        raise DomainError('reversed clamp bounds')
    return max(low, min(high, value))


def safe_ratio(numerator: Decimal, denominator: Decimal) -> Decimal | None:
    if denominator == 0:
        return None
    return numerator / denominator
