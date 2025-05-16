# import sys
import os
from flask_sqlalchemy import SQLAlchemy
from flask import Flask
from modules.utils.encryption import encrypt
from modules.utils.mailer import send_email, send_mail_flask

db = SQLAlchemy()
SITE_URL = os.environ.get('SITE_URL') or 'http://localhost:5000'

def create_user_group():
    """
    Create user groups
    """
    from modules.admin.user_groups import UserGroups
    user_groups = UserGroups()
    user_group_data = {
        "name": "Administrator",
        "initials": "Admin"
    }
    user_group = user_groups.create(**user_group_data)
    return user_group


def create_cluster():
    """
    Create a cluster
    """
    from modules.admin.clusters import Clusters
    clusters = Clusters()
    cluster_data = {
        'name': 'Eastern',
    }
    cluster = clusters.create(**cluster_data)
    return cluster


def create_branch():
    """
    Create a branch
    """
    from modules.admin.branches import Branches
    cluster = create_cluster()
    branches = Branches()
    branch_data = {
        'name': 'Thika road',
        'location': 'Roasters',
        'county': 'Nairobi',
        'cluster': cluster
    }
    branch = branches.create(**branch_data)
    return branch


def create_super_user(app: Flask, super_user_email) -> None:
    """
    Create a super user
    """
    from modules.admin.users import Users
    from modules.admin.permissions import Permissions

    with app.app_context():
        user_group = create_user_group()
        create_branch()
        # password = encrypt(sys.argv[1])
        users_table = Users()
        permissions_tb = Permissions()

        raw_password = users_table.unique_id()
        encrypted_password = encrypt(raw_password)

        admin_1 = {
            'name': 'Admin',
            'email': super_user_email,
            'phone': '0712345678',
            'id_no': 0000000,
            'password': encrypted_password,
            # 'email_verified': True,
            'user_verified': False,
            'user_group': user_group
        }
        # users_table.create(**admin_1)
        user = users_table.create(**admin_1)
        # add user permissions
        permissions_tb.determine_permissions(user)
        # continue
        admin_1['password'] = raw_password
        admin_1['url'] = '{}/auth/register/verify'.format(SITE_URL)
        send_mail_flask([admin_1['email']], 'User registration COMPANY NAME', 'auth/user_reg_email_template.html', **admin_1)