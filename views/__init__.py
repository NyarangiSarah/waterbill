from flask import Blueprint
from flask_caching import Cache
import json
from modules.admin.company import Company
#from views.auth import auth_bp

app_views = Blueprint('app_views', __name__, url_prefix='/')
# app.register_blueprint(auth_bp, url_prefix='/auth')
cache = Cache(config={'CACHE_TYPE': 'SimpleCache', 'CACHE_DEFAULT_TIMEOUT': 300})

# Create a context processor to make company data available in all templates
@app_views.context_processor
def inject_company():
    """
    Makes company data available to all templates
    """
    try:
        company = Company().get()
        return {'companies': company}
    except:
        return {'companies': None}

if app_views:
    from views.errors_handlers import *
    from views.index import *
    from views.auth import *
    from views.dashboard import *
    from views.admin import *
    from views.users import *
    from views.properties import *
    
    from views.api.users import *
    from views.api.clusters import *
    from views.api.branches import *
    from views.api.company import *
    from views.api.properties import *

