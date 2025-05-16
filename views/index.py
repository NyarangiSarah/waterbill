from views import app_views, cache
from flask import render_template, session, json, request, current_app, jsonify
from flask_login import login_required, current_user
from modules.utils.bbac import bbac_view, login_required
from modules.admin.branches import Branches
from modules.admin.users import Users
from modules.admin.teams import Teams
from datetime import timedelta, datetime
branches = Branches()


@app_views.route("/", strict_slashes=False, methods=['GET'])
def home():
    """
    Render the homepage template on the / route

    Returns:
        A rendered template of the website homepage
    """
    messages = session.get('messages')
    date = datetime.now()
    data = json.loads(messages) if messages else {}
    session['messages'] = json.dumps({})
    return render_template('auth/home.html', messages=data, date=date, next=request.args.get('next'))

@app_views.route("/about", strict_slashes=False, methods=['GET'])
def about():
    """
    Render the about template on the /about route

    Returns:
        A rendered template of the website about
    """
    messages = session.get('messages')
    date = datetime.now()
    data = json.loads(messages) if messages else {}
    session['messages'] = json.dumps({})
    return render_template('auth/about.html', messages=data, date=date, next=request.args.get('next'))

@app_views.route("/services", strict_slashes=False, methods=['GET'])
def services():
    """
    Render the services template on the /services route

    Returns:
        A rendered template of the website services
    """
    messages = session.get('messages')
    date = datetime.now()
    data = json.loads(messages) if messages else {}
    session['messages'] = json.dumps({})
    return render_template('auth/services.html', messages=data, date=date, next=request.args.get('next'))

@app_views.route("/login", strict_slashes=False, methods=['GET'])
def index():
    """
    Render the homepage template on the /login route

    Returns:
        A rendered template of the website homepage
    """
    messages = session.get('messages')
    data = json.loads(messages) if messages else {}
    session['messages'] = json.dumps({})
    return render_template('auth/login.html', messages=data, next=request.args.get('next'))

@app_views.route("/client/login", strict_slashes=False, methods=['GET'])
def client_login():
    """
    Render the homepage template on the /client/login route

    Returns:
        A rendered template of the website client login
    """
    date = datetime.now()
    messages = session.get('messages')
    data = json.loads(messages) if messages else {}
    session['messages'] = json.dumps({})
    return render_template('auth/client_login.html', messages=data, date=date, next=request.args.get('next'))


@app_views.route('/home', methods=['GET'], strict_slashes=False)
@cache.cached(timeout=2)
@bbac_view
@login_required
def dashboard_home():
    """
    Renders the homepage of the dashboard on the /dashboard route.

    Returns:
        A rendered template of the dashboard homepage
    """
    users = Users().get_all()
    branches_table = Branches()
    teams_table = Teams()

    # get all branches
    all_branches = branches_table.get_all()  # Get all branches for
    # get all teams
    all_teams = teams_table.get_all()



    today = datetime.now()
    yesterday = today - timedelta(days=1)
    tomorrow = today + timedelta(days=1)
    next_3_days = today + timedelta(days=3)
    next_7_days = today + timedelta(days=7)
    start_of_week = (today - timedelta(days=today.weekday()))
    end_of_week = (start_of_week + timedelta(days=6))
    year_start = datetime(today.year, 1, 1)
    month_start = datetime(today.year, today.month, 1)
    this_week_date_string = '{}-{}'.format(start_of_week.strftime('%d/%m/%Y'), end_of_week.strftime('%d/%m/%Y'))
    yesterday_date_string = '{}-{}'.format(yesterday.strftime('%d/%m/%Y'), yesterday.strftime('%d/%m/%Y'))
    today_date_string = '{}-{}'.format(today.strftime('%d/%m/%Y'), today.strftime('%d/%m/%Y'))
    tomorrow_date_string = '{}-{}'.format(tomorrow.strftime('%d/%m/%Y'), tomorrow.strftime('%d/%m/%Y'))
    next_3_days_string = '{}-{}'.format(today.strftime('%d/%m/%Y'), next_3_days.strftime('%d/%m/%Y'))
    next_7_days_string = '{}-{}'.format(today.strftime('%d/%m/%Y'), next_7_days.strftime('%d/%m/%Y'))
    ytd_date_string = '{}-{}'.format(year_start.strftime('%d/%m/%Y'), today.strftime('%d/%m/%Y'))
    mtd_date_string = '{}-{}'.format(month_start.strftime('%d/%m/%Y'), today.strftime('%d/%m/%Y'))
    

    # Add this section to get filter date if needed
    filter_from_date = None
    can_view_all_data = current_user.permissions and current_user.permissions.all_branches_data
    if not can_view_all_data and current_user.branch:
        filter_from_date = current_user.branch.data_capping_from
        current_app.logger.debug(f"Filter from date: {filter_from_date}")

    # new P.A.R
    # P.A.R section with modifications
    def get_filtered_data(query_func, **kwargs):
        if filter_from_date and not can_view_all_data:
            kwargs['from_date'] = filter_from_date
        return query_func(**kwargs)


    return render_template('dashboard/index.html', page='home',
                           users=users,
                           branches=all_branches,
                           teams=all_teams,

                           this_week_date_string=this_week_date_string, yesterday_date_string=yesterday_date_string, 
                           today_date_string=today_date_string, next_3_days_string=next_3_days_string,
                           next_7_days_string=next_7_days_string, tomorrow_date_string=tomorrow_date_string,
                           ytd_date_string=ytd_date_string, mtd_date_string=mtd_date_string,
                           filter_from_date=filter_from_date,
                           )


@app_views.route('/api/switch-view', methods=['POST'])
@login_required
def switch_view():
    data = request.get_json()
    view_type = data.get('view_type')
    
    if view_type not in ['all', 'branch', 'team']:
        return jsonify({'error': 'Invalid view type'}), 400
        
    # Check permissions
    if view_type == 'all' and not (current_user.permissions.all_branches_data or 
        current_user.user_group.initials.lower() == 'admin'):
        return jsonify({'error': 'Permission denied'}), 403
        
    session['view_type'] = view_type
    return jsonify({'success': True})

@app_views.route('/switch_branch', methods=['POST'])
@login_required
def switch_branch():
    """
    Handle branch switching for privileged users.
    Updates session with selected branch info.
    """
    data = request.get_json()
    branch_id = data.get('branch_id')
    branch_name = data.get('branch_name')
    
    # Update session
    session['selected_branch_id'] = branch_id
    session['selected_branch_name'] = branch_name
    session['view_type'] = 'branch'
    
    return jsonify({'success': True})

@app_views.route('/switch_team', methods=['POST'])
@login_required
def switch_team():
    """
    Handle team switching for privileged users.
    Updates session with selected team info.
    """
    data = request.get_json()
    team_id = data.get('team_id')
    team_name = data.get('team_name')
    
    # Update session
    session['selected_team_id'] = team_id
    session['selected_team_name'] = team_name
    session['view_type'] = 'team'
    
    return jsonify({'success': True})
