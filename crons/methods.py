"""
Module contains methods to be run by a cron job.
"""
from wsgi import app

# EXAMPLE
def send_happy_holidays_sms():
    """
    Send happy holidays SMS to all members
    """
    with app.app_context():
        from datetime import datetime, timedelta
            
