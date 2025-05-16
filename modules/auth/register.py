from modules.auth.validate import is_valid_email, user_exists
from modules.utils.encryption import encrypt
from db.models.admin.user import User
from typing import Optional
from modules.admin.users import Users
from modules.admin.branches import Branches
from modules.admin.user_groups import UserGroups

users = Users()
branches = Branches()
user_groups = UserGroups()


def validate_register_data(data: dict) -> list:
    """
    Validates the data for registration.

    Args:
        data: A dictionary containing the user's data from request.form flask object.

    Returns:
        A list of errors if any.
    """
    errors = []
    alphas = ["name"]
    numerics = ["phone", "id_no"]
    for k, v in data.items():
        if len(v) < 1 or v.strip() == "":
            errors.append(f"{k} cannot be empty.")
        if k in alphas and not all(x.isalpha() or x.isspace() for x in v):
            errors.append(f"{k} must be letters only.")
        if k in numerics and not v.isdigit():
            errors.append(f"{k} must be numeric.")

    if is_valid_email(data["email"]) is False:
        errors.append("Email must be valid.")
    elif user_exists(data["email"]):
        errors.append("User with that email already exists.")

    if len(data["password"]) < 8:
        errors.append("Password must be at least 8 characters long.")
    elif len(data["confirm_password"]) < 8:
        errors.append("Confirm password must be at least 8 characters long.")
    elif data.get("password") != data.get("confirm_password"):
        errors.append("Passwords must match.")

    return errors


def create_user(data: dict) -> Optional[User]:
    """
    Creates a new user.

    Args:
        data: A dictionary containing the user's data from request.form flask object.

    Returns:
        A user object if successful, None if not.
    """
    name = data.get('name')
    email = data.get('email')
    phone = data.get('phone')
    id_no = data.get('id')
    user_type = data.get('user_type')
    branch_id = data.get('branch')
    password = encrypt(data.get('password'))

    branch = branches.get(id=branch_id)

    if not branch:
        return None
    user_group = user_groups.get(id=user_type)
    user = users.create(name=name, email=email, phone=phone,
                        id_no=id_no, branch=branch,
                        user_group=user_group, password=password)
    return user
