import os

os.environ.setdefault("MOTHERTALK_ENV", "production")

from app import create_app

application = create_app()
