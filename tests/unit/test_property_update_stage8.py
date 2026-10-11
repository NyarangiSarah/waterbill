"""Validate safe update of previously broken property endpoint and UUID route."""
import ast
from pathlib import Path

import pytest

from modules.properties.property_policy import validate_property_changes as validate

ROOT = Path(__file__).resolve().parents[2]


def test_normal_property_edit_is_precisely_typed():
    assert validate({'property_name': '  Marina Tower  ', 'county': 'Nairobi',
                     'floors': '12', 'units': '100', 'price': '2500.50',
                     'commercial_deposit': '0', 'landlord_phone': '+254712345678'}) == {
        'property_name': 'Marina Tower', 'county': 'Nairobi',
        'floors': 12, 'units': 100, 'price': 2500.50,
        'commercial_deposit': 0.0, 'landlord_phone': '+254712345678',
    }


def test_optional_fields_can_be_cleared():
    assert validate({'county': '', 'waste_fee': '', 'water': ''}) == {
        'county': None, 'waste_fee': None, 'water': None,
    }


@pytest.mark.parametrize('evil', ['id', 'password', 'user_verified', '__class__',
                                  'location', 'building_name', 'floor_no',
                                  'delete', 'is_admin', 'created_at'])
def test_mass_assignment_and_nonexistent_orm_fields_rejected(evil):
    with pytest.raises(ValueError):
        validate({evil: 'bad'})


@pytest.mark.parametrize('bad', [None, {}, [], {'price': None},
                                  {'price': float('nan')},
                                  {'county': 'A'*65},
                                  {'county': 'break\nline'},
                                  {'property_name': '  '},
                                  {'landlord_phone': '1234'},
                                  {'units': '-1'}, {'units': '1.3'},
                                  {'floors': '1000000'}, {'water': '9999999'},
                                  {'price': 'NaN'}, {'price': 'Infinity'},
                                  {'price': '1e15'}, {'price': '-0.01'},
                                  {'price': '10.999'}, {'price': '1000000000000'},
                                  {'price': '00.25'},
                                  {'residential_deposit': '0.000'},
                                  {'landlord_name': 'b'*129},
                                  {'price': '١٢٣'},
                                  {'price': '+0.01'},
                                  ])
def test_bad_form_values_cannot_reach_database(bad):
    with pytest.raises(ValueError):
        validate(bad)


def test_same_limits_apply_to_empty_and_nonempty_fields():
    assert validate({'price': '0.00', 'units': '0', 'water': '999999'}) == {
        'price': 0.0, 'units': 0, 'water': 999999,
    }
    for field in ('property_name', 'property_function', 'deposit_terms',
                  'landlord_phone', 'referee_phone'):
        with pytest.raises(ValueError):
            validate({field: ''})


def test_real_route_is_uuid_addressable_guarded_and_uses_policy():
    p = ROOT / 'views/api/properties.py'
    source = p.read_text()
    tree = ast.parse(source)
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    for name in ('delete_property', 'edit_property'):
        method = funcs[name]
        route = next(d for d in method.decorator_list if isinstance(d, ast.Call)
                     and isinstance(d.func, ast.Attribute) and d.func.attr == 'route')
        assert '<string:property_id>' in route.args[0].value
        assert any(isinstance(d, ast.Call) and getattr(d.func, 'id', None) == 'require_admin'
                   for d in method.decorator_list)
    assert any(isinstance(n, ast.Call) and getattr(n.func, 'id', None) == 'validate_property_changes'
               for n in ast.walk(funcs['edit_property']))


def test_property_create_route_validates_exact_database_columns_not_legacy_names():
    source = (ROOT / 'views/api/properties.py').read_text()
    tree = ast.parse(source)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'add_property')
    assert any(isinstance(n, ast.Call) and getattr(n.func, 'id', None) == 'validate_property_changes'
               for n in ast.walk(fn))
    assert 'building_name' not in ast.get_source_segment(source, fn)
    assert 'floor_no' not in ast.get_source_segment(source, fn)
    assert 'property_name' in ast.get_source_segment(source, fn)
    assert 'landlord_phone' in ast.get_source_segment(source, fn)
