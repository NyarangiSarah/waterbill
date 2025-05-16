"""
Contains methods for time related operations.
"""
from datetime import date, datetime
from dateutil import tz
import time


def get_current_formatted_date() -> str:
    """
    Returns the current date formatted in words

    Returns:
        str: The current date formatted in words
    """
    today = date.today()
    formatted = today.strftime("%A %d, %B %Y")
    return formatted


def convert_date_to_eat_timezone(date_obj: datetime) -> datetime:
    """
    Converts a date object to the Africa/Nairobi timezone

    Args:
        date_obj (date): The date object to convert

        Returns:
            date: The date object in the Africa/Nairobi timezone
    """
    date_obj = date_obj.astimezone(tz.gettz('Africa/Nairobi'))
    return date_obj


def get_last_months(start_date: datetime, months: int):
    """
    Returns the last months from the start date

    Args:
        start_date (datetime): The start date
        months (int): The number of months to return

    Returns:
        list: A list of dates
    """
    now = start_date
    last_months = [time.localtime(time.mktime((now.year, now.month - n, 1, 0, 0, 0, 0, 0, 0)))[:2]
                   for n in range(months)]
    return last_months
