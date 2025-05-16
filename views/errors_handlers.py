"""
Module contains error pages for the application.
"""
from views import app_views
from flask import render_template


@app_views.errorhandler(400)
def bad_request(e):
    """
    Handle bad request error
    """
    error_msg = e.description
    return render_template('/error_pages/other_error_page.html', status=400, error=error_msg), 400


@app_views.errorhandler(403)
def forbidden(e):
    """
    Handle forbidden error
    """
    error_msg = e.description
    return render_template('/error_pages/403.html', status=403, error=error_msg), 403


@app_views.errorhandler(404)
def page_not_found(e):
    """
    Handle pages not found
    """
    error_msg = e.description
    return render_template('/error_pages/404.html', status=404, error=error_msg), 404


@app_views.errorhandler(410)
def gone(e):
    """
    Handle gone error
    """
    error_msg = e.description
    return render_template('/error_pages/other_error_page.html', status=410, error=error_msg), 410


@app_views.errorhandler(500)
def internal_server_error(e):
    """
    Handle internal server error
    """
    error_msg = e.description
    return render_template('/error_pages/500.html', status=500, error=error_msg), 500
