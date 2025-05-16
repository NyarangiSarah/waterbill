"""
This package contains the classes and functions to handle company.
"""
from pyparsing import Union
from modules.base_utils import BaseUtils
from db.models.admin.company import Companys, CompanySchema
import asyncio
from werkzeug.datastructures import FileStorage
from flask import request
from modules.utils.files import upload_file
import os
from PIL import Image
from io import BytesIO


class Company(BaseUtils):
    """
    This class contains the functions to handle company.
    """
    def __init__(self):
        """
        Initializes the class.
        """
        super().__init__(model=Companys, schema=CompanySchema)

    def get(self, **kwargs):
        """
        Gets a company from the database. Creates one if none exists.

        Returns:
            Companys: The company object
        """
        # Try to get the first company record since we only need one
        company = self.Model.query.first()
        
        if not company:
            # Create default company if none exists
            company = Companys(
                name="",
                initials="",
                motto="",
                description="",
                email="",
                phone="",
                address="",
                company_manager_name="",
                company_manager_phone="",
                company_manager_email="",
                attachments={}
            )
            company.save()
        
        return company

    @staticmethod
    def to_dict(company) -> dict:
        """
        Returns a deserialized dictionary of the company.
        Args:
            company: The company to get the information from.
        Returns:
            dict: The deserialized dictionary of the company.

        """
        company_dict = company.serialize()
        return company_dict
    

    @staticmethod
    def get_all_and_serialize():
        """
        Gets all companies from the database and serializes them.

        Returns:
            list: A list of serialized companies
        """
        companies_schema = CompanySchema(many=True)
        companies = Companys.query.all()
        data = companies_schema.dump(companies)
        return data

    def company_exists(self, **kwargs: Union [str, int]):
        """
        Checks if a company exists.

        Args:
            **kwargs: The arguments to check the company with.

        Returns:
            bool: True if the company exists, False otherwise.
        """
        company = self.get(**kwargs)
        if company:
            return True
        return False

    def validate_logo(self, file):
        """
        Validates the company logo dimensions and format
        """
        # Constants
        MAX_FILE_SIZE = 2 * 1024 * 1024  # 2MB
        ALLOWED_EXTENSIONS = {'.png','.jpg', '.jpeg'}  # Only PNG and JPG allowed
        MIN_DIMENSIONS = (130, 45)     # Slightly smaller than 138x52 for flexibility
        MAX_DIMENSIONS = (420, 130)    # Slightly larger than 410x123 for flexibility
        
        if not file:
            raise ValueError("No file provided")
            
        # Check file size
        file.seek(0, os.SEEK_END)
        size = file.tell()
        file.seek(0)
        
        if size > MAX_FILE_SIZE:
            raise ValueError("File size exceeds 2MB limit")
            
        # Check file type
        try:
            img = Image.open(file)
            # Save the file position after PIL reads it
            file.seek(0)
        except Exception:
            raise ValueError("Invalid image file")
            
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ValueError("File type not allowed. Only PNG and JPG format is accepted")
            
        # Check dimensions
        width, height = img.size
        if width < MIN_DIMENSIONS[0] or height < MIN_DIMENSIONS[1]:
            raise ValueError(f"Logo dimensions must be at least {MIN_DIMENSIONS[0]}x{MIN_DIMENSIONS[1]} pixels")
        if width > MAX_DIMENSIONS[0] or height > MAX_DIMENSIONS[1]:
            raise ValueError(f"Logo dimensions must not exceed {MAX_DIMENSIONS[0]}x{MAX_DIMENSIONS[1]} pixels")
            
        return True

    async def upload_company_files(self, company):
        """Saves company files/attachments"""
        try:
            company_logo = request.files.get('company_logo')
            favicon = request.files.get('favicon')
            
            if company_logo:
                self.validate_logo(company_logo)
            
            company_data = {
                'attachments': {},
            }
            
            # Preserve existing attachments
            existing_attachments = company.attachments
            company_data['attachments'] = existing_attachments.copy() if existing_attachments else {}

            # Create tasks for file uploads
            tasks = []
            
            if company_logo:
                tasks.append(
                    asyncio.create_task(
                        self.upload_file_async(
                            company, 
                            company_data, 
                            'company_logo', 
                            company_logo
                        )
                    )
                )
            
            if favicon:
                tasks.append(
                    asyncio.create_task(
                        self.upload_file_async(
                            company, 
                            company_data, 
                            'favicon', 
                            favicon
                        )
                    )
                )

            # Wait for all upload tasks to complete
            if tasks:
                results = [await task for task in asyncio.as_completed(tasks)]
                return {
                    'success': True,
                    'message': 'Files updated successfully',
                    'data': company.serialize()
                }
            
            return {
                'success': False,
                'error': 'No files to upload'
            }
        
        except ValueError as e:
            return {'success': False, 'error': str(e)}
        except Exception as e:
            return {'success': False, 'error': f"Upload failed: {str(e)}"}

    @staticmethod
    async def upload_file_async(company, company_data: dict, name: str, file: FileStorage):
        """
        Uploads a file to the server

        Args:
            company: Company instance
            company_data (dict): company data dictionary
            name (str): name of the file
            file (FileStorage): file to be uploaded

        Returns:
            str: path to the file
        """
        if file:
            path = upload_file(file)
            company_data['attachments'][name] = path
            company.update_mult_cols(**company_data)
            return path
        return None

    def update_company_logo(self):
        """
        Updates the company logo

        Returns:
            dict: Response with success status and message
        """
        try:
            company = self.get()
            if not company:
                return {'success': False, 'error': 'Company not found'}

            # Handle file upload
            asyncio.run(self.upload_company_files(company))

            return {
                'success': True,
                'message': 'Company logo updated successfully'
            }
        except Exception as e:
            return {
                'success': False,
                'error': str(e)
            }

