from modules.base_utils import BaseUtils
from db.models.admin.client import Client, ClientSchema
from modules.utils.mailer import send_email, send_mail_flask
from modules.utils.encryption import encrypt, check_password
from modules.utils.files import upload_file
from flask import request
import os
from modules.admin.company import Company

SITE_URL = os.environ.get('SITE_URL') or 'http://localhost:5000'


class Clients(BaseUtils):
    """
    Class to handle client related operations
    """
    def __init__(self):
        """
        Initialize the class
        """
        super().__init__(model=Client, schema=ClientSchema)

    @staticmethod
    def serialize_one(client: Client) -> dict:
        """
        Serialize one client

        Args:
            client: A Client object

        Returns:
            A serialized client
        """
        serialized_client = client.serialize()
        
        return serialized_client

    def serialize_many(self, clients: list) -> list:
        """
        Serialize many clients

        Args:
            clients: A list of Client objects

        Returns:
            A list of serialized clients
        """
        data = [self.serialize_one(client) for client in clients]
        return data

    def register_clients(self, data: dict):
        """
        Registers a client
        """
        email = data.get('email')
        phone = data.get('phone')

        client = self.get(email=email)
        if client:
            raise ValueError('Client with that email \'{}\' already exists'.format(email))
        
        client_with_phone = self.get(phone=phone)
        if client_with_phone:
            raise ValueError('Client with phone number {} already exists'.format(phone))
        
        mutable_dict = data.copy()
        raw_password = self.unique_id()
        encrypted_password = encrypt(raw_password)
        mutable_dict['password'] = encrypted_password
        
        # Create client
        client = self.create(**mutable_dict)

        mutable_dict['password'] = raw_password
        mutable_dict['url'] = '{}/auth/register/verify'.format(SITE_URL)

        # save image to db
        file = request.files.get('passport')
        if file:
            file_name = upload_file(file)
            client.update_mult_cols(passport_img=file_name)

        # Get company details
        company = Company().get()
        company_initials = company.initials if company else 'SYSTEM'

        # send email to client
        send_mail_flask([client.email], f'User registration {company_initials}', 'auth/user_reg_email_template.html', **mutable_dict)
        return client

    def get_all_and_serialize(self) -> list:
        """
        Gets all the clients and serializes them

        Returns:
            A list of serialized clients
        """
        clients = self.get_all()
        data = self.serialize_many(clients)
        return data
    
    def get_all_and_serialize_for_disbursement_only(self) -> list:
        """
        Gets all the clients for disbursement only
        """
        clients = self.get_all_for_disbursement_only()
        data = self.serialize_many(clients)
        return data

    def get_all_verified_clients(self) -> list:
        """
        Gets all verified clients

        Returns:
            A list of verified clients
        """
        clients = self.get_all(client_verified=True)
        data = self.serialize_many(clients)
        return data

    def unverified_accounts(self) -> list:
        """
        Gets all unverified accounts

        Returns:
            A list of unverified accounts
        """
        clients = self.get_all(client_verified=False)
        data = self.serialize_many(clients)
        return data

    def decline_client_registration(self, client_id: str) -> None:
        """
        Declines a client registration
        """
        client = self.get(id=client_id)
        if not client:
            raise ValueError('Client does not exist')
        
        # Move import inside function to avoid circular import
        from modules.admin.company import Company
        company_table = Company()
        company = company_table.get()
        company_name = company.name if company else 'SYSTEM'
        
        client.delete()
        email_message = f'Sorry, your registration with {company_name} website was rejected. ' \
                        'Please contact the administrator or HR for details.'
        send_email(f"User registration {company_name}", "info@bcakenya.net", [client.email], email_message)

    def approve_client_registration(self, client_id: str) -> None:
        """
        Approves a client registration
        """
        client = self.get(id=client_id)
        if not client:
            raise ValueError('Client does not exist')
        
        # Move import inside function to avoid circular import
        from modules.admin.company import Company
        company_table = Company()
        company = company_table.get()
        company_name = company.name if company else 'SYSTEM'
        
        client.client_verified = True
        client.has_reset_password = False
        client.save()

        email_message = f'Welcome to {company_name}. Your registration was successful. You can now login to the website.'
        send_email(f"User registration {company_name}", "info@bcakenya.net", [client.email], email_message)

    def verify_client_registration(self, form_data: dict) -> None:
        """
        Verifies a client registration

        Args:
            form_data: A dict containing the client id and the verification code

        Returns:
            None

        Raises:
            ValueError: If the client does not exist
        """
        email = form_data.get('email')
        current_password = form_data.get('current_password')
        existing_client: Client = self.get(email=email)
        if not existing_client:
            raise ValueError('Error. Client does not exist.')
        if existing_client.client_verified:
            raise ValueError('Client already verified')
        if not check_password(current_password, existing_client.password):
            raise ValueError('Invalid current password value. Use the password sent in email to verify your account')
        new_password = form_data.get('new_password')
        encrypted_pass = encrypt(new_password)
        existing_client.update_mult_cols(client_verified=True, has_reset_password=False, password=encrypted_pass)

    def verify_client_pass_reset(self, form_data: dict) -> None:
        """
        Verifies a client registration

        Args:
            form_data: A dict containing the client id and the verification code

        Returns:
            None

        Raises:
            ValueError: If the client does not exist
        """
        email = form_data.get('email')
        current_password = form_data.get('current_password')
        existing_client: Client = self.get(email=email)
        if not existing_client:
            raise ValueError('Error. Client does not exist.')
        if not check_password(current_password, existing_client.password):
            raise ValueError('Invalid current password value. Use the password sent in email to verify your account')
        new_password = form_data.get('new_password')
        encrypted_pass = encrypt(new_password)
        existing_client.update_mult_cols(client_verified=True, has_reset_password=False,
                                       password=encrypted_pass)

    def resend_verification_email(self, client: Client) -> None:
        """
        Resends the verification email to a client

        Args:
            client: The client to resend the email to

        Returns:
            None

        Raises:
            ValueError: If the client does not exist
        """
        url = '{}/auth/register/verify'.format(SITE_URL)
        self.reset_password(client, url)

    def reset_password(self, client: Client, url: str = None) -> None:
        """
        Resets the password of a client

        Args:
            client: The client to reset the password of
            url: The url to redirect to after resetting the password

        Returns:
            None

        Raises:
            ValueError: If the client does not exist
        """
        url = url or '{}/auth/reset'.format(SITE_URL)
        raw_password = self.unique_id()
        encrypted_password = encrypt(raw_password)
        client.update_mult_cols(password=encrypted_password, has_reset_password=True)
        
        # Get company details
        company = Company().get()
        company_initials = company.initials if company else 'SYSTEM'
        
        serialized_client = client.serialize()
        serialized_client['password'] = raw_password
        mutable_dict = {'email': client.email, 'url': url, **serialized_client}
        send_mail_flask([client.email], f'User registration {company_initials}', 'auth/user_reg_email_template.html', **mutable_dict)

    

    
