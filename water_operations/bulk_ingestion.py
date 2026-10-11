"""Safe offline staging of water-utility CSV imports with dual review.

Validation never writes to the Flask application database. Import plans are
content-addressed evidence, not authorization to insert financial records.
Sources must still be owned, lawfully collected, and privacy-screened.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import StringIO
import csv
import json
import re
from typing import Callable, Iterable, Mapping, Sequence

from .common import DomainError, as_utc, decimal_number, identifier, unique_by


@dataclass(frozen=True)
class Column:
    name: str
    kind: str
    required: bool = True
    max_length: int = 256
    choices: tuple[str, ...] = ()
    negative_allowed: bool = False
    reference_dataset: str = ''

    def __post_init__(self):
        identifier(self.name,'column_name')
        if self.kind not in {'identifier','text','decimal','integer','iso_date','email','choice','boolean'}:
            raise DomainError('unknown import column kind')
        if not isinstance(self.max_length,int) or not 1<=self.max_length<=10000:
            raise DomainError('invalid import field max length')
        if self.kind=='choice' and not self.choices:
            raise DomainError('choice column needs explicit allowed values')
        if self.reference_dataset:
            identifier(self.reference_dataset,'reference_dataset')


@dataclass(frozen=True)
class DatasetSchema:
    schema_id: str
    version: int
    columns: tuple[Column, ...]
    unique_fields: tuple[str, ...]
    sensitive_fields: frozenset[str] = frozenset()
    allow_partial: bool = False

    def __post_init__(self):
        identifier(self.schema_id,'schema_id')
        if not isinstance(self.version,int) or self.version<1:
            raise DomainError('schema version must be positive')
        if not self.columns:
            raise DomainError('dataset schema cannot be empty')
        unique_by(self.columns,lambda c:c.name)
        columns = {c.name for c in self.columns}
        if set(self.unique_fields)-columns:
            raise DomainError('unique fields not present in import schema')
        if set(self.sensitive_fields)-columns:
            raise DomainError('sensitive fields not present in import schema')


@dataclass(frozen=True)
class RowFinding:
    row_number: int
    code: str
    field: str
    message: str


@dataclass(frozen=True)
class StagedRow:
    row_number: int
    fingerprint: str
    normalized: tuple[tuple[str,object], ...]
    accepted: bool
    findings: tuple[RowFinding, ...]


@dataclass(frozen=True)
class ImportBatch:
    batch_id: str
    schema_id: str
    schema_version: int
    submitted_by: str
    submitted_at: datetime
    source_sha256: str
    normalized_sha256: str
    source_rows: int
    rows: tuple[StagedRow, ...]
    findings: tuple[RowFinding, ...]
    approved_by: tuple[str, ...] = ()
    approval_evidence: tuple[str, ...] = ()
    status: str = 'staged'


@dataclass(frozen=True)
class ReleasePreview:
    batch_id: str
    approval_status: str
    content_sha256: str
    accepted_rows: int
    rejected_rows: int
    changes: tuple[tuple[str,tuple[tuple[str,object], ...]], ...]
    warnings: tuple[str, ...]
    note: str


def parse_value(raw: str, column: Column) -> object:
    if raw is None:
        raw = ''
    if not isinstance(raw,str):
        raise DomainError('CSV value must be text')
    value = raw.strip()
    if len(value)>column.max_length:
        raise DomainError('field exceeds configured length limit')
    if '\0' in value:
        raise DomainError('NUL byte rejected')
    if not value:
        if column.required:
            raise DomainError('required field empty')
        return None
    if column.kind=='identifier':
        return identifier(value)
    if column.kind=='text':
        if value.startswith(('=','+','-','@')):
            raise DomainError('formula-like text requires manual review')
        if any(ord(ch)<32 and ch not in '\t' for ch in value):
            raise DomainError('control character in text')
        return value
    if column.kind=='decimal':
        return decimal_number(value,field=column.name,negative=column.negative_allowed)
    if column.kind=='integer':
        if not re.fullmatch(r'-?\d+',value):
            raise DomainError('invalid integer')
        number = int(value)
        if abs(number)>10**12 or number<0 and not column.negative_allowed:
            raise DomainError('integer outside supported range')
        return number
    if column.kind=='iso_date':
        from datetime import date
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise DomainError('invalid YYYY-MM-DD date') from exc
    if column.kind=='email':
        # Not a DNS/mail deliverability check; just reject obvious invalid input.
        if len(value)>254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[A-Za-z]{2,}',value):
            raise DomainError('invalid email format')
        return value.casefold()
    if column.kind=='choice':
        if value not in column.choices:
            raise DomainError('value outside allowed choices')
        return value
    if column.kind=='boolean':
        if value.lower() in {'true','1','yes'}:
            return True
        if value.lower() in {'false','0','no'}:
            return False
        raise DomainError('boolean must be yes/no or true/false')
    raise DomainError('unrecognized column kind')


def _canonical(value: object) -> object:
    from datetime import date
    if isinstance(value,Decimal):
        return str(value)
    if isinstance(value,date):
        return value.isoformat()
    return value


def normalize_record(record: Mapping[str,str], schema: DatasetSchema,
                     row_number: int, references: Mapping[str,frozenset[str]]) -> StagedRow:
    findings=[]
    result=[]
    known={c.name for c in schema.columns}
    for extra in sorted(set(record)-known):
        findings.append(RowFinding(row_number,'UNEXPECTED_FIELD',extra,
                                   'Unexpected input column'))
    for column in schema.columns:
        try:
            normalized = parse_value(record.get(column.name,''),column)
            if normalized is not None and column.reference_dataset:
                valid_ids = references.get(column.reference_dataset)
                if valid_ids is None:
                    raise DomainError('reference dataset has not been provided')
                if normalized not in valid_ids:
                    raise DomainError('referenced record not in approved identifier inventory')
            result.append((column.name,normalized))
        except DomainError as exc:
            # Validation errors never reveal a potentially sensitive raw value.
            findings.append(RowFinding(row_number,'INVALID_FIELD',column.name,str(exc)))
    canonical=json.dumps([(key,_canonical(value)) for key,value in result],
                         ensure_ascii=True,separators=(',',':'))
    digest=sha256(canonical.encode()).hexdigest()
    return StagedRow(row_number,digest,tuple(result),not findings,tuple(findings))


def stage_csv(source: str, schema: DatasetSchema, *,
              batch_id: str, submitted_by: str, submitted_at: datetime,
              references: Mapping[str,frozenset[str]] | None = None,
              max_bytes: int = 5_000_000, max_rows: int = 50_000) -> ImportBatch:
    identifier(batch_id,'batch_id')
    identifier(submitted_by,'submitted_by')
    submitted_at=as_utc(submitted_at)
    if not isinstance(source,str):
        raise DomainError('CSV source must be decoded UTF-8 text')
    if len(source.encode('utf-8'))>max_bytes:
        raise DomainError('CSV file exceeds bounded import size')
    if '\0' in source:
        raise DomainError('CSV with NUL byte rejected')
    if '\r' in source.replace('\r\n',''):
        raise DomainError('mixed CSV line endings rejected')
    reader=csv.DictReader(StringIO(source,newline=''),strict=True)
    header=reader.fieldnames or []
    if not header or any(not column for column in header):
        raise DomainError('CSV header is missing or empty')
    if len(header)!=len(set(header)):
        raise DomainError('duplicate CSV header names')
    expected={c.name for c in schema.columns}
    if set(header)!=expected:
        raise DomainError('header does not exactly match registered schema')
    rows=[]
    all_findings=[]
    observed_uniques=set()
    try:
        for index,record in enumerate(reader,start=2):
            if index>max_rows+1:
                raise DomainError('maximum import row count exceeded')
            if None in record or any(value is None for value in record.values()):
                finding=RowFinding(index,'MALFORMED_CSV','',
                                   'Input row has missing or surplus CSV cells')
                all_findings.append(finding)
                rows.append(StagedRow(index,'',(),False,(finding,)))
                continue
            staged=normalize_record(record,schema,index,references or {})
            findings=list(staged.findings)
            if staged.accepted and schema.unique_fields:
                lookup=dict(staged.normalized)
                key=tuple(lookup[field] for field in schema.unique_fields)
                if key in observed_uniques:
                    findings.append(RowFinding(index,'DUPLICATE_BUSINESS_KEY','',
                                               'Repeated natural key inside import'))
                else:
                    observed_uniques.add(key)
            staged=replace(staged,accepted=not findings,findings=tuple(findings))
            rows.append(staged)
            all_findings.extend(findings)
    except csv.Error as exc:
        raise DomainError('malformed CSV quoting') from exc
    if not rows:
        raise DomainError('CSV batch contains no data rows')
    normalized=json.dumps([(r.row_number,r.fingerprint,r.accepted) for r in rows],
                          separators=(',',':'))
    return ImportBatch(batch_id,schema.schema_id,schema.version,submitted_by,submitted_at,
                       sha256(source.encode('utf-8')).hexdigest(),
                       sha256(normalized.encode()).hexdigest(),len(rows),
                       tuple(rows),tuple(all_findings))


def approve_batch(batch: ImportBatch, *, approver: str, evidence_ref: str,
                  at: datetime, expected_digest: str) -> ImportBatch:
    identifier(approver,'approver')
    identifier(evidence_ref,'evidence_ref')
    at=as_utc(at)
    if batch.status not in {'staged','reviewed'}:
        raise DomainError('only unfinalized batches may be reviewed')
    if expected_digest!=batch.normalized_sha256:
        raise DomainError('reviewed digest differs from staged contents')
    if approver==batch.submitted_by or approver in batch.approved_by:
        raise DomainError('import reviewer must be independent and unique')
    if at<batch.submitted_at:
        raise DomainError('approval predates submission')
    if batch.findings and not any(row.accepted for row in batch.rows):
        raise DomainError('nothing valid is available for review')
    approved=batch.approved_by+(approver,)
    evidence=batch.approval_evidence+(evidence_ref,)
    return replace(batch,approved_by=approved,approval_evidence=evidence,
                   status='reviewed' if len(approved)==1 else 'approved')


def preview_release(batch: ImportBatch, schema: DatasetSchema,
                    *, current_record_keys: Iterable[tuple[object,...]] = ()) -> ReleasePreview:
    if batch.schema_id!=schema.schema_id or batch.schema_version!=schema.version:
        raise DomainError('schema revision mismatch')
    if batch.status!='approved' or len(batch.approved_by)<2:
        raise DomainError('import release requires two independent reviewers')
    if batch.findings and not schema.allow_partial:
        raise DomainError('atomic dataset cannot release while any rows are rejected')
    existing=set(current_record_keys)
    changes=[]
    warnings=[]
    for row in batch.rows:
        if not row.accepted:
            continue
        normalized=dict(row.normalized)
        key=tuple(normalized[field] for field in schema.unique_fields)
        if schema.unique_fields and key in existing:
            warnings.append(f'ROW_{row.row_number}_EXISTING_KEY_REQUIRES_REVIEW')
            continue
        changes.append((row.fingerprint,row.normalized))
    if not changes:
        raise DomainError('no new validated records can be previewed')
    return ReleasePreview(batch.batch_id,'TWO_PERSON_REVIEW_COMPLETE',
                          batch.normalized_sha256,len(changes),
                          batch.source_rows-len(changes),tuple(changes),
                          tuple(warnings),
                          'Read-only preview: application/database writes require separate approval')


def compare_imports(first: ImportBatch, second: ImportBatch) -> dict:
    if (first.schema_id,first.schema_version)!=(second.schema_id,second.schema_version):
        raise DomainError('cannot compare different dataset contracts')
    before={row.fingerprint for row in first.rows if row.accepted}
    after={row.fingerprint for row in second.rows if row.accepted}
    return {'first_batch':first.batch_id,'second_batch':second.batch_id,
            'unchanged':len(before&after),'new':len(after-before),
            'removed':len(before-after),'manual_review_required':True}


def summarize_batch(batch: ImportBatch) -> dict:
    counts=defaultdict(int)
    for finding in batch.findings:
        counts[finding.code]+=1
    return {'batch_id':batch.batch_id,'schema_id':batch.schema_id,
            'submitted_by':batch.submitted_by,'submitted_at':batch.submitted_at,
            'total':batch.source_rows,
            'accepted':sum(row.accepted for row in batch.rows),
            'rejected':sum(not row.accepted for row in batch.rows),
            'error_codes':dict(sorted(counts.items())),
            'content_sha256':batch.normalized_sha256,
            'approved_reviewers':len(batch.approved_by),
            'status':batch.status}
