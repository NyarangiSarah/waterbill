"""
Module contains constants used in the project
"""


class MeetingConstants:
    """
    Class contains meeting constants used in the project
    """
    __MEETING_NOT_STARTED = 0
    __MEETING_PENDING_START = 1
    __MEETING_STARTED = 2
    __MEETING_ENDED = 3
    __MEETING_MAX_TIME_IN_HOURS = 2

    @property
    def MEETING_NOT_STARTED(self):
        """
        Returns the value of the meeting not started
        """
        return self.__MEETING_NOT_STARTED

    @property
    def MEETING_PENDING_START(self):
        """
        Returns the value of the meeting pending start
        """
        return self.__MEETING_PENDING_START

    @property
    def MEETING_STARTED(self):
        """
        Returns the value of the meeting started
        """
        return self.__MEETING_STARTED

    @property
    def MEETING_ENDED(self):
        """
        Returns the value of the meeting ended
        """
        return self.__MEETING_ENDED

    @property
    def MEETING_MAX_TIME_IN_HOURS(self):
        """
        Returns the value of the meeting max time in hours
        """
        return self.__MEETING_MAX_TIME_IN_HOURS


class GroupConstants:
    """
    Class contains all the constants that will be used in group
    """
    __MAX_MEMBERS = 15
    __MIN_MEMBERS = 5
    __DESIGNATIONS = {
        'chairperson': 0,
        'secretary': 1,
        'treasurer': 2,
        'member': 3
    }

    @property
    def MAX_MEMBERS(self):
        """
        Returns the value of the group members limit
        """
        return self.__MAX_MEMBERS

    @property
    def DESIGNATIONS(self):
        """
        Returns the value of the group member designations
        """
        return self.__DESIGNATIONS

    @property
    def MIN_MEMBERS(self):
        """
        Returns the value of the group members minimum
        """
        return self.__MIN_MEMBERS


class GroupMemberConstants:
    """
    Class contains all the constants that will be used in group member
    """
    __UNVERIFIED = 0
    __VERIFIED = 1
    __LEAVING = {
        'default': 0,
        'requested': 1,
        'approved': 2,
        'rejected': 3
    }

    @property
    def UNVERIFIED(self):
        """
        Returns the value of the unverified group member
        """
        return self.__UNVERIFIED

    @property
    def VERIFIED(self):
        """
        Returns the value of the verified group member
        """
        return self.__VERIFIED

    @property
    def LEAVING(self):
        """
        Returns the value of the leaving group member
        """
        return self.__LEAVING




C_Meeting = MeetingConstants()
C_Group = GroupConstants()
C_GroupMember = GroupMemberConstants()
