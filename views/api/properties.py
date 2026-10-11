from modules.auth.admin_gate import require_admin
from views import app_views
from flask import request, jsonify, Response, current_app
from modules.properties.property import Property
from modules.properties.property_policy import validate_property_changes
from flask_login import login_required
from typing import Tuple


# get properties
@app_views.route('/api/properties', methods=['GET'], strict_slashes=False)
@login_required
@require_admin("view_properties")
def get_all_properties():
    """
    Retrieves all the properties

    Returns:
        json: of all the properties
    """
    properties_tb = Property()
    properties = properties_tb.get_all()
    properties = list(map(lambda x: x.serialize(), properties))
    # print(properties)
    return jsonify({'message': 'Properties retrieved successfully', 'success': True, 'payload': properties}), 200


@app_views.route('/api/properties/save', methods=['POST'])
@login_required
@require_admin("manage_properties")
def add_property():
    """
    Add a new property to the database.

    Returns:
        json: A json object containing the property's id.
    """
    properties = Property()
    try:
        new_property_data = validate_property_changes(request.form)
    except ValueError as exc:
        return jsonify({'error': str(exc), 'success': False}), 400
    required = {'property_name', 'property_function', 'price',
                'deposit_terms', 'landlord_phone', 'referee_phone'}
    if not required.issubset(new_property_data):
        return jsonify({'error': 'Missing required property fields', 'success': False}), 400
    name = new_property_data['property_name']
    if properties.Model.query.filter(properties.Model.property_name == name).first():
        return jsonify({'error': 'Property already exists', 'success': False}), 400
    try:
        property = properties.create(**new_property_data)
    except Exception:
        # Avoid exposing database constraint messages and connection strings.
        current_app.logger.exception('Property creation failed')
        return jsonify({'error': 'Property could not be saved', 'success': False}), 500
    res_string = '{}, Property was created successfully'.format(property.property_name)
    return jsonify({'message': res_string, 'success': True}), 201


@app_views.route('/api/properties/<string:property_id>', methods=['DELETE'])
@login_required
@require_admin("manage_properties")
def delete_property(property_id: str) -> Tuple[Response, int]:
    """
    Delete a property from the database.

    Args:
        property_id: The id of the property to delete.

    Returns:
        json: A json object containing the property's id.
    """
    properties = Property()
    property = properties.get(id=property_id)
    if not property:
        return jsonify({'error': 'Property not found', 'success': False}), 404

    property.delete()
    return jsonify({'message': 'Property deleted successfully', 'success': True}), 200


@app_views.route('/api/properties/<string:property_id>', methods=['PUT'])
@login_required
@require_admin("manage_properties")
def edit_property(property_id: str) -> Tuple[Response, int]:
    """
    Edit a property in the database.

    Args:
        property_id: The id of the property to edit.

    Returns:
        json: A json object containing the property's id.
    """
    properties = Property()
    property = properties.get(id=property_id)
    if not property:
        return jsonify({'error': 'Property not found', 'success': False}), 404

    try:
        property_data = validate_property_changes(request.form)
    except ValueError as exc:
        return jsonify({'success': False, 'error': str(exc)}), 400
    property.update_mult_cols(**property_data)
    res_string = '{}, Property was updated successfully'.format(property.property_name)
    return jsonify({'message': res_string, 'success': True}), 200