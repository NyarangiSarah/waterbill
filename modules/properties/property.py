from modules.base_utils import BaseUtils
from db.models.properties.property import Property, PropertySchema  
from modules.utils.files import upload_file
from flask import request

class Property(BaseUtils):
    """
    Class to handle property related operations
    """
    def __init__(self):
        """
        Initialize the class
        """
        super().__init__(model=Property, schema=PropertySchema)

    @staticmethod
    def serialize_one(property_obj: Property) -> dict:
        """
        Serialize one property

        Args:
            property_obj: A Property object

        Returns:
            A serialized property dict
        """
        serialized_property = property_obj.serialize()
        return serialized_property

    def serialize_many(self, properties: list) -> list:
        """
        Serialize many properties

        Args:
            properties: A list of Property objects

        Returns:
            A list of serialized properties
        """
        return [self.serialize_one(prop) for prop in properties]

    def create_property(self, data: dict):
        """
        Creates a new property

        Args:
            data: Dictionary containing property details

        Returns:
            Created Property object
        """
        mutable_data = data.copy()

        # Handle file uploads for photos and videos if present
        photos_files = request.files.getlist('photos')
        videos_files = request.files.getlist('videos')

        photos_paths = []
        for file in photos_files:
            file_name = upload_file(file)
            photos_paths.append(file_name)

        videos_paths = []
        for file in videos_files:
            file_name = upload_file(file)
            videos_paths.append(file_name)

        if photos_paths:
            mutable_data['photos'] = ",".join(photos_paths)
        if videos_paths:
            mutable_data['videos'] = ",".join(videos_paths)

        property_obj = self.create(**mutable_data)
        return property_obj

    def get_all_and_serialize(self, **filters) -> list:
        """
        Gets all the properties with optional filters and serializes them

        Args:
            filters: Filters like name, county, town, etc.

        Returns:
            A list of serialized properties
        """
        properties = self.get_all_properties(**filters)
        return self.serialize_many(properties)

    def update_property(self, property_id: str, update_data: dict):
        """
        Updates a property with given data

        Args:
            property_id: ID of the property to update
            update_data: Dictionary of fields to update

        Returns:
            Updated Property object
        """
        property_obj = self.get(id=property_id)
        if not property_obj:
            raise ValueError("Property does not exist")

        # Handle file uploads for photos and videos if present
        photos_files = request.files.getlist('photos')
        videos_files = request.files.getlist('videos')

        photos_paths = update_data.get('photos', "").split(",") if update_data.get('photos') else []
        for file in photos_files:
            file_name = upload_file(file)
            photos_paths.append(file_name)

        videos_paths = update_data.get('videos', "").split(",") if update_data.get('videos') else []
        for file in videos_files:
            file_name = upload_file(file)
            videos_paths.append(file_name)

        if photos_paths:
            update_data['photos'] = ",".join(photos_paths)
        if videos_paths:
            update_data['videos'] = ",".join(videos_paths)

        property_obj.update_mult_cols(**update_data)
        return property_obj

    def delete_property(self, property_id: str) -> None:
        """
        Deletes a property

        Args:
            property_id: ID of the property to delete

        Returns:
            None
        """
        property_obj = self.get(id=property_id)
        if not property_obj:
            raise ValueError("Property does not exist")
        property_obj.delete()
