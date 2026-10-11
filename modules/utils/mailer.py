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
    """Legacy template sender; never accept or log password-like secrets.

    Stage 7 moves all account enrollment/recovery emails to recovery_service.
    Remaining call sites must use non-credential notification templates only.
    """
    if any(k in kwargs for k in ('password', 'raw_password', 'token', 'secret')):
        raise ValueError('Sending credentials through legacy email is forbidden')
    from flask import current_app
    html = render_template(template, **kwargs)
    msg = Message(subject=subject, recipients=list(to))
    msg.body = 'A WaterBill account notification is available. Please sign in to view it.'
    msg.html = html
    mail.send(msg)
