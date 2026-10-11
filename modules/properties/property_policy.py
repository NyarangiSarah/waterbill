"""Validate database property edits against the actual Property columns.

The historical edit route supplied attributes (name, location, building_name,
floor_no) that do not exist on the Property ORM model. Mutations must use an
explicit allowlist; arbitrary form names are never interpreted as ORM fields.
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation


TEXT_LIMITS = {
    'property_name': 128,
    'property_function': 64,
    'deposit_terms': 64,
    'landlord_phone': 20,
    'referee_phone': 20,
    'county': 64, 'town': 64, 'road': 128, 'landmark': 128,
    'gis_location': 64, 'tenure': 64,
    'fiber_optics': 32, 'power_backup': 32,
    'waste_management': 32, 'parking': 32, 'nearest_network_type': 32,
    'landlord_name': 128, 'referee_name': 128,
    'identity_lr_number': 64, 'size': 64,
}
REQUIRED_TEXT = frozenset({
    'property_name', 'property_function', 'deposit_terms',
    'landlord_phone', 'referee_phone',
})
MONEY_COLUMNS = frozenset({
    'price', 'commercial_deposit', 'residential_deposit', 'waste_fee',
})
INT_COLUMNS = frozenset({'floors', 'units', 'water'})
ALLOWED_COLUMNS = frozenset(TEXT_LIMITS) | MONEY_COLUMNS | INT_COLUMNS
_DECIMAL = re.compile(r'(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,2})?\Z', re.ASCII)
_INTEGER = re.compile(r'(?:0|[1-9][0-9]{0,5})\Z', re.ASCII)
_PHONE = re.compile(r'\+?[0-9]{9,15}\Z', re.ASCII)


def validate_property_changes(data: Mapping[str, str]) -> dict[str, str | int | float | None]:
    """Return validated values for an existing property; reject mass assignment.

    The legacy schema stores money in db.Float: until a Decimal migration is
    approved, output floats only after exact decimal input validation. Do not
    silently round a value with more than two decimal places.
    """
    if not isinstance(data, Mapping) or not data:
        raise ValueError('At least one property field is required')
    unknown = set(data) - ALLOWED_COLUMNS
    if unknown:
        raise ValueError('Unsupported property field')
    clean: dict[str, str | int | float | None] = {}
    for field in data:
        raw = data[field]
        if not isinstance(raw, str) or len(raw) > 512:
            raise ValueError('Invalid property value')
        value = raw.strip()
        if field in TEXT_LIMITS:
            if (len(value) > TEXT_LIMITS[field] or
                    any(ord(char) < 32 for char in value)):
                raise ValueError('Invalid property text')
            if field in REQUIRED_TEXT and not value:
                raise ValueError('Required property text missing')
            if field in {'landlord_phone', 'referee_phone'} and not _PHONE.fullmatch(value):
                raise ValueError('Invalid property contact number')
            clean[field] = value or None
        elif field in MONEY_COLUMNS:
            if value == '' and field != 'price':
                clean[field] = None
            elif not _DECIMAL.fullmatch(value):
                raise ValueError('Invalid property money amount')
            else:
                try:
                    amount = Decimal(value)
                except InvalidOperation:
                    raise ValueError('Invalid property money amount') from None
                if amount > Decimal('999999999999.99'):
                    raise ValueError('Invalid property money amount')
                clean[field] = float(amount)
        elif field in INT_COLUMNS:
            if value == '':
                clean[field] = None
            elif not _INTEGER.fullmatch(value) or int(value) > 999999:
                raise ValueError('Invalid property count')
            else:
                clean[field] = int(value)
    return clean
