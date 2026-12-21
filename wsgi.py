"""WSGI entry point for Render/Gunicorn and compatible hosts."""
from deploy_app import app

# Gunicorn command: gunicorn wsgi:app
application = app
