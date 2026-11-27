"""Entry point for Gunicorn: `gunicorn wsgi:application`.

Elastic Beanstalk runs the Procfile through /bin/sh, which chokes on the
parentheses in `app:create_app()`, so the app is created here instead.
"""
from app import create_app

application = create_app()
