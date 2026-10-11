from pathlib import Path
from scripts.check_stage10_routes import inspect_stage10

ROOT = Path(__file__).resolve().parents[2]

def source():
    return ((ROOT/'modules/auth/stage10_http.py').read_text(),
            (ROOT/'app.py').read_text(),(ROOT/'views/auth.py').read_text())


def test_stage10_routes_are_both_authenticated_and_registered():
    assert inspect_stage10(*source()) == []


def test_removing_flask_login_from_an_internal_mapping_endpoint_is_detected():
    route,app,login = source()
    route = route.replace("@stage10_bp.post('/branch-reviews')\n@login_required", "@stage10_bp.post('/branch-reviews')")
    assert any('Flask login guard' in x for x in inspect_stage10(route,app,login))


def test_removing_independent_reviewer_permission_is_detected():
    route,app,login = source()
    route = route.replace("@require_admin('approve_branch_scope')", "@require_admin('review_branch_scope')")
    assert any('privilege guard' in x for x in inspect_stage10(route,app,login))


def test_minting_endpoint_cannot_be_silently_added_to_http_inventory():
    route,app,login = source()
    route += "\n@stage10_bp.post('/any-operator-token')\ndef any_operator_token(): return 'bad'\n"
    assert any('route inventory' in x for x in inspect_stage10(route,app,login))


def test_removed_registered_blueprint_is_caught():
    route,app,login = source()
    assert any('not installed' in x for x in inspect_stage10(
        route, app.replace('flask_app.register_blueprint(stage10_bp)', ''), login))
