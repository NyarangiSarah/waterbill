# In modules/utils/bbac.py

"""
Branch-Based Access Control (BBAC) module for filtering data based on user's branch access
"""
from flask import g, session, redirect, url_for, request, abort
from flask_login import current_user
from flask import current_app
from functools import wraps


def set_default_view_type():
    if current_user.user_group.initials.lower() == 'admin' or current_user.permissions.all_branches_data:
        session['view_type'] = 'all'
    elif current_user.user_group.initials.lower() == 'bm' or current_user.user_group.initials.lower() == 'tl':
        session['view_type'] = 'branch'
    else:
        session['view_type'] = 'team'

def get_user_branch_id():
    """
    Determine the active branch ID based on view type and user permissions.
    Takes into account both switch view functionality and branch selection.
    """
    if 'view_type' not in session:
        set_default_view_type()
    view_type = session.get('view_type')
    
    # Return None (all branches) if:
    # 1. View type is 'all' AND
    # 2. User has permission (all_branches_data or is admin)
    if view_type == 'all' and (
        getattr(current_user.permissions, 'all_branches_data', False) or 
        current_user.user_group.initials.lower() == 'admin'
    ):
        return None
        
    # Check for selected branch in session (for privileged users)
    if view_type == 'branch' and (
        getattr(current_user.permissions, 'all_branches_data', False) or 
        current_user.user_group.initials.lower() == 'admin'
    ):
        selected_branch_id = session.get('selected_branch_id')
        if selected_branch_id:
            return selected_branch_id
            
    # Otherwise return user's default branch ID
    return current_user.branch_id

def get_user_team_id():
    """
    Get the team ID for filtering based on user's current view context.
    Takes into account switch view functionality and selected team.
    """
    from flask import session
    from flask_login import current_user

    if 'view_type' not in session:
        set_default_view_type()
    view_type = session.get('view_type')
    
    # If in branch or all view, return None
    if view_type in ['branch', 'all']:
        return None

    # Check for selected team in session (for privileged users)
    selected_team_id = session.get('selected_team_id')
    if selected_team_id is not None:
        # For team leaders, verify team is in their branch
        if (current_user.user_group.name.lower() == 'team leader' or 
            current_user.user_group.initials.lower() == 'tl'):
            from modules.admin.teams import Teams
            team = Teams().get(id=selected_team_id)
            if team and team.branch_id == current_user.branch_id:
                return selected_team_id
            return current_user.bdos_in_team.id if current_user.bdos_in_team else None
        return selected_team_id

    # Check user group permissions for team access
    if hasattr(current_user, 'user_group'):
        user_group = current_user.user_group
        # Privileged users can see all teams
        if user_group.initials.lower() in ['admin', 'hq', 'bm']:
            return None

    # Default to user's team if they have one
    return current_user.bdos_in_team.id if current_user.bdos_in_team else None


def filter_data_by_branch(data, branch_id_field='branch_id'):
    """
    Filter data based on the user's branch access.
    """
    user_branch_id = get_user_branch_id()
    current_app.logger.debug(f"BBAC: Filtering with branch_id: {user_branch_id}")
    
    if user_branch_id is None:
        return data

    if isinstance(data, dict) and 'payload' in data:
        filtered_payload = [
            _filter_dict_by_branch(item, user_branch_id, branch_id_field) 
            for item in data['payload']
            if item.get(branch_id_field) == user_branch_id
        ]
        data['payload'] = filtered_payload
        data['all_items_total'] = len(filtered_payload)
        return data

    if isinstance(data, dict):
        return _filter_dict_by_branch(data, user_branch_id, branch_id_field)
    elif isinstance(data, list):
        return [_filter_dict_by_branch(item, user_branch_id, branch_id_field) for item in data]
    return data

def filter_data_by_team(data, team_id_field='team_id'):
    """
    Filter data based on the user's team access.
    """
    user_team_id = get_user_team_id()
    current_app.logger.debug(f"BBAC: Filtering with team_id: {user_team_id}")
    
    if user_team_id is None:
        return data

    if isinstance(data, dict) and 'payload' in data:
        filtered_payload = []
        for item in data['payload']:
            team_field = 'im_team_id' if 'im_team_id' in item else team_id_field
            if item.get(team_field) == user_team_id:
                filtered_payload.append(_filter_dict_by_team(item, user_team_id, team_id_field))
                
        data['payload'] = filtered_payload
        data['all_items_total'] = len(filtered_payload)
        return data

    if isinstance(data, dict):
        return _filter_dict_by_team(data, user_team_id, team_id_field)
    elif isinstance(data, list):
        return [_filter_dict_by_team(item, user_team_id, team_id_field) for item in data]
    return data


def _filter_dict_by_branch(item, user_branch_id, branch_id_field):
    """
    Filter individual dictionary items by branch
    """
    filtered_item = {}
    for key, value in item.items():
        # Only filter numeric values that aren't branch IDs
        if isinstance(value, (int, float)) and key != branch_id_field:
            filtered_item[key] = value if user_branch_id == item.get(branch_id_field) else 0
        else:
            filtered_item[key] = value
    return filtered_item

def _filter_dict_by_team(item, user_team_id, team_id_field):
    """
    Filter individual dictionary items by team
    """
    filtered_item = {}
    for key, value in item.items():
        # Handle both regular team_id and im_team_id
        team_field = 'im_team_id' if 'im_team_id' in item else team_id_field
        
        if isinstance(value, (int, float)) and key != team_field:
            filtered_item[key] = value if user_team_id == item.get(team_field) else 0
        else:
            filtered_item[key] = value
    return filtered_item

def bbac_view(f):
    """
    Decorator to apply both branch and team based access control
    """
    @wraps(f)
    def decorated_function(*args, **kwargs):
        result = f(*args, **kwargs)
        if isinstance(result, dict):
            if 'view_type' not in session:
                set_default_view_type()
            view_type = session.get('view_type')
            if view_type == 'branch':
                result = filter_data_by_branch(result)
            elif view_type == 'team':
                result = filter_data_by_team(result)
        return result
    return decorated_function

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Check if user is not authenticated or is anonymous
        if not current_user.is_authenticated:
            # Redirect to login page with next parameter using the correct endpoint
            return redirect(url_for('app_views.index', next=request.url))
            
        # Continue with the original function if user is authenticated
        return f(*args, **kwargs)
    return decorated_function

# Update check_user_access decorator as well
def check_user_access():
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            # First check if user is authenticated
            if not current_user.is_authenticated:
                return redirect(url_for('app_views.index', next=request.url))
                
            # Then do your other access checks
            if not current_user.user_group:
                abort(403)
            # ... rest of your access control logic ...
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator