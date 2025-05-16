"""
Module contains the base initialization of the
flask wsgi web application
"""
from app import create_app

app = create_app()

#  to enable multiple threads to access the app
if __name__ == "__main__":
    app.run(host="0.0.0.0")
