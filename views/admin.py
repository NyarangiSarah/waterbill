from modules.utils.bbac import bbac_view
from views import app_views
from flask import render_template
from flask_login import login_required
from modules.auth.admin_gate import require_admin
from modules.admin.company import Company
from modules.admin.clusters import Clusters
from modules.admin.branches import Branches


@app_views.route('/dashboard/admin/branches', methods=['GET'], strict_slashes=False)
@login_required
@require_admin("manage_branch")
def dashboard_branches() -> str:
    """
    Renders the branches' page of the dashboard on the /dashboard/admin/branches route.

    Returns:
        A rendered template of the dashboard branches page
    """
    company_table = Company()
    clusters_table = Clusters()
    branches_table = Branches()

    companys = company_table.get()
    clusters = clusters_table.get_all()
    branches = branches_table.get_all()
    return render_template('admin/branches.html', section='admin', companies=companys,
                           page='branches', errors=None, clusters=clusters, branches=branches)

@app_views.route('/dashboard/admin/company', methods=['GET'], strict_slashes=False)
@login_required
@require_admin("manage_company")
def dashboard_company() -> str:
    """
    Renders the company' page of the dashboard on the /dashboard/admin/company route.

    Returns:
        A rendered template of the dashboard company page
    """
    company_table = Company()
    clusters_table = Clusters()
    branches_table = Branches()

    clusters = clusters_table.get_all()
    branches = branches_table.get_all()
    companys = company_table.get()
    return render_template('admin/company.html', section='admin',
                           page='company', errors=None,
                           companies=companys,
                           clusters=clusters, branches=branches)
