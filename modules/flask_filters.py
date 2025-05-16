"""
Module contains custom jinja2 flask template
filters that will be used in the application.

NOTE: All the filters created here are registered in the application factory
"""
import calendar
import json
from datetime import datetime, timedelta
from modules.admin.users import Users
from modules.utils.constants import C_Group


def format_date(value, fmt=None):
    """
    Custom filter to format datetime objects.

    Args:
        value: datetime object
        fmt: format string

    Returns:
        Formatted datetime string
    """
    if not value:
        return ""
    if not fmt:
        fmt = "%d/%m/%Y %H:%M"
    from dateutil import tz, parser
    date = parser.parse(value)
    date = date.replace(tzinfo=tz.gettz('Africa/Nairobi'))
    return date.strftime(fmt)

def fromjson(value):
    return json.loads(value)


def format_number(value):
    """
    Custom filter to format numbers.

    Args:
        value: number

    Returns:
        Formatted number string
    """
    return "{:,}".format(value)


def designation_name_from_id(designation_id: int) -> str:
    """
    Get the designation of a member from their id

    Args:
        designation_id (int): id of the member

    Returns:
        str: designation name
    """
    if not isinstance(designation_id, int):
        designation_id = int(designation_id)
    key = next((key for key, value in C_Group.DESIGNATIONS.items()
                if value == designation_id), None)
    return key



def due_date(date, after_days=0):
    """
    Custom filter to format datetime objects.

    Args:
        date: datetime object
        after_days: number of days to add to the date

    Returns:
        Formatted datetime string
    """
    from dateutil import tz, parser
    if isinstance(date, str):
        date = parser.parse(date)
        date = date.replace(tzinfo=tz.gettz('Africa/Nairobi'))
    date = date + timedelta(days=after_days)
    return date.strftime("%d/%m/%Y")


def meeting_status_to_string(status: int) -> str:
    """
    Convert meeting status to string

    Args:
        status (int): status id

    Returns:
        str: status name
    """
    status_dict_ref = {
        0: 'not started',
        1: 'pending',
        2: 'live',
        3: 'ended'
    }
    return status_dict_ref[status]


def to_css_class(string: str) -> str:
    """
    Construct css class from string

    Args:
        string (str): string separated by spaces

    Returns:
        str: css class
    """
    return string.replace(' ', '-').lower()


def json_loads(value):
    """
    Custom filter to load json from a string.

    Args:
        value: json string

    Returns:
        json object
    """
    return json.loads(value)


def allocation_amount_from_list(allocation_list: list) -> int:
    """
    Get the amount from a list of allocations

    Args:
        allocation_list (list): list of allocations

    Returns:
        int: amount
    """
    amount = sum([x.amount for x in allocation_list])
    return amount


def get_group_chairman(group):
    """
    Get the group chairman

    Args:
        group (Group): group object

    Returns:
        str: group chairman
    """
    members = group.members
    chairperson = next((member for member in members
                        if int(member.group_designation) == C_Group.DESIGNATIONS['chairperson']), None)
    return chairperson


def get_last_meeting(group):
    """
    Get the last meeting of a group

    Args:
        group (Group): group object

    Returns:
        Meeting: last meeting
    """
    meetings = group.meetings
    return meetings[-1] if meetings else None


def get_user_from_id(user_id: str):
    """
    Get the user from its id

    Args:
        user_id (int): id of the user

    Returns:
        User: user
    """
    users_table = Users()
    return users_table.get(id=user_id)


def get_key(dictionary, value):
    """
    Get the key from a value in a dictionary

    Args:
        dictionary (dict): dictionary
        value (int): value

    Returns:
        key (str): key from dictionary value
    """
    return next((key for key, value_ in dictionary.items() if value_ == value), None)

def name_of_week_day(day: int) -> str:
    """
    Gets the name of weekday depending on its integer day

    Args:
        day (int): integer representation of weekday

    Returns:
        day of week as string
    """
    day_names = calendar.day_name
    return day_names[day]


def get_first_two_names(name):
    """
    Get the first two names of a name

    Args:
        name (str): name

    Returns:
        str: first two names
    """
    split_name = name.split(' ')
    if len(split_name) > 2:
        return ' '.join(split_name[:2]) + ' ...'
    return ' '.join(split_name)


def load_flask_filters(app_instance):
    """
    This function is used to load the flask filters into the flask application.

    Args:
        app_instance: The flask application object.

    Returns:
        None
    """
    app_instance.add_template_filter(format_number, 'format_number')
    app_instance.add_template_filter(format_date, 'format_date')
    app_instance.add_template_filter(fromjson, 'fromjson')
    app_instance.add_template_filter(designation_name_from_id, 'designation_name_from_id')
    app_instance.add_template_filter(json_loads, 'json_loads')
    app_instance.add_template_filter(due_date, 'due_date')
    app_instance.add_template_filter(to_css_class, 'to_css_class')
    app_instance.add_template_filter(meeting_status_to_string, 'meeting_status_to_string')
    app_instance.add_template_filter(allocation_amount_from_list, 'allocation_amount_from_list')
    app_instance.add_template_filter(get_group_chairman, 'get_group_chairman')
    app_instance.add_template_filter(get_last_meeting, 'get_last_meeting')
    app_instance.add_template_filter(get_user_from_id, 'get_user_from_id')
    app_instance.add_template_filter(get_key, 'get_key')
    app_instance.add_template_filter(name_of_week_day, 'name_of_week_day')
    app_instance.add_template_filter(get_first_two_names, 'get_first_two_names')
