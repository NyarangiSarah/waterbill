"""Schema-controlled operational data sharing, batch attestations and checksums.

Transport credentials and request authorization are outside this offline code.
No dataset is imported into WaterBill's live billing database by these tools.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Iterable, Mapping, Sequence

from .common import DomainError, as_date, as_utc, identifier, unique_by


@dataclass(frozen=True)
class ExchangeField:
    name: str
    kind: str
    required: bool
    personally_identifying: bool
    max_length: int = 128

    def __post_init__(self):
        identifier(self.name, 'column_name')
        if self.kind not in {'identifier', 'integer', 'decimal', 'date', 'boolean', 'text'}:
            raise DomainError('unsupported exchange column kind')
        if not 1 <= self.max_length <= 10000:
            raise DomainError('invalid maximum column width')


@dataclass(frozen=True)
class ExchangeSchema:
    schema_id: str
    version: int
    owner_system: str
    fields: tuple[ExchangeField, ...]
    primary_key: tuple[str, ...]
    approval_evidence: str
    effective_on: date

    def __post_init__(self):
        for name in ('schema_id', 'owner_system', 'approval_evidence'):
            identifier(getattr(self, name), name)
        if not 1 <= self.version <= 1000000:
            raise DomainError('schema version must be positive')
        object.__setattr__(self, 'effective_on', as_date(self.effective_on))
        if not self.fields:
            raise DomainError('exchange schema requires fields')
        unique_by(self.fields, lambda field: field.name)
        if not self.primary_key or not set(self.primary_key) <= {f.name for f in self.fields}:
            raise DomainError('primary key must reference defined exchange fields')


@dataclass(frozen=True)
class ExchangeBatch:
    batch_id: str
    schema_id: str
    schema_version: int
    producer_id: str
    produced_at: datetime
    expected_rows: int
    payload_sha256: str
    consent_evidence: str
    purpose_ref: str

    def __post_init__(self):
        for name in ('batch_id', 'schema_id', 'producer_id', 'purpose_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'produced_at', as_utc(self.produced_at))
        if not 0 <= self.expected_rows <= 1_000_000:
            raise DomainError('invalid exchange row count')
        if len(self.payload_sha256) != 64 or any(c not in '0123456789abcdef' for c in self.payload_sha256):
            raise DomainError('exchange payload digest must be SHA-256 hex')


@dataclass(frozen=True)
class RowViolation:
    row_number: int
    field: str
    code: str


@dataclass(frozen=True)
class ExchangeResult:
    batch_id: str
    row_count: int
    accepted_count: int
    rejected_count: int
    violations: tuple[RowViolation, ...]
    valid: bool
    lineage_digest: str
    contains_personal_data: bool


def _validate_cell(field: ExchangeField, text: str) -> str | None:
    if not text:
        return 'REQUIRED_VALUE_MISSING' if field.required else None
    if len(text) > field.max_length:
        return 'FIELD_LENGTH_EXCEEDED'
    if field.kind == 'identifier':
        try:
            identifier(text, field.name)
        except DomainError:
            return 'INVALID_IDENTIFIER'
    elif field.kind == 'integer':
        if not text.isdecimal():
            return 'INVALID_INTEGER'
    elif field.kind == 'decimal':
        try:
            value = Decimal(text)
        except Exception:
            return 'INVALID_DECIMAL'
        if not value.is_finite():
            return 'INVALID_DECIMAL'
    elif field.kind == 'date':
        try:
            date.fromisoformat(text)
        except ValueError:
            return 'INVALID_DATE'
    elif field.kind == 'boolean':
        if text not in {'true', 'false'}:
            return 'INVALID_BOOLEAN'
    return None


def validate_exchange(schema: ExchangeSchema, batch: ExchangeBatch,
                      payload: bytes, *, as_of: datetime,
                      max_bytes: int = 10_000_000) -> ExchangeResult:
    as_of = as_utc(as_of)
    if batch.schema_id != schema.schema_id or batch.schema_version != schema.version:
        raise DomainError('exchange schema identity mismatch')
    if schema.effective_on > batch.produced_at.date() or batch.produced_at > as_of:
        raise DomainError('exchange schema not effective or batch future dated')
    if not isinstance(payload, bytes) or len(payload) > max_bytes:
        raise DomainError('exchange payload must be bounded bytes')
    digest = hashlib.sha256(payload).hexdigest()
    if digest != batch.payload_sha256:
        raise DomainError('exchange digest mismatch before parsing')
    try:
        content = payload.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise DomainError('exchange payload must use UTF-8') from exc
    reader = csv.DictReader(io.StringIO(content, newline=''))
    names = [f.name for f in schema.fields]
    if reader.fieldnames != names:
        raise DomainError('CSV header must match exact approved schema and column order')
    if any(f.personally_identifying for f in schema.fields) and not batch.consent_evidence:
        raise DomainError('personal-data exchange missing consent or lawful-basis evidence')
    violations = []
    keys = set()
    accepted = 0
    seen = 0
    for index, row in enumerate(reader, start=2):
        seen += 1
        if seen > 1_000_000:
            raise DomainError('exchange row count exceeds configured limit')
        row_errors = []
        if None in row:
            row_errors.append(RowViolation(index, '<extra>', 'UNEXPECTED_EXTRA_COLUMNS'))
        for field in schema.fields:
            err = _validate_cell(field, row.get(field.name) or '')
            if err:
                row_errors.append(RowViolation(index, field.name, err))
        key = tuple(row.get(name) or '' for name in schema.primary_key)
        if key in keys:
            row_errors.append(RowViolation(index, ','.join(schema.primary_key), 'DUPLICATE_PRIMARY_KEY'))
        else:
            keys.add(key)
        if row_errors:
            violations.extend(row_errors)
        else:
            accepted += 1
    if seen != batch.expected_rows:
        violations.append(RowViolation(0, '*', 'ROW_COUNT_MISMATCH'))
    return ExchangeResult(batch.batch_id, seen, accepted, seen - accepted,
                          tuple(violations), not violations, digest,
                          any(field.personally_identifying for field in schema.fields))


def exchange_audit_summary(results: Iterable[ExchangeResult]) -> dict[str, object]:
    results = unique_by(results, lambda r: r.batch_id)
    codes = defaultdict(int)
    for result in results:
        for violation in result.violations:
            codes[violation.code] += 1
    return {'batches': len(results), 'accepted_batches': sum(r.valid for r in results),
            'invalid_batches': sum(not r.valid for r in results),
            'total_rows': sum(r.row_count for r in results),
            'rejected_rows': sum(r.rejected_count for r in results),
            'violation_codes': dict(sorted(codes.items()))}
