"""Strict CSV import preflight: validates records without persisting customer data."""
from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal
from io import StringIO
from typing import Callable
import csv
from .common import DomainError, Finding, Severity, identifier, volume, as_date, money

@dataclass(frozen=True)
class ImportSchema:
    name: str
    required_columns: tuple[str, ...]
    identifier_column: str
    parsers: dict[str, Callable]

@dataclass(frozen=True)
class ImportResult:
    accepted: tuple[dict, ...]
    rejected: tuple[dict, ...]
    findings: tuple[Finding, ...]
    rows_seen: int


def validate_csv(raw: str, schema: ImportSchema, *, max_rows=10000,
                 max_bytes=2_000_000, strict_extra_columns=True):
    if not isinstance(raw, str):
        raise DomainError('CSV must be decoded text')
    if len(raw.encode('utf-8')) > max_bytes:
        raise DomainError('CSV byte limit exceeded')
    stream = StringIO(raw, newline='')
    try:
        reader = csv.DictReader(stream, dialect='excel', strict=True)
        headers = reader.fieldnames or []
        if not headers or len(headers) != len(set(headers)):
            raise DomainError('CSV headers are missing or duplicated')
        missing = set(schema.required_columns) - set(headers)
        if missing:
            raise DomainError('missing CSV columns: ' + ', '.join(sorted(missing)))
        if strict_extra_columns and set(headers) - set(schema.required_columns):
            raise DomainError('unknown CSV columns')
        accepted, rejected, findings = [], [], []
        seen_ids = set()
        for row_index, record in enumerate(reader, start=2):
            if row_index > max_rows + 1:
                raise DomainError('CSV row count limit exceeded')
            parsed = {}
            errors = []
            record_id = str(record.get(schema.identifier_column) or f'line-{row_index}')
            for column in schema.required_columns:
                value = record.get(column)
                if value is None or not str(value).strip():
                    errors.append(f'{column}: empty')
                    continue
                try:
                    parser = schema.parsers.get(column, str)
                    parsed[column] = parser(value.strip())
                except (DomainError, ValueError, TypeError) as exc:
                    errors.append(f'{column}: {exc}')
            if record_id in seen_ids:
                errors.append('duplicate ID in input')
            seen_ids.add(record_id)
            if errors:
                rejected.append(dict(record))
                findings.append(Finding('INVALID_CSV_ROW', Severity.ERROR, record_id,
                                        '; '.join(errors)))
            else:
                accepted.append(parsed)
        return ImportResult(tuple(accepted), tuple(rejected), tuple(findings),
                            len(accepted) + len(rejected))
    except csv.Error as exc:
        raise DomainError('malformed CSV input') from exc

METER_READINGS = ImportSchema('meter_readings',
    ('reading_id', 'meter_id', 'date', 'counter'), 'reading_id', {
        'reading_id': identifier, 'meter_id': identifier,
        'date': as_date, 'counter': volume,
    })

REMITTANCE_LINES = ImportSchema('remittance_lines',
    ('line_id', 'receipt', 'date', 'amount', 'account'), 'line_id', {
        'line_id': identifier, 'receipt': identifier, 'date': as_date,
        'amount': money, 'account': identifier,
    })
