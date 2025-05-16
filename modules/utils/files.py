"""
Consists of methods for working with files
"""
import os
from werkzeug.utils import secure_filename
from flask import current_app, request, copy_current_request_context
import uuid


def upload_file(file) -> str:
    """
    Uploads a file to the server

    Args:
        file (FileStorage): File to be uploaded, from the request form

    Returns:
        str: Filename of the uploaded file
    """
    filename_secure = secure_filename(file.filename.replace(' ', '-'))
    upload_folder = current_app.config['UPLOAD_FOLDER']
    unique_id = str(uuid.uuid4())
    filename = f"{unique_id}-{filename_secure}"
    path = os.path.join(upload_folder, filename)
    file.save(path)
    return filename



def user_reg_upload_files(files_dict, user_id_no: int) -> None:
    """
    Uploads a file to the server

    Args:
        files_dict: the name of the file to pick from the request form object
        user_id_no (int): User's id number

    Returns:
        str: Filename of the uploaded file
    """
    from modules.admin.users import Users
    from db.models.admin.user import User
    file = files_dict.get('passport')

    filename_secure = secure_filename(file.filename.replace(' ', '-'))
    upload_folder = current_app.config['UPLOAD_FOLDER']
    unique_id = str(uuid.uuid4())
    filename = f"{unique_id}-{filename_secure}"
    path = os.path.join(upload_folder, filename)
    file.save(path)
    users_table = Users()
    user: User = users_table.get(id_no=user_id_no)
    if user:
        user.update_mult_cols(passport_img=filename)

