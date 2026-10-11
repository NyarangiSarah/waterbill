from modules.auth.admin_gate import require_admin
from views import app_views
from flask import request, jsonify, Response, current_app
from modules.admin.company import Company
from flask_login import login_required
from typing import Tuple
import asyncio


@app_views.route('/api/company/details', methods=['PUT'])
@login_required
@require_admin("manage_company")
def update_company_details() -> Response:
    """
    Update company details.

    Returns:
        Response: Success or failure.
    """
    try:
        company_table = Company()
        company = company_table.get()  # Will create company if none exists

        # Validate form data
        if not all(key in request.form for key in ['name', 'initials', 'motto', 'description', 'email', 'phone', 'address', 'manager_name', 'manager_email', 'manager_phone']):
            return jsonify({'success': False, 'error': 'Missing required fields'}), 400

        name = request.form['name']
        initials = request.form['initials']
        motto = request.form['motto']
        description = request.form['description']
        email = request.form['email']
        phone = request.form['phone']
        address = request.form['address']
        cm_name = request.form['manager_name']
        cm_phone = request.form['manager_phone']
        cm_email = request.form['manager_email']

        # Update company details
        company.update_mult_cols(
            name=name, 
            initials=initials,
            motto=motto,
            description=description,
            email=email,
            phone=phone,
            address=address,
            company_manager_name=cm_name,
            company_manager_phone=cm_phone,
            company_manager_email=cm_email,
        )

        return jsonify({
            'success': True, 
            'message': 'Company details updated successfully',
            'data': company.serialize()
        })

    except Exception as e:
        current_app.logger.error(f"Error updating company details: {str(e)}")
        return jsonify({'success': False, 'error': f"Failed to update company details: {str(e)}"}), 500

@app_views.route('/api/company/profile', methods=['PUT'])
@login_required
@require_admin("manage_company")
def update_company_profile():
    """
    Updates company profile including logo
    """
    company = Company()
    result = company.update_company_logo()
    return jsonify(result)

@app_views.route('/api/company/favicon', methods=['PUT'])
@login_required
@require_admin("manage_company")
def update_company_favicon():
    """Updates the company favicon"""
    try:
        # Get company instance
        company_table = Company()
        company = company_table.get()
        
        if not company:
            return jsonify({
                'success': False,
                'error': 'Company not found'
            }), 404

        # Validate file exists in request
        if 'favicon' not in request.files:
            return jsonify({
                'success': False,
                'error': 'No favicon file provided'
            }), 400

        favicon = request.files['favicon']
        
        # Validate file type
        if not favicon.filename.lower().endswith('.ico'):
            return jsonify({
                'success': False,
                'error': 'Invalid file type. Only .ico files are allowed'
            }), 400

        # Validate file size (max 100KB)
        if len(favicon.read()) > 100 * 1024:  # 100KB in bytes
            favicon.seek(0)  # Reset file pointer
            return jsonify({
                'success': False,
                'error': 'Favicon file size must be less than 100KB'
            }), 400
        
        favicon.seek(0)  # Reset file pointer after reading

        try:
            # Handle file upload
            result = asyncio.run(company_table.upload_company_files(company))

            if isinstance(result, dict) and not result.get('success', True):
                return jsonify(result), 400

            return jsonify({
                'success': True,
                'message': 'Favicon updated successfully',
                'data': company.serialize()
            })

        except Exception as e:
            current_app.logger.error(f"Error uploading favicon: {str(e)}")
            return jsonify({
                'success': False,
                'error': 'Failed to upload favicon'
            }), 500

    except Exception as e:
        current_app.logger.error(f"Error in update_company_favicon: {str(e)}")
        return jsonify({
            'success': False,
            'error': 'Internal server error'
        }), 500