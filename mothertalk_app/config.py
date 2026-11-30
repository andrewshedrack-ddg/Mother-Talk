import os
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    _database_url = os.environ.get("DATABASE_URL", "")
    if _database_url.startswith("postgres://"):
        _database_url = _database_url.replace("postgres://", "postgresql://", 1)
    SQLALCHEMY_DATABASE_URI = (
        _database_url
        or "sqlite:///" + os.path.join(BASE_DIR, "instance", "mothertalk.db")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    STORIES_DIR = os.path.join(BASE_DIR, "stories")
    AUDIO_DIR = os.path.join(BASE_DIR, "audio")
    DATA_DIR = os.path.join(BASE_DIR, "data")

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("MOTHERTALK_ENV") == "production"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=12)
