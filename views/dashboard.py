#views>dashboard.py 

import json
import traceback
from typing import Optional
from sqlalchemy import func
from db.create import db
from db.models.admin.branch import Branch
from db.models.admin.team import Team
from db.models.admin.user import User
from modules.utils.bbac import bbac_view
from views import app_views, cache
from flask import current_app, flash, jsonify, render_template, abort, request
from flask_login import login_required, current_user
from modules.auth.admin_gate import require_admin
from modules.admin.branches import Branches
from modules.admin.clusters import Clusters
from modules.admin.users import Users
from datetime import datetime, date, timedelta
from modules.admin.user_groups import UserGroups
from modules.admin.teams import Teams
from dateutil.relativedelta import relativedelta
import calendar

@app_views.route('/dashboard/admin', methods=['GET'], strict_slashes=False)
@login_required
@require_admin("view_accounts")
def dashboard_admin() -> str:
    """
    Renders the admin page of the dashboard on the /dashboard/admin route.

    Returns:
        A rendered template of the dashboard admin page
    """
    user_permissions = current_user.permissions
    can_view_admin_page = user_permissions and user_permissions.admin_page
    if not can_view_admin_page:
        return abort(403, 'Forbidden. Most likely you do not have access to this page. Contact admin.')
    users = Users()
    branches_table = Branches()
    user_groups = UserGroups()
    teams = Teams()
    all_users = users.get_all()
    # unverified_users = users.unverified_accounts()
    user_groups = user_groups.get_all_and_serialize()
    branches = branches_table.get_all()
    teams = teams.get_all_and_serialize()
    return render_template('admin/users.html', page='users', users=all_users, section='admin-sect',
                           user_groups=user_groups, branches=branches, teams=teams)





