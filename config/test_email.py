import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app
from flask_mail import Message
from modules.admin.company import Company

def test_email():
    # Create the app with all configurations
    if not os.environ.get("TEST_EMAIL_RECIPIENT"):
        raise RuntimeError("Set TEST_EMAIL_RECIPIENT before sending test email")
    app = create_app()

    with app.app_context():
        try:
            # Get company details
            company_table = Company()
            company = company_table.get()

            company_name = company.name if company else 'SYSTEM'

            msg = Message(
                subject=f'Test Email from {company_name}',
                sender=(company_name, 'info@bcakenya.net'),
                recipients=[os.environ['TEST_EMAIL_RECIPIENT']]
            )

            msg.body = f"""
            This is a test email from {company_name}.

            -----
            Regards,
            Admin
            {company.initials if company else 'SYSTEM'}
            """

            msg.html = f"""
            <p>This is a test email from {company_name}.</p>
            <br>
            <p>-----<br>
            Regards,<br>
            Admin<br>
            <strong>{company.initials if company else 'SYSTEM'}</strong></p>
            """

            from modules.utils.mailer import mail
            mail.send(msg)
            print("Email sent successfully!")
        except Exception as e:
            print(f"Error sending email: {str(e)}")

if __name__ == '__main__':
    test_email()
