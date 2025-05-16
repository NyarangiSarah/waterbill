"""
Import all models here before running the script to
create all the tables.
"""
import sys
from app import create_all_models
from db.models import *
from flask_migrate import Migrate, upgrade, init, migrate

"""
Migrates all the tables to the latest version or
creates the tables if they don't exist
"""


def drop_tables() -> None:
    """
    Drops tables in the models_class list.

    Returns:
        None
    """
    from db.create import db
    from wsgi import app

    if len(sys.argv) < 3:
        print('Usage: python manage.py drop_table <table_name>')
        sys.exit(1)
    model_name = sys.argv[2]

    with app.app_context():
        with app.app_context():
            model_class = globals().get(model_name)
            if model_class:
                try:
                    model_class.__table__.drop(db.engine)
                except Exception as e:
                    print("================= ERROR ====================")
                    print(str(e))
                    print("=============================================")
                    sys.exit(1)
            else:
                print('=============== Model class not found =====================')

def init_db() -> None:
    """
    Initialize database migrations
    """
    from wsgi import app
    
    with app.app_context():
        init()
        print("Database migrations initialized")

def migrate_db(message="Database update") -> None:
    """
    Create database migration
    """
    from wsgi import app
    
    with app.app_context():
        migrate(message=message)
        print("Database migration created")

def upgrade_db() -> None:
    """
    Upgrade database to latest migration
    """
    from wsgi import app
    
    with app.app_context():
        upgrade()
        print("Database upgraded")


command = sys.argv[1]

switch_cmd = {
    'create_models': create_all_models,
    'drop_table': drop_tables,
    'init_db': init_db,
    'migrate_db': migrate_db,
    'upgrade_db': upgrade_db
}

switch_cmd.get(command, lambda: print('Invalid command, commands -> [create_models, drop_table]'))()
# create_all_models()
