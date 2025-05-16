from flask_mail import Message
from typing import List
from flask_mail import Mail
from flask import render_template

mail = Mail()


def send_email(subject: str, sender: str,
               recipients: List, html_body: str) -> None:
    """
    Email the given recipients.

    Args:
        subject: The subject of the email.
        sender: The sender of the email.
        recipients: The recipients of the email.
        html_body: The html body of the email.

    Returns:
        None
    """
    msg = Message(subject, sender=sender, recipients=recipients)
    msg.html = html_body
    mail.send(msg)


def send_mail_flask(to, subject, template, **kwargs):
    """
    Method used to send email to respective recipients

    Args:
        to (list): list of emails of the recipients
        subject (str): string subject for the email
        template (str): name of the template to be used to render the email

    Returns:
        None
    """
    try:
        # Move import inside function to avoid circular import
        from modules.admin.company import Company
        
        # Get company details for the email
        company_table = Company()
        company = company_table.get()
        
        # Add company to kwargs for template rendering
        kwargs['companies'] = company
        
        # Test template rendering separately
        html_content = render_template(template, **kwargs)
        print("Template rendered successfully:")
        print(html_content[:200])  # Print first 200 chars
        
        msg = Message(
            subject=subject, 
            sender=(f"{company.name if company else 'SYSTEM'}", 'info@bcakenya.net'), 
            recipients=to
        )
        
        # Add both plain text and HTML versions
        msg.body = f"""
        Hello {kwargs.get('name', 'User')},

        Your system access credentials have been created/reset. Please use the information below to login:

        URL: {kwargs.get('url')}
        Email: {kwargs.get('email')}
        Password: {kwargs.get('password')}

        You should be prompted to change the password above on your first login.

        -----
        Regards,
        Admin
        {company.initials if company else 'SYSTEM'}
        """
        msg.html = render_template(template, **kwargs)
        print(f"Sending email to: {to}")
        print(f"Using template variables: {kwargs}")
        mail.send(msg)
        print(f"Email sent successfully to {to}")
    except Exception as e:
        print(f"Error sending email: {str(e)}")
        print(f"Recipients: {to}")
        print(f"Template variables: {kwargs}")
        # Re-raise the exception if you want the calling code to handle it
        raise
