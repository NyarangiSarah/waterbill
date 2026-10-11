"""
Module contains the base initialization of the flask wsgi web application
"""
import os
from views.api2.customers import mobile_customer_bp
from views.api2.vending_point import mobile_vending_bp
from views.api2.meter_reading import mobile_meter_reading_bp
from views.api2.payment import mobile_payment_bp

from flask import Flask, session, g, request, jsonify
from flask_login import current_user
from flask_cors import CORS
from flask_migrate import Migrate
from views import app_views, cache
from db.create import db, create_super_user
from config import config
from flask_login import LoginManager
from modules.utils.mailer import mail
from modules.utils.service_auth import valid_service_bearer
from modules.admin.users import Users
from modules.flask_filters import load_flask_filters
from datetime import timedelta
from flask_compress import Compress
from db.models import *
#from flask_jwt_extended import JWTManager
#from views.auth import auth_bp

#jwt = JWTManager()
migrate = Migrate(compare_type=True)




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
    """Load config and reject a production deployment without essential secrets."""
    deployment = os.getenv("PROJECT_ENV", "development").lower()
    if deployment == "production":
        missing = [key for key in ("SECRET_KEY", "DB_URL", "MOBILE_API_TOKEN")
                   if not os.getenv(key)]
        if missing:
            raise RuntimeError("Missing production settings: " + ", ".join(missing))
        if any(os.environ[key].startswith(("REPLACE_", "CHANGE_ME"))
               for key in ("SECRET_KEY", "MOBILE_API_TOKEN")):
            raise RuntimeError("Replace all example production secrets")
        if len(os.environ["SECRET_KEY"]) < 32 or len(os.environ["MOBILE_API_TOKEN"]) < 32:
            raise RuntimeError("Production secrets must contain at least 32 characters")
        if os.environ["DB_URL"].startswith("sqlite:"):
            raise RuntimeError("A production PostgreSQL DB_URL is required")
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

    @flask_app.before_request
    def protect_mobile_api():
        # These legacy endpoints expose billing, payments, and personal data.
        # Reject anonymous calls; a shared token is suitable ONLY for trusted
        # server-side clients, not installed consumer mobile applications.
        if request.blueprint not in {
            "mobile_customer_bp", "mobile_vending_bp",
            "mobile_meter_reading_bp", "mobile_payment_bp",
        }:
            return None
        configured = flask_app.config.get("MOBILE_API_TOKEN")
        if not configured or len(configured) < 32:
            return jsonify({"error": "Mobile API authentication is not configured"}), 503
        if not valid_service_bearer(request.headers.get("Authorization"), configured):
            return jsonify({"error": "Authentication required"}), 401
        # This repository has no live provider verification adapter. Reject
        # money-changing HTTP requests in production, regardless of service
        # token, to avoid recording a forged claim as settled funds.
        money_endpoints = {
            "mobile_payment_bp.create_payment",
            "mobile_payment_bp.apply_bill_settlement",
            "mobile_payment_bp.reverse_recorded_payment",
        }
        if request.endpoint in money_endpoints:
            if (os.getenv("PROJECT_ENV", "development").lower() == "production"
                    or not flask_app.config.get("ALLOW_TEST_PAYMENT_INGESTION", False)):
                return jsonify({"error":
                    "Payment operations disabled pending verified provider integration"}), 503
        return None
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