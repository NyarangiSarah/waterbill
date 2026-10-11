from modules.base_utils import BaseUtils
from db.models.admin.client import Client, ClientSchema
from modules.utils.mailer import send_email, send_mail_flask
from modules.utils.encryption import encrypt, check_password
import secrets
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
        
        # Public registration cannot set password, verification or ORM IDs.
        allowed = {'name', 'email', 'phone', 'id_no'}
        if set(data) - allowed or not all(data.get(k) for k in ('name', 'email', 'phone')):
            raise ValueError('Invalid client registration fields')
        mutable_dict = {k: data[k] for k in allowed if k in data}
        mutable_dict['client_verified'] = False
        mutable_dict['has_reset_password'] = True
        mutable_dict['active_inactive_status'] = None
        mutable_dict['password'] = encrypt(secrets.token_urlsafe(48))
        from modules.auth.recovery_service import _configuration
        _configuration()
        client = self.create(**mutable_dict)
        from modules.auth.recovery_service import issue_account_link
        issue_account_link(client, purpose='invite', source_ip=request.remote_addr or 'unknown')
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
        raise ValueError('Legacy password verification is disabled; use the invitation link')

    def verify_client_pass_reset(self, form_data: dict) -> None:
        raise ValueError('Legacy temporary-password reset is disabled; use account recovery')

    def resend_verification_email(self, client: Client) -> None:
        from modules.auth.recovery_service import issue_account_link
        issue_account_link(client, purpose='invite', source_ip=request.remote_addr or 'admin')

    def reset_password(self, client: Client, url: str = None) -> None:
        from modules.auth.recovery_service import issue_account_link
        from modules.auth.recovery_service import _configuration
        _configuration()
        client.has_reset_password = True
        client.auth_epoch = (client.auth_epoch or 0) + 1
        client.save()
        issue_account_link(client, purpose='reset', source_ip=request.remote_addr or 'admin')
