"""
Contains all the configurations for flask app
"""
import secrets
# from os import environ
import os
from os import getenv
from dotenv import load_dotenv


load_dotenv()

JWT_SECRET_KEY = getenv('JWT_SECRET_KEY', None) or secrets.token_urlsafe(32)


secret_key = getenv('SECRET_KEY', None) or secrets.token_urlsafe(16)
db_url = getenv('DB_URL', None) or getenv('DATABASE_URL', None)


class Config(object):
    """
    Contains base configurations that will be used by the flask app
    """
    DEBUG = False
    TESTING = False
    UPLOAD_FOLDER = './static/uploads/'
    SECRET_KEY = secret_key

    # production 2 with encoded password
    __db_url = db_url or 'postgresql://bcakenya_admin:2eem,s&aVR2C@localhost:5432/bcakenya_db'
    SQLALCHEMY_DATABASE_URI = __db_url

    # Mailer settings
    MAIL_SERVER = getenv('MAIL_SERVER')
    MAIL_PORT = int(getenv('MAIL_PORT'))
    MAIL_USERNAME = getenv('MAIL_USERNAME')
    MAIL_PASSWORD = getenv('MAIL_PASSWORD')
    MAIL_DEFAULT_SENDER = ('COMPANY NAME', 'info@bcakenya.net')
    MAIL_USE_TLS = False
    MAIL_USE_SSL = True  # This is important for port 465

    # Cache
    CACHE_TYPE = "SimpleCache",  # Flask-Caching related configs
    CACHE_DEFAULT_TIMEOUT = 300

    # Africa's Talking Configuration
    AT_USERNAME = getenv('AT_USERNAME')
    AT_API_KEY = getenv('AT_API_KEY')
    AT_ENVIRONMENT = getenv('AT_ENVIRONMENT', 'production')
    USSD_CODE = getenv('USSD_CODE', '*483*45#')


class ProductionConfig(Config):
    """
    Contains configuration settings that will be used in
    production environment
    """
    # __db_url = db_url or 'postgresql://silicake_root:eUkTtxLc?;Ou@localhost:5432/db_name'
    # __db_url = db_url or 'postgresql://silicake_root:eUkTtxLc?;Ou@localhost:5432/db_name'
    # SQLALCHEMY_DATABASE_URI = __db_url
    DEBUG = False


class DevelopmentConfig(Config):
    """
    Contains configuration settings that will be used
    in development environment
    """
    SECRET_KEY = 'development'
    # __db_url = db_url or 'postgresql://postgres:root@localhost:5432/db_name'
    # SQLALCHEMY_DATABASE_URI = __db_url
    DEBUG = True
    # For development, you can override AT settings
    AT_ENVIRONMENT = 'sandbox'


class TestingConfig(Config):
    """
    Contains configuration setting that will be used in the
    testing environment
    """
    TESTING = True