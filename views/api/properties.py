from views import app_views
from flask import request, jsonify, Response, current_app
from modules.properties.property import Property
from flask_login import login_required
from typing import Tuple


# get properties
@app_views.route('/api/properties', methods=['GET'], strict_slashes=False)
@login_required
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
    return jsonify({'message': 'Properties retrieved successfully', 'success': True, 'payload': properties}), 201


@app_views.route('/api/properties/save', methods=['POST'])
@login_required
def add_property():
    """
    Add a new property to the database.

    Returns:
        json: A json object containing the property's id.
    """
    properties = Property()

    name = request.form['property_name']
    current_app.logger.debug(f"Name: {name}")

    property_exists = properties.Model.query.filter(properties.Model.property_name.like(name)).first()
    if property_exists:
        return jsonify({'error': 'Property already exists', 'success': False}), 400

    new_property_data = {
        'property_name': name,
        'property_function': request.form['property_function'],
        'identity_lr_number': request.form['identity_lr_number'],
        'size': request.form['size'],
        'price': request.form['price'],
        'floors': request.form['floors'],
        'units': request.form['units'],
        'county': request.form['county'],
        'town': request.form['town'],
        'road': request.form['road'],
        'landmark': request.form['landmark'],
        'gis_location': request.form['gis_location'],
        'tenure': request.form['tenure'],
        'deposit_terms': request.form['deposit_terms'],
        'commercial_deposit': request.form.get('commercial_deposit'),
        'residential_deposit': request.form.get('residential_deposit'),
        'fiber_optics': request.form['fiber_optics'],
        'power_backup': request.form['power_backup'],
        'water': request.form['water'],
        'waste_management': request.form['waste_management'],
        'parking': request.form['parking'],
        'nearest_network_type': request.form['nearest_network_type'],
        'landlord_name': request.form['landlord_name'],
        'landlord_phone': request.form['landlord_phone'],
        'referee_name': request.form['referee_name'],
        'referee_phone': request.form['referee_phone']
    }
    try:
        property = properties.create(**new_property_data)
    except Exception as e:
        return jsonify({'error': str(e), 'success': False}), 400
    res_string = '{}, Property was created successfully'.format(property.property_name)
    return jsonify({'message': res_string, 'success': True}), 201


@app_views.route('/api/properties/<int:property_id>', methods=['DELETE'])
@login_required
def delete_property(property_id: int) -> Tuple[Response, int]:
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


@app_views.route('/api/properties/<int:property_id>', methods=['PUT'])
@login_required
def edit_property(property_id: int) -> Tuple[Response, int]:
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

    property_data = {
        'name': request.form['name'],
        'location': request.form['location'],
        'county': request.form['county'],
        'town': request.form['town'],
        'building_name': request.form['building'],
        'floor_no': request.form['floor_no'],
    }
    property.update_mult_cols(**property_data)
    res_string = '{}, Property was updated successfully'.format(property.name)
    return jsonify({'message': res_string, 'success': True}), 200