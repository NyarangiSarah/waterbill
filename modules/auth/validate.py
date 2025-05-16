"""
Module contains validation functions for authentication.
"""
import re


def is_valid_email(email: str) -> bool:
    """
    Check if the email is valid.

    Args:
        email (str): The email to check.

    Returns:
        bool: True if the email is valid, False otherwise.
    """
    if len(email) > 7:
        if re.match("^.+@(\[?)[a-zA-Z0-9-.]+.([a-zA-Z]{2,3}|[0-9]{1,3})(]?)$", email) is not None:
            return True
    return False


def user_exists(email: str) -> bool:
    """
    Check if the user exists.

    Args:
        email (str): The email to check.

    Returns:
        bool: True if the user exists, False otherwise.
    """
    from modules.admin.users import Users
    user = Users().get(email=email)
    if not user:
        return False
    return True

