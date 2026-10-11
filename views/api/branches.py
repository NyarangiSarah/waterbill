from modules.auth.admin_gate import require_admin
from views import app_views
from flask import request, jsonify, Response, current_app
from modules.admin.clusters import Clusters
from modules.admin.branches import Branches
from flask_login import login_required
from typing import Tuple


# get branches
@app_views.route('/api/branches', methods=['GET'], strict_slashes=False)
@login_required
@require_admin("view_branch")
def get_all_branches():
    """
    Retrieves all the branches

    Returns:
        json: of all the branches
    """
    branches_tb = Branches()
    branches = branches_tb.get_all()
    branches = list(map(lambda x: x.serialize(), branches))
    # print(branches)
    return jsonify({'message': 'Branches retrieved successfully', 'success': True, 'payload': branches}), 200


@app_views.route('/api/branches', methods=['POST'])
@login_required
@require_admin("manage_branch")
def add_branch():
    """
    Add a new branch to the database.

    Returns:
        json: A json object containing the branch's id.
    """
    clusters = Clusters()
    branches = Branches()

    name = request.form['name']
    cluster_id = request.form['cluster_id']

    branch_exists = branches.Model.query.filter(branches.Model.name.like(name)).first()
    if branch_exists:
        return jsonify({'error': 'Branch already exists', 'success': False}), 400

    cluster = clusters.get(id=cluster_id)
    if not cluster:
        return jsonify({'error': 'Cluster not found', 'success': False}), 404
    new_branch_data = {
        'name': name,
        'location': request.form['location'],
        'office_no': request.form['office_no'],
        'county': request.form['county'],
        'cluster': cluster,
        'town': request.form['town'],
        'building_name': request.form['building'],
        'floor_no': request.form['floor_no'],
        'branch_manager_name': request.form['bm'],
        'branch_manager_phone': request.form['phone'],
        'branch_manager_email': request.form['bm_email'],
    }
    try:
        branch = branches.create(**new_branch_data)
    except Exception as e:
        return jsonify({'error': str(e), 'success': False}), 400
    res_string = '{}, branch was created successfully'.format(branch.name)
    return jsonify({'message': res_string, 'success': True}), 201


@app_views.route('/api/branches/<int:branch_id>', methods=['DELETE'])
@login_required
@require_admin("manage_branch")
def delete_branch(branch_id: int) -> Tuple[Response, int]:
    """
    Delete a branch from the database.

    Args:
        branch_id: The id of the branch to delete.

    Returns:
        json: A json object containing the branch's id.
    """
    branches = Branches()
    branch = branches.get(id=branch_id)
    if not branch:
        return jsonify({'error': 'Branch not found', 'success': False}), 404

    branch.delete()
    return jsonify({'message': 'Branch deleted successfully', 'success': True}), 200


@app_views.route('/api/branches/<int:branch_id>', methods=['PUT'])
@login_required
@require_admin("manage_branch")
def edit_branch(branch_id: int) -> Tuple[Response, int]:
    """
    Edit a branch in the database.

    Args:
        branch_id: The id of the branch to edit.

    Returns:
        json: A json object containing the branch's id.
    """
    branches = Branches()
    clusters = Clusters()
    branch = branches.get(id=branch_id)
    if not branch:
        return jsonify({'error': 'Branch not found', 'success': False}), 404

    cluster_id = request.form['cluster_id']

    cluster = clusters.get(id=cluster_id)
    if not cluster:
        return jsonify({'error': 'Cluster not found', 'success': False}), 404
    branch_data = {
        'name': request.form['name'],
        'location': request.form['location'],
        'county': request.form['county'],
        'cluster': cluster,
        'town': request.form['town'],
        'building_name': request.form['building'],
        'floor_no': request.form['floor_no'],
        'branch_manager_name': request.form['bm'],
        'branch_manager_phone': request.form['phone'],
        'branch_manager_email': request.form['bm_email'],
    }
    branch.update_mult_cols(**branch_data)
    res_string = '{}, branch was updated successfully'.format(branch.name)
    return jsonify({'message': res_string, 'success': True}), 200

@app_views.route('/api/branches/<int:branch_id>/capping', methods=['PUT'])
@login_required
@require_admin("manage_branch")
def update_branch_capping(branch_id: int) -> Tuple[Response, int]:
    """
    Update the data capping date for a branch.

    Args:
        branch_id: The id of the branch to update.

    Returns:
        json: A json object containing the success status and message.
    """
    branches = Branches()
    branch = branches.get(id=branch_id)
    if not branch:
        return jsonify({'error': 'Branch not found', 'success': False}), 404

    from_date = request.form.get('from_date')
    if not from_date:
        return jsonify({'error': 'From date is required', 'success': False}), 400

    try:
        # current_app.logger.info(f'Updating branch {branch.name} data capping from {from_date}')
        branch.update_mult_cols(data_capping_from=from_date)
        res_string = f'{branch.name} data capping was updated successfully'
        return jsonify({'message': res_string, 'success': True}), 200
    except Exception as e:
        return jsonify({'error': str(e), 'success': False}), 400
    
@app_views.route('/api/branches/<int:branch_id>/capping', methods=['DELETE'])
@login_required
@require_admin("manage_branch")
def delete_branch_capping(branch_id: int) -> Tuple[Response, int]:
    """
    Delete the data capping date for a branch.

    Args:
        branch_id: The id of the branch to delete.

    Returns:
        json: A json object containing the success status and message.
    """
    branches = Branches()
    branch = branches.get(id=branch_id)
    if not branch:
        return jsonify({'error': 'Branch not found', 'success': False}), 404

    try:
        branch.update_mult_cols(data_capping_from=None)
        res_string = f'{branch.name} data capping was removed successfully'
        return jsonify({'message': res_string, 'success': True}), 200
    except Exception as e:
        return jsonify({'error': str(e), 'success': False}), 400
    

# @app_views.route('/api/branches/accounts', methods=['GET'])
# @login_required
# def get_branches_for_accounts():
#     branches = Branches()
#     branches = branches.get_all()
#     data = {
#         'message': 'Branches retrieved successfully',
#         'branches': [
#             {
#                 'id': branch.id,
#                 'name': branch.name
#             } for branch in branches
#         ]
#     }
#     return jsonify(data), 200