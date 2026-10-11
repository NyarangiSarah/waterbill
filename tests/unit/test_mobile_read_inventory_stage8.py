from pathlib import Path

from scripts.check_mobile_read_routes import audit_mobile_read_routes, ROOT


def test_current_explicit_endpoint_inventory_is_complete():
    assert audit_mobile_read_routes() == []


def test_new_unguarded_get_endpoint_is_detected_even_without_methods_keyword():
    file = 'views/api2/payment.py'
    text = (ROOT / file).read_text(encoding='utf-8')
    changed = text + '''\n@mobile_payment_bp.route('/api/mobile/payments/private-export')
def hidden_export():\n    return 0\n'''
    errors = audit_mobile_read_routes({file: changed})
    assert any('unreviewed mobile GET' in issue for issue in errors)


def test_dynamic_route_registrations_fail_review():
    file = 'views/api2/customers.py'
    text = (ROOT / file).read_text(encoding='utf-8')
    errors = audit_mobile_read_routes({file: text + "\nmobile_customer_bp.add_url_rule('/private', view_func=lambda: 1)\n"})
    assert any('dynamic route registration' in issue for issue in errors)


def test_unreviewed_method_declarations_fail_review():
    file = 'views/api2/vending_point.py'
    text = (ROOT / file).read_text(encoding='utf-8')
    changed = text.replace("methods=['GET']", 'methods=ALL_READ_METHODS', 1)
    assert any('dynamic method declaration' in issue
               for issue in audit_mobile_read_routes({file: changed}))


def test_deleted_endpoint_requires_policy_inventory_update():
    file = 'views/api2/vending_point.py'
    text = (ROOT / file).read_text(encoding='utf-8')
    changed = text.replace("methods=['GET']", "methods=['POST']", 1)
    assert any('stale mobile route inventory' in issue
               for issue in audit_mobile_read_routes({file: changed}))
