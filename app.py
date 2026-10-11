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
from flask_migrate import Migrate
from views import app_views, cache
from db.create import db, create_super_user
from config import config
from flask_login import LoginManager
from modules.utils.mailer import mail
from modules.utils.service_auth import valid_service_bearer, mobile_write_block_reason
from modules.utils.mobile_read_http import enforce_staging_read
from modules.auth.stage10_http import stage10_bp
from modules.payment.status_ingress_http import stage12_daraja_bp
from modules.utils.action_proof import (
    MAX_BODY_BYTES, verify_action_proof,
)
from modules.utils.staging_replay import redeem_proof, ReplayRejected
from modules.utils.operator_policy import (
    OperatorAuthError, parse_operator_bearer, verify_staging_token,
    financial_action_for_endpoint, validate_operator_user,
)
from modules.admin.users import Users
from modules.flask_filters import load_flask_filters
from datetime import timedelta
from flask_compress import Compress
from sqlalchemy.engine import make_url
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
        from db.create import db
        from db.models.admin.user import User
        user = db.session.get(User, user_id)
        if (user is None or user.user_verified is not True
                or user.active_inactive_status is not None
                or user.has_reset_password is not False
                or session.get('auth_epoch') != user.auth_epoch):
            return None
        return user


def load_config(flask_app: Flask) -> None:
    """Load config and reject a production deployment without essential secrets."""
    deployment = os.getenv("PROJECT_ENV", "development").lower()
    if deployment == "production":
        missing = [key for key in ("SECRET_KEY", "MOBILE_API_TOKEN") if not os.getenv(key)]
        if not (os.getenv("DB_URL") or os.getenv("DATABASE_URL")):
            missing.append("DB_URL or DATABASE_URL")
        if missing:
            raise RuntimeError("Missing production settings: " + ", ".join(missing))
        if any(os.environ[key].startswith(("REPLACE_", "CHANGE_ME"))
               for key in ("SECRET_KEY", "MOBILE_API_TOKEN")):
            raise RuntimeError("Replace all example production secrets")
        if len(os.environ["SECRET_KEY"]) < 32 or len(os.environ["MOBILE_API_TOKEN"]) < 32:
            raise RuntimeError("Production secrets must contain at least 32 characters")
        if (os.getenv("DB_URL") and os.getenv("DATABASE_URL")
                and os.environ["DB_URL"] != os.environ["DATABASE_URL"]):
            raise RuntimeError("DB_URL and DATABASE_URL cannot disagree")
        # Recovery is optional for a deployment; when unconfigured, recovery
        # endpoints fail closed and never rotate a password.
        if os.getenv("PASSWORD_RECOVERY_KEY") and os.getenv("PASSWORD_RECOVERY_KEY") in {
                os.environ["SECRET_KEY"], os.environ["MOBILE_API_TOKEN"],
                os.getenv("OPERATOR_TOKEN_SECRET")}:
            raise RuntimeError("Password recovery key must be independent")
        if os.environ["SECRET_KEY"] == os.environ["MOBILE_API_TOKEN"]:
            raise RuntimeError("SECRET_KEY and MOBILE_API_TOKEN must be different secrets")
        # Production legacy reads are disabled even with these credentials. If
        # read credentials are configured for testing, do not reuse other keys.
        read_key = os.getenv("MOBILE_READ_TOKEN_SECRET")
        if read_key and read_key in {
                os.environ["SECRET_KEY"], os.environ["MOBILE_API_TOKEN"],
                os.getenv("OPERATOR_TOKEN_SECRET"), os.getenv("PASSWORD_RECOVERY_KEY")}:
            raise RuntimeError("Mobile read signing key must be independent")
        try:
            db_url = make_url(os.getenv("DB_URL") or os.environ["DATABASE_URL"])
        except Exception as exc:
            raise RuntimeError("Invalid production database connection URL") from exc
        if not db_url.drivername.startswith("postgresql") or not db_url.database:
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

    # Provider-to-provider notifications do not need browser CORS. In
    # particular, do not grant wildcard browser access to payment callbacks.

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
        reason = mobile_write_block_reason(
            deployment=os.getenv("PROJECT_ENV", "development"),
            blueprint=request.blueprint,
            method=request.method,
            staging_payment_enabled=flask_app.config.get("ALLOW_TEST_PAYMENT_INGESTION", False),
        )
        if reason:
            return jsonify({"error": reason}), 503
        if request.method.upper() in {"GET", "HEAD"}:
            # Shared service bearer was checked above; the separate gate
            # validates current DB privileges and a request-bound read proof.
            return enforce_staging_read(flask_app, db)
        if request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
            # Do not allow the old shared bearer to authorize ANY financial
            # mutation on its own, even in the development/staging environment.
            # Unreviewed mobile customer/meter/vending changes are locked as
            # well: individual branch-to-resource ownership cannot be proven.
            if os.getenv("PROJECT_ENV", "development").lower() != "staging":
                return jsonify({"error": "Financial writes require isolated staging"}), 503
            try:
                action = financial_action_for_endpoint(request.endpoint)
            except OperatorAuthError:
                return jsonify({"error": "Write endpoint not enabled"}), 503
            try:
                operator_secret = flask_app.config.get("OPERATOR_TOKEN_SECRET")
                if not operator_secret or operator_secret in {
                    flask_app.config.get("SECRET_KEY"),
                    flask_app.config.get("MOBILE_API_TOKEN")
                }:
                    raise OperatorAuthError("Operator key must be independent")
                token = parse_operator_bearer(
                    request.headers.get("X-Operator-Authorization"))
                operator_id = verify_staging_token(token, operator_secret)
            except OperatorAuthError:
                return jsonify({"error": "Operator authentication required"}), 401
            # Stage 5: a reusable operator identity token alone is NOT a
            # payment-write credential. The one-time companion proof must be
            # cryptographically bound to the exact payment, raw body and key.
            if (request.query_string or request.content_length is None or
                    not 0 < request.content_length <= MAX_BODY_BYTES):
                return jsonify({"error": "Invalid financial request envelope"}), 400
            try:
                proof = verify_action_proof(
                    request.headers.get("X-Operator-Action-Proof"), token,
                    operator_secret, endpoint=request.endpoint,
                    method=request.method, path=request.path,
                    body=request.get_data(cache=True, as_text=False),
                    operation_key=request.headers.get("Idempotency-Key"),
                )
            except OperatorAuthError:
                return jsonify({"error": "Bound operation proof required"}), 401
            try:
                # Permission and active status come from the CURRENT database,
                # never from signed user-provided role claims.
                from db.models.admin.user import User
                operator = db.session.get(User, operator_id)
                validate_operator_user(operator, operator_id, action)
            except OperatorAuthError:
                return jsonify({"error": "Operator not authorized"}), 403
            except Exception:
                db.session.rollback()
                flask_app.logger.exception("Operator authorization database unavailable")
                return jsonify({"error": "Operator authorization unavailable"}), 503
            try:
                # This COMMIT must succeed before payment service code runs.
                # A failed business operation burns its proof, deliberately.
                redeem_proof(db.session, fingerprint=proof.fingerprint,
                             operator_id=operator_id, action=action)
            except ReplayRejected:
                return jsonify({"error": "Operation authorization was already used"}), 409
            except Exception:
                flask_app.logger.exception("Staging proof redemption unavailable")
                return jsonify({"error": "Operation authorization unavailable"}), 503
            g.operator_id = operator_id
            g.operator_action = action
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
    flask_app.register_blueprint(stage10_bp)
    flask_app.register_blueprint(stage12_daraja_bp)

    @flask_app.context_processor
    def inject_admin_csrf():
        # Browser-only nonce for authenticated administrator XHR requests.
        if current_user.is_authenticated:
            from modules.auth.admin_policy import csrf_for_session
            return {"admin_csrf_token": csrf_for_session(session)}
        return {"admin_csrf_token": ""}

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