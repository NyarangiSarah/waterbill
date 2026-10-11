"""Environment-based Flask configuration.

Never ship application secrets, passwords, or production database URIs in source.
Use .env locally (ignored by git); inject secrets from a secure secret store in
production. Deployment validation is performed by app.load_config.
"""
import os
import secrets

from dotenv import load_dotenv

load_dotenv(override=False)


def _flag(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"true", "1", "yes", "on"}


class Config:
    TESTING = False
    DEBUG = False
    SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_urlsafe(32)
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or SECRET_KEY
    SQLALCHEMY_DATABASE_URI = (
        os.getenv("DB_URL") or os.getenv("DATABASE_URL") or "sqlite:///waterbill-dev.db"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    REMEMBER_COOKIE_HTTPONLY = True
    UPLOAD_FOLDER = "./static/uploads/"

    # Independent recovery signing key; not the Flask session or API key.
    PASSWORD_RECOVERY_KEY = os.getenv("PASSWORD_RECOVERY_KEY")
    # Fixed public URL avoids Host-header poisoned password links.
    PASSWORD_RECOVERY_BASE_URL = os.getenv("PASSWORD_RECOVERY_BASE_URL")
    PROJECT_ENVIRONMENT = os.getenv("PROJECT_ENV", "development").lower()
    # Exact allowlisted HTTPS browser origin for Stage 10 staff operations.
    STAGING_ADMIN_ORIGIN = os.getenv('STAGING_ADMIN_ORIGIN')

    MAIL_SERVER = os.getenv("MAIL_SERVER")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "465"))
    MAIL_USERNAME = os.getenv("MAIL_USERNAME")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER", "no-reply@example.invalid")
    MAIL_USE_TLS = _flag("MAIL_USE_TLS")
    MAIL_USE_SSL = _flag("MAIL_USE_SSL", True)

    CACHE_TYPE = "SimpleCache"
    CACHE_DEFAULT_TIMEOUT = 300

    AT_USERNAME = os.getenv("AT_USERNAME")
    AT_API_KEY = os.getenv("AT_API_KEY")
    AT_ENVIRONMENT = os.getenv("AT_ENVIRONMENT", "sandbox")
    USSD_CODE = os.getenv("USSD_CODE")

    # A temporary protection mechanism for legacy server-to-server /api/mobile
    # endpoints. Never bundle or hardcode this in a public client application.
    MOBILE_API_TOKEN = os.getenv("MOBILE_API_TOKEN")
    # Staging-only independent HMAC key for read-only operator request grants.
    # A shared backend bearer cannot authorize cross-customer data exports.
    MOBILE_READ_TOKEN_SECRET = os.getenv("MOBILE_READ_TOKEN_SECRET")
    # Staging-only individual operator token; NEVER share with consumers or provider.
    OPERATOR_TOKEN_SECRET = os.getenv("OPERATOR_TOKEN_SECRET")
    MOBILE_SERVICE_ACTOR = "waterbill-internal-api"
    # Explicit staging-only switch; never enable unauthenticated provider claims
    # on production. Payment intake/settlement remains blocked in production
    # until a verified M-Pesa adapter and operator RBAC are implemented.
    ALLOW_TEST_PAYMENT_INGESTION = _flag("ALLOW_TEST_PAYMENT_INGESTION")
    # Disabled-by-default staging-only untrusted Daraja callback intake.
    # Gateway HMAC does NOT authenticate Safaricom or permit financial posting.
    STAGE12_DARAJA_STATUS_INTAKE_ENABLED = _flag('STAGE12_DARAJA_STATUS_INTAKE_ENABLED')
    STAGE12_DARAJA_INGRESS_SECRET = os.getenv('STAGE12_DARAJA_INGRESS_SECRET')



class ProductionConfig(Config):
    DEBUG = False
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True
    AT_ENVIRONMENT = os.getenv("AT_ENVIRONMENT", "production")


class DevelopmentConfig(Config):
    DEBUG = _flag("FLASK_DEBUG")
    # Stage 10 staff identity issuance demands a TLS-only session cookie.
    # In local development (not staging), regular HTTP remains available.
    SESSION_COOKIE_SECURE = os.getenv('PROJECT_ENV', 'development').lower() == 'staging'
    REMEMBER_COOKIE_SECURE = SESSION_COOKIE_SECURE


class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    MAIL_SUPPRESS_SEND = True
