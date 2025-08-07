
from flask import *
from flask_login import login_required, current_user
# from modules.properties.property_handler import PropertyHandler
from modules.admin.branches import Branches
from modules.admin.clusters import Clusters
from modules.admin.users import Users
from modules.admin.user_groups import UserGroups
from modules.admin.teams import Teams
from db.models.admin.branch import Branch
from db.models.admin.team import Team
from db.models.admin.user import User
from views import app_views

# Initialize handler
# property_handler = PropertyHandler()

# render the add new property page
@app_views.route('/new/property', methods=['GET'], strict_slashes=False)
@login_required
def new_property() -> str:
    """
    Renders the new property page of the dashboard on the /dashboard/property route.
    """
    user_permissions = current_user.permissions
    can_view_admin_page = user_permissions and user_permissions.admin_page
    if not can_view_admin_page:
        return abort(403, 'Forbidden. Most likely you do not have access to this page. Contact admin.')

    users_handler = Users()
    branches_handler = Branches()
    user_groups_handler = UserGroups()
    teams_handler = Teams()

    all_users = users_handler.get_all()
    user_groups = user_groups_handler.get_all_and_serialize()
    branches = branches_handler.get_all()
    teams = teams_handler.get_all_and_serialize()

    return render_template('/properties/new_property.html', page='new_property', users=all_users,
                           user_groups=user_groups, branches=branches, teams=teams)

