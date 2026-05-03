"""
Module contains the base initialization of the flask wsgi web application
"""
import os
from views.api2.customers import mobile_customer_bp
from views.api2.vending_point import mobile_vending_bp
from views.api2.meter_reading import mobile_meter_reading_bp
from views.api2.payment import mobile_payment_bp

from flask import Flask, session, g
from flask_login import current_user
from flask_cors import CORS
from flask_migrate import Migrate
from views import app_views, cache
from db.create import db, create_super_user
from config import config
from flask_login import LoginManager
from modules.utils.mailer import mail
from modules.admin.users import Users
from modules.flask_filters import load_flask_filters
from datetime import timedelta
from flask_compress import Compress
from db.models import *
#from flask_jwt_extended import JWTManager
#from views.auth import auth_bp

#jwt = JWTManager()
migrate = Migrate(compare_type=True)
proj_env = os.environ.get('PROJECT_ENV')




def initialize_login_manager(flask_app: Flask) -> None:
    """
    Initialize the flask login manager.

    Args:
        flask_app (Flask): The flask application object.

    Returns:
        None
    """
    login_manager = LoginManager()
    login_manager.login_view = 'app_views.index'
    login_manager.init_app(flask_app)

    @login_manager.user_loader
    def load_user(user_id):
        """
        This function is used to load a user from the database for authentication.

        Args:
            user_id: The user id of the user to be loaded.

        Returns:
            The user object.
        """
        return Users().get(id=user_id)


def load_config(flask_app: Flask) -> None:
    """
    Load the configurations for the application.

    Args:
        flask_app (Flask): The flask application object.

    Returns:
        None
    """
    if proj_env and proj_env == 'production':
        flask_app.config.from_object(config.ProductionConfig)
    else:
        flask_app.config.from_object(config.DevelopmentConfig)


def create_app():
    """
    Application initialization factory for the flask application
    Returns:
        flask application object
    """
    flask_app = Flask(__name__)

    # handle cross-origin resource sharing
    CORS(flask_app, resources={r"/api/mpesa/callback/*": {"origins": "*"}})

    # compress the response
    Compress(flask_app)

    # Setup logout after 10 minutes of inactivity
    @flask_app.before_request
    def before_request():
        session.permanent = True
        flask_app.permanent_session_lifetime = timedelta(minutes=60)
        session.modified = True
        g.user = current_user

    load_config(flask_app)
    # Initialize flask_sqlalchemy and migration objects
    db.init_app(flask_app)
    migrate.init_app(flask_app, db)
    # Initialize the mail
    mail.init_app(flask_app)
    # Register the views and jinja2 filters
    load_flask_filters(flask_app)
    flask_app.register_blueprint(app_views)
    flask_app.register_blueprint(mobile_customer_bp)
    flask_app.register_blueprint(mobile_vending_bp)
    flask_app.register_blueprint(mobile_meter_reading_bp)
    flask_app.register_blueprint(mobile_payment_bp)

    # initialize the login manager
    initialize_login_manager(flask_app)

    # Initialize JWT
    #jwt.init_app(flask_app)

    # initialize the cache
    cache.init_app(flask_app)

    return flask_app


def create_all_models():
    """
    Create all the models in the application.

    Called only with running manage.py script.
    """
    import sys
    app = create_app()
    with app.app_context():  # Use app context to access the database
        db.create_all()  # Remove the app argument
        super_user_email = sys.argv[2]
        create_super_user(app, super_user_email)