"""Read-only operational-technology asset and patch-exposure inventory.

This tool does not scan networks or connect to PLCs, HMIs, telemetry gateways
or SCADA environments. All statuses must be supplied by approved OT staff.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum
from typing import Iterable, Sequence

from .common import DomainError, as_date, identifier, unique_by


class AssetCriticality(str, Enum):
    LOW = 'low'
    MODERATE = 'moderate'
    HIGH = 'high'
    SAFETY_CRITICAL = 'safety_critical'


@dataclass(frozen=True)
class OTAsset:
    asset_id: str
    site_id: str
    system_type: str
    criticality: AssetCriticality
    hardware_model: str
    firmware_version: str
    management_owner: str
    inventoried_on: date
    retirement_on: date | None = None
    internet_exposed: bool = False

    def __post_init__(self):
        for name in ('asset_id', 'site_id', 'system_type', 'hardware_model',
                     'firmware_version', 'management_owner'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'criticality', AssetCriticality(self.criticality))
        object.__setattr__(self, 'inventoried_on', as_date(self.inventoried_on))
        if self.retirement_on is not None:
            object.__setattr__(self, 'retirement_on', as_date(self.retirement_on))
            if self.retirement_on < self.inventoried_on:
                raise DomainError('OT asset retired before inventory date')


@dataclass(frozen=True)
class FirmwareAdvisory:
    advisory_id: str
    vendor_ref: str
    affected_model: str
    affected_versions: tuple[str, ...]
    published_on: date
    severity: str
    evidence_ref: str
    remediation_ref: str

    def __post_init__(self):
        for name in ('advisory_id', 'vendor_ref', 'affected_model',
                     'evidence_ref', 'remediation_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'published_on', as_date(self.published_on))
        if self.severity not in {'low', 'medium', 'high', 'critical'}:
            raise DomainError('invalid OT advisory severity')
        if not self.affected_versions:
            raise DomainError('advisory needs explicit version scope')
        if len(set(self.affected_versions)) != len(self.affected_versions):
            raise DomainError('duplicate affected firmware version')


@dataclass(frozen=True)
class CompensatingControl:
    control_id: str
    asset_id: str
    kind: str
    verified_on: date
    expires_on: date
    verified_by: str
    evidence_ref: str

    def __post_init__(self):
        for name in ('control_id', 'asset_id', 'kind', 'verified_by', 'evidence_ref'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'verified_on', as_date(self.verified_on))
        object.__setattr__(self, 'expires_on', as_date(self.expires_on))
        if self.expires_on < self.verified_on:
            raise DomainError('OT control verification expires before issued')


@dataclass(frozen=True)
class PatchException:
    exception_id: str
    asset_id: str
    advisory_id: str
    requested_on: date
    expires_on: date
    justification_ref: str
    security_approver: str
    operations_approver: str

    def __post_init__(self):
        for name in ('exception_id', 'asset_id', 'advisory_id', 'justification_ref',
                     'security_approver', 'operations_approver'):
            identifier(getattr(self, name), name)
        object.__setattr__(self, 'requested_on', as_date(self.requested_on))
        object.__setattr__(self, 'expires_on', as_date(self.expires_on))
        if self.expires_on < self.requested_on:
            raise DomainError('OT patch exception expiry precedes approval')
        if self.security_approver == self.operations_approver:
            raise DomainError('OT exception requires security and operations approval')


@dataclass(frozen=True)
class OTExposure:
    asset_id: str
    site_id: str
    matched_advisories: tuple[str, ...]
    valid_compensating_controls: tuple[str, ...]
    accepted_exceptions: tuple[str, ...]
    requires_review: bool
    warnings: tuple[str, ...]


def assess_ot_exposure(assets: Iterable[OTAsset], advisories: Iterable[FirmwareAdvisory],
                       controls: Iterable[CompensatingControl],
                       exceptions: Iterable[PatchException],
                       *, as_of: date, freshness_days: int = 180) -> tuple[OTExposure, ...]:
    as_of = as_date(as_of)
    if not 1 <= freshness_days <= 3650:
        raise DomainError('OT inventory freshness window outside supported interval')
    assets = unique_by(assets, lambda a: a.asset_id)
    advisories = unique_by(advisories, lambda a: a.advisory_id)
    controls = unique_by(controls, lambda c: c.control_id)
    exceptions = unique_by(exceptions, lambda e: e.exception_id)
    known_assets = {a.asset_id: a for a in assets}
    if any(c.asset_id not in known_assets for c in controls):
        raise DomainError('compensating control refers to unknown OT asset')
    if any(e.asset_id not in known_assets for e in exceptions):
        raise DomainError('patch exception refers to unknown OT asset')
    known_advisories = {a.advisory_id for a in advisories}
    if any(e.advisory_id not in known_advisories for e in exceptions):
        raise DomainError('OT exception refers to unknown advisory')
    findings = []
    for asset in assets:
        warnings = []
        matched = [a.advisory_id for a in advisories if a.published_on <= as_of
                   and a.affected_model == asset.hardware_model
                   and asset.firmware_version in a.affected_versions]
        valid_controls = [c.control_id for c in controls if c.asset_id == asset.asset_id
                          and c.verified_on <= as_of <= c.expires_on]
        accepted = [e.exception_id for e in exceptions if e.asset_id == asset.asset_id
                    and e.advisory_id in matched and e.requested_on <= as_of <= e.expires_on]
        if (as_of - asset.inventoried_on).days > freshness_days:
            warnings.append('STALE_OT_ASSET_INVENTORY')
        if asset.internet_exposed:
            warnings.append('OT_NETWORK_EXPOSURE_REQUIRES_SPECIALIST_REVIEW')
        if matched:
            warnings.append('FIRMWARE_ADVISORY_MATCH')
        if matched and not valid_controls:
            warnings.append('NO_CURRENT_VERIFIED_COMPENSATING_CONTROLS')
        if matched and not accepted:
            warnings.append('NO_CURRENT_EXCEPTION_APPROVAL')
        if asset.criticality == AssetCriticality.SAFETY_CRITICAL and matched:
            warnings.append('SAFETY_CRITICAL_ASSET_WITH_ADVISORY')
        findings.append(OTExposure(asset.asset_id, asset.site_id,
                                   tuple(sorted(matched)), tuple(sorted(valid_controls)),
                                   tuple(sorted(accepted)), bool(warnings), tuple(warnings)))
    return tuple(findings)


def ot_site_dashboard(exposures: Iterable[OTExposure]) -> dict[str, object]:
    exposures = unique_by(exposures, lambda e: e.asset_id)
    sites = defaultdict(lambda: {'assets': 0, 'review_required': 0,
                                 'advisory_matches': 0})
    for exposure in exposures:
        stats = sites[exposure.site_id]
        stats['assets'] += 1
        stats['review_required'] += int(exposure.requires_review)
        stats['advisory_matches'] += len(exposure.matched_advisories)
    return {'sites': dict(sorted(sites.items())),
            'total_assets': len(exposures),
            'assets_requiring_review': sum(e.requires_review for e in exposures)}
