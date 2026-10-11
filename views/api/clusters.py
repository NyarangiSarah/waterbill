from modules.auth.admin_gate import require_admin
from views import app_views
from flask import request, jsonify, Response
from flask_login import login_required
from modules.admin.clusters import Clusters
from typing import Tuple


@app_views.route('/api/clusters', methods=['GET'], strict_slashes=False)
@login_required
@require_admin("view_branch")
def get_all_clusters():
    """
    Retrieves all the clusters

    Returns:
        json: of all the clusters
    """
    clusters_tb = Clusters()
    clusters = clusters_tb.get_all()
    clusters = list(map(lambda x: x.serialize(), clusters))
    return jsonify({'message': 'Clusters retrieved successfully', 'success': True, 'payload': clusters}), 200


@app_views.route('/api/clusters/', methods=['POST'])
@login_required
@require_admin("manage_branch")
def new_cluster() -> Tuple[Response, int]:
    """
    Creates a new cluster and returns the cluster's ID.

    Returns:
        Response: The cluster's ID.
    """
    clusters = Clusters()
    name = request.form['name']
    cluster_exists = clusters.cluster_exists(name=name)
    if cluster_exists:
        return jsonify({'success': False, 'error': 'Cluster already exists.'}), 400
    cluster_manager_name = request.form['cm_name']
    cluster_manager_phone = request.form['phone']
    cluster_manager_email = request.form['cm_email']
    cluster = clusters.create(name=name, cluster_manager_name=cluster_manager_name,
                              cluster_manager_phone=cluster_manager_phone, cluster_manager_email=cluster_manager_email)
    string = '{}, cluster was created successfully'.format(cluster.name)
    return jsonify({'success': True, 'message': string}), 201


@app_views.route('/api/clusters/<int:cluster_id>', methods=['DELETE'])
@login_required
@require_admin("manage_branch")
def delete_cluster(cluster_id: int) -> Response:
    """
    Deletes a cluster.

    Args:
        cluster_id: The cluster's ID.

    Returns:
        Response: Success or failure.
    """
    clusters = Clusters()
    cluster = clusters.get(id=cluster_id)
    if cluster is None:
        return jsonify({'success': False, 'error': 'Cluster does not exist.'})
    cluster.delete()
    return jsonify({'success': True})


@app_views.route('/api/clusters/<int:cluster_id>', methods=['PUT'])
@login_required
@require_admin("manage_branch")
def edit_cluster(cluster_id: int) -> Response:
    """
    Edits a cluster.

    Args:
        cluster_id: The cluster's ID.

    Returns:
        Response: Success or failure.
    """
    clusters = Clusters()
    cluster = clusters.get(id=cluster_id)
    if cluster is None:
        return jsonify({'success': False, 'error': 'Cluster does not exist.'})

    name = request.form['name']
    # county = request.form['county']
    cluster_manager_name = request.form['cm_name']
    cluster_manager_phone = request.form['phone']
    cluster_manager_email = request.form['cm_email']

    cluster.update_mult_cols(name=name, cluster_manager_name=cluster_manager_name,
                             cluster_manager_phone=cluster_manager_phone, cluster_manager_email=cluster_manager_email)
    return jsonify({'success': True})


@app_views.route('/api/clusters/<int:cluster_id>', methods=['GET'])
@login_required
@require_admin("view_branch")
def get_cluster(cluster_id: int) -> Response:
    """
    Gets a cluster.

    Args:
        cluster_id: The cluster's ID.

    Returns:
        Response: The cluster's data.
    """
    clusters = Clusters()
    cluster = clusters.get(id=cluster_id)
    if cluster is None:
        return jsonify({'success': False, 'error': 'Cluster does not exist.'})
    data = clusters.to_dict(cluster)
    return jsonify({'success': True, 'data': data})
