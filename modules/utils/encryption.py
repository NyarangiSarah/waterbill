"""
Module contains functions for encryption and decryption of data.
"""
from werkzeug.security import generate_password_hash, check_password_hash


def encrypt(password: str) -> str:
    """
    Encrypts a password using the generate_password_hash function from the
    werkzeug.security module.

    Args:
        password (str): The password to encrypt.

    Returns:
        str: The encrypted password.
    """
    return generate_password_hash(password)


def check_password(password: str, hashed_password: str) -> bool:
    """
    Checks if a password matches a hashed password using the check_password_hash
    function from the werkzeug.security module.

    Args:
        password (str): The password to check.
        hashed_password (str): The hashed password to check against.

    Returns:
        bool: True if the password matches the hashed password, False otherwise.
    """
    return check_password_hash(hashed_password, password)
