"""
Routes definitions related to the user
"""
from modules.admin.clusters import Clusters
from views import app_views
from flask import abort, request, jsonify, render_template
from modules.admin.users import Users
from modules.admin.user_groups import UserGroups
from modules.admin.teams import Teams
from modules.admin.branches import Branches
from flask_login import login_required
from typing import Tuple


@app_views.route('/dashboard/users/<user_id>', methods=['GET'], strict_slashes=False)
@login_required
def dashboard_user(user_id):
    """
    Renders the user page of the dashboard on the /dashboard/user route.

    Returns:
        A rendered template of the dashboard user page
    """
    users_table = Users()
    user = users_table.get(id=user_id)
    user_groups = UserGroups()
    branches_table = Branches()
    teams = Teams()
    clusters = Clusters()
    if not user:
        return abort(404, 'User not found')

    user_groups = user_groups.get_all()
    branches = branches_table.get_all()
    teams = teams.get_all()
    clusters = clusters.get_all_and_serialize()

    return render_template('dashboard/user_profile.html', page='user', section='admin-sect',
                           user=user, user_groups=user_groups, branches=branches, teams=teams, clusters = clusters)


@app_views.route('/users/<user_id>', methods=['PUT'], strict_slashes=False)
@login_required
def edit_user(user_id):
    """
    Edits a user in the database on the /users/<user_id> route.

    Returns:
        A rendered template of the dashboard admin page
    """
    users_table = Users()
    user = users_table.get(id=user_id)
    if not user:
        return abort(404, 'User not found')
    data = request.form
    try:
        user.update_mult_cols(**data)
    except ValueError as e:
        return jsonify({'error': str(e), 'success': False}), 400
    return jsonify({'success': True, 'message': 'Edited user successfully'}), 201


@app_views.route('/users/user_groups/new', methods=['POST'], strict_slashes=False)
@login_required
def add_user_group() -> Tuple:
    """
    Adds a new user group to the database on the /users/user_groups/new route.

    Returns:
        A rendered template of the dashboard admin page
    """
    user_groups = UserGroups()
    data = request.form
    try:
        user_groups.add_user_group(data)
    except ValueError as e:
        return jsonify({'error': str(e), 'success': False}), 400
    return jsonify({'success': True, 'message': 'Created user group successfully'}), 201


@app_views.route('/users/teams/new', methods=['POST'], strict_slashes=False)
@login_required
def add_new_team() -> Tuple:
    """
    Adds a new team to the database on the /users/teams/new route.

    Returns:
        A rendered template of the dashboard admin page
    """
    teams = Teams()
    data = request.form
    try:
        teams.add_team(data)
    except ValueError as e:
        return jsonify({'error': str(e), 'success': False}), 400
    return jsonify({'success': True, 'message': 'Team created successfully'}), 201


@app_views.route('/users/user_groups/delete', methods=['DELETE'], strict_slashes=False)
@login_required
def delete_user_group() -> Tuple:
    """
    Deletes a user group from the database on the /users/user_groups/delete route.

    Returns:
        A rendered template of the dashboard admin page
    """
    user_groups = UserGroups()
    data = request.form
    try:
        user_group_id = int(data['id'])
        user_groups.delete_user_group(user_group_id)
    except ValueError as e:
        return jsonify({'error': str(e), 'success': False}), 400
    return jsonify({'success': True, 'message': 'Deleted user group successfully'}), 201

@app_views.route('/users/team/delete', methods=['DELETE'], strict_slashes=False)
@login_required
def delete_user_team() -> Tuple:
    """
    Deletes a user group from the database on the /users/team/delete route.

    Returns:
        A rendered template of the dashboard admin page
    """
    teams = Teams()
    data = request.form
    try:
        team_id = int(data['id'])
        teams.delete_team(team_id)
    except ValueError as e:
        return jsonify({'error': str(e), 'success': False}), 400
    return jsonify({'success': True, 'message': 'Deleted team successfully'}), 201


# edit user group
@app_views.route('/users/user_groups/edit', methods=['PUT'], strict_slashes=False)
@login_required
def edit_user_group() -> Tuple:
    """
    Edits a user group in the database on the /users/user_groups/edit route.

    Returns:
        A rendered template of the dashboard admin page
    """
    user_groups = UserGroups()
    data = request.form
    try:
        user_groups.edit_user_group(data)
    except ValueError as e:
        return jsonify({'error': str(e), 'success': False}), 400
    return jsonify({'success': True, 'message': 'Edited user group successfully'}), 201


# edit team
@app_views.route('/users/team/edit', methods=['PUT'], strict_slashes=False)
@login_required
def edit_team() -> Tuple:
    """
    Edits a user group in the database on the /users/team/edit route.

    Returns:
        A rendered template of the dashboard admin page
    """
    teams = Teams()
    data = request.form
    try:
        teams.edit_team(data)
    except ValueError as e:
        return jsonify({'error': str(e), 'success': False}), 400
    return jsonify({'success': True, 'message': 'Team edited successfully'}), 201


@app_views.route('/users/decline', methods=['DELETE'], strict_slashes=False)
@login_required
def decline_user_registration() -> Tuple:
    """
    Declines a user registration from the database on the /users/decline route.

    Returns:
        A rendered template of the dashboard admin page
    """
    users = Users()
    data = request.form
    try:
        user_id = data['id']
        users.decline_user_registration(user_id)
    except ValueError as e:
        return jsonify({'error': str(e), 'success': False}), 400
    return jsonify({'success': True, 'message': 'Declined user registration successfully'}), 201


@app_views.route('/users/approve', methods=['PUT'], strict_slashes=False)
@login_required
def approve_user_registration() -> Tuple:
    """
    Approves a user registration from the database on the /users/approve route.

    Returns:
        A rendered template of the dashboard admin page
    """
    users = Users()
    data = request.form
    try:
        user_id = data['id']
        users.approve_user_registration(user_id)
    except ValueError as e:
        return jsonify({'error': str(e), 'success': False}), 400
    return jsonify({'success': True, 'message': 'Approved user registration successfully'}), 201


@app_views.route('/users/<user_id>/admin/edit', methods=['PUT'], strict_slashes=False)
@login_required
def dashboard_admin_user(user_id):
    """
    Renders the user page of the dashboard on the /users/<user_id>/admin/edit route.

    Returns:
        A rendered template of the dashboard admin user page
    """
    users_table = Users()
    user = users_table.get(id=user_id)
    if not user:
        return abort(404, 'User not found')
    user_group_id = int(request.form.get('user_group_id')) if request.form.get('user_group_id') else None
    branch_id = int(request.form.get('branch_id')) if request.form.get('branch_id') else None
    user_groups = UserGroups()
    user_group = user_groups.get(id=user_group_id)
    if not user_group:
        return abort(404, 'User group not found')
    branches_table = Branches()
    branch = branches_table.get(id=branch_id)

    if not branch:
        return abort(404, 'Branch was not found')
    try:
        prev_user_group = user.user_group
        user.update_mult_cols(user_group=user_group, branch=branch)
        if prev_user_group != user_group:
            from modules.admin.permissions import Permissions
            permissions_tb = Permissions()
            permissions_tb.determine_permissions(user)
    except ValueError as e:
        return jsonify({'error': str(e), 'success': False}), 400
    return jsonify({'success': True, 'message': 'Edited user administrative information successfully'}), 201
