from modules.base_utils import BaseUtils
from db.models.admin.user import User, UserSchema
from db.models.admin.user_group import UserGroup
from modules.utils.mailer import send_email, send_mail_flask
from modules.utils.encryption import encrypt, check_password
from modules.utils.files import upload_file
from modules.admin.permissions import Permissions
from flask import request
import os
from modules.admin.company import Company

SITE_URL = os.environ.get('SITE_URL') or 'http://localhost:5000'


class Users(BaseUtils):
    """
    Class to handle user related operations
    """
    def __init__(self):
        """
        Initialize the class
        """
        super().__init__(model=User, schema=UserSchema)

    @staticmethod
    def serialize_one(user: User) -> dict:
        """
        Serialize one user

        Args:
            user: A User object

        Returns:
            A serialized user
        """
        branch = user.branch
        user_group = user.user_group
        serialized_user = user.serialize()
        serialized_user['branch'] = branch.serialize() if branch else None
        serialized_user['user_group'] = user_group.serialize()
        
        return serialized_user

    def serialize_many(self, users: list) -> list:
        """
        Serialize many users

        Args:
            users: A list of User objects

        Returns:
            A list of serialized users
        """
        data = [self.serialize_one(user) for user in users]
        return data

    def register_users(self, data: dict):
        """
        Registers a user
        """
        permissions_tb = Permissions()
        email = data.get('email')
        id_no = data.get('id_no')
        user = self.get(email=email)
        if user:
            raise ValueError('User with that email \'{}\' already exists'.format(email))
        user_with_id_no = self.get(id_no=id_no)
        if user_with_id_no:
            raise ValueError('User with that id number \'{}\' already exists'.format(id_no))
        user_with_phone = self.get(phone=data.get('phone'))
        if user_with_phone:
            raise ValueError('User with phone number {} already exists'.format(data.get('phone')))
        allowed = {
            'name', 'email', 'phone', 'id_no', 'branch_id', 'user_group_id',
            'team_id', 'nssf_no', 'nhif_no',
        }
        if set(data) - allowed - {'cluster'} or not all(data.get(key) for key in (
                'name', 'email', 'phone', 'id_no', 'branch_id', 'user_group_id')):
            raise ValueError('Invalid registration fields')
        mutable_dict = {key: value for key, value in data.items()
                        if key in allowed and value not in ('', None)}
        # False/new-user state is SERVER-OWNED, not accepted from the form.
        mutable_dict['user_verified'] = False
        mutable_dict['has_reset_password'] = True
        mutable_dict['active_inactive_status'] = None
        raw_password = self.unique_id()
        encrypted_password = encrypt(raw_password)
        if 'team_id' in mutable_dict:
            from db.models.admin.team import Team
            from modules.auth.admin_policy import validate_team_scope
            team = Team.query.filter_by(id=mutable_dict['team_id']).first()
            if team is None:
                raise ValueError('Invalid team')
            try:
                validate_team_scope(
                    user_branch_id=int(mutable_dict['branch_id']),
                    team_branch_id=team.branch_id,
                )
            except (TypeError, ValueError) as exc:
                raise ValueError('Team must belong to the selected branch') from exc
        mutable_dict['password'] = encrypted_password
        
        # Create user
        user = self.create(**mutable_dict)
        # Update user permissions
        permissions_tb.determine_permissions(user)

        mutable_dict['password'] = raw_password
        mutable_dict['url'] = '{}/auth/register/verify'.format(SITE_URL)

        # save image to db
        file = request.files.get('passport')
        if file:
            file_name = upload_file(file)
            user.update_mult_cols(passport_img=file_name)

        # Get company details
        company = Company().get()
        company_initials = company.initials if company else 'SYSTEM'

        # send email to user
        send_mail_flask([user.email], f'User registration {company_initials}', 'auth/user_reg_email_template.html', **mutable_dict)
        return user

    def get_all_and_serialize(self) -> list:
        """
        Gets all the users and serializes them

        Returns:
            A list of serialized users
        """
        users = self.get_all()
        data = self.serialize_many(users)
        return data
    
    def get_all_and_serialize_for_disbursement_only(self) -> list:
        """
        Gets all the users for disbursement only
        """
        users = self.get_all_for_disbursement_only()
        data = self.serialize_many(users)
        return data

    def get_all_verified_users(self) -> list:
        """
        Gets all verified users

        Returns:
            A list of verified users
        """
        users = self.get_all(user_verified=True)
        data = self.serialize_many(users)
        return data

    def unverified_accounts(self) -> list:
        """
        Gets all unverified accounts

        Returns:
            A list of unverified accounts
        """
        users = self.get_all(user_verified=False)
        data = self.serialize_many(users)
        return data

    def decline_user_registration(self, user_id: str) -> None:
        """
        Declines a user registration
        """
        user = self.get(id=user_id)
        if not user:
            raise ValueError('User does not exist')
        
        # Move import inside function to avoid circular import
        from modules.admin.company import Company
        company_table = Company()
        company = company_table.get()
        company_name = company.name if company else 'SYSTEM'
        
        user.delete()
        email_message = f'Sorry, your registration with {company_name} website was rejected. ' \
                        'Please contact the administrator or HR for details.'
        send_email(f"User registration {company_name}", "info@bcakenya.net", [user.email], email_message)

    def approve_user_registration(self, user_id: str) -> None:
        """
        Approves a user registration
        """
        user = self.get(id=user_id)
        if not user:
            raise ValueError('User does not exist')
        
        # Move import inside function to avoid circular import
        from modules.admin.company import Company
        company_table = Company()
        company = company_table.get()
        company_name = company.name if company else 'SYSTEM'
        
        user.user_verified = True
        user.has_reset_password = False
        user.save()

        email_message = f'Welcome to {company_name}. Your registration was successful. You can now login to the website.'
        send_email(f"User registration {company_name}", "info@bcakenya.net", [user.email], email_message)

    def verify_user_registration(self, form_data: dict) -> None:
        """
        Verifies a user registration

        Args:
            form_data: A dict containing the user id and the verification code

        Returns:
            None

        Raises:
            ValueError: If the user does not exist
        """
        email = form_data.get('email')
        current_password = form_data.get('current_password')
        existing_user: User = self.get(email=email)
        if not existing_user:
            raise ValueError('Error. User does not exist.')
        if existing_user.user_verified:
            raise ValueError('User already verified')
        if not check_password(current_password, existing_user.password):
            raise ValueError('Invalid current password value. Use the password sent in email to verify your account')
        new_password = form_data.get('new_password')
        encrypted_pass = encrypt(new_password)
        existing_user.update_mult_cols(user_verified=True, has_reset_password=False, password=encrypted_pass)

    def verify_user_pass_reset(self, form_data: dict) -> None:
        """
        Verifies a user registration

        Args:
            form_data: A dict containing the user id and the verification code

        Returns:
            None

        Raises:
            ValueError: If the user does not exist
        """
        email = form_data.get('email')
        current_password = form_data.get('current_password')
        existing_user: User = self.get(email=email)
        if not existing_user:
            raise ValueError('Error. User does not exist.')
        if not check_password(current_password, existing_user.password):
            raise ValueError('Invalid current password value. Use the password sent in email to verify your account')
        new_password = form_data.get('new_password')
        encrypted_pass = encrypt(new_password)
        existing_user.update_mult_cols(user_verified=True, has_reset_password=False,
                                       password=encrypted_pass)

    def resend_verification_email(self, user: User) -> None:
        """
        Resends the verification email to a user

        Args:
            user: The user to resend the email to

        Returns:
            None

        Raises:
            ValueError: If the user does not exist
        """
        url = '{}/auth/register/verify'.format(SITE_URL)
        self.reset_password(user, url)

    def reset_password(self, user: User, url: str = None) -> None:
        """
        Resets the password of a user

        Args:
            user: The user to reset the password of
            url: The url to redirect to after resetting the password

        Returns:
            None

        Raises:
            ValueError: If the user does not exist
        """
        url = url or '{}/auth/reset'.format(SITE_URL)
        raw_password = self.unique_id()
        encrypted_password = encrypt(raw_password)
        user.update_mult_cols(password=encrypted_password, has_reset_password=True)
        
        # Get company details
        company = Company().get()
        company_initials = company.initials if company else 'SYSTEM'
        
        serialized_user = user.serialize()
        serialized_user['password'] = raw_password
        mutable_dict = {'email': user.email, 'url': url, **serialized_user}
        send_mail_flask([user.email], f'User registration {company_initials}', 'auth/user_reg_email_template.html', **mutable_dict)

    def get_bdos(self, branch_id=None) -> list:
        """
        Gets all the bdos

        Returns:
            A list of serialized bdos
        """
        query = self.Model.query.filter_by(user_group_id=2)
        if branch_id:
            query = query.filter_by(branch_id=branch_id)
        return query.all()
    
    def get_all_users_by_branch(self, branch_id: str) -> list:
        """
        Gets all users for a specific branch.

        Args:
            branch_id: The ID of the branch to filter users by.

        Returns:
            A list of serialized users belonging to the specified branch.
        """
        users = self.get_all(branch_id=branch_id)
        return self.serialize_many(users)
