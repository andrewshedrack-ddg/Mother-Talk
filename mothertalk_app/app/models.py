from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app import db


class User(UserMixin, db.Model):
    __tablename__ = "user"

    id = db.Column(db.Integer, primary_key=True)               # user_id
    username = db.Column(db.String(64), unique=True, nullable=False)
    full_name = db.Column(db.String(128), default="")
    email = db.Column(db.String(128), unique=True, nullable=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(16), default="learner")  # learner | contributor | admin
    is_active = db.Column(db.Boolean, default=True, nullable=False)  # FR-16
    totp_secret = db.Column(db.Text, nullable=True)  # TOTP secret, admin 2FA only; null = off
    admission_number = db.Column(db.String(32), unique=True, nullable=True)
    email_verified = db.Column(db.Boolean, default=False, nullable=False)
    reset_otp_hash = db.Column(db.String(256), nullable=True)
    reset_otp_expires = db.Column(db.DateTime, nullable=True)
    contributor_code = db.Column(db.String(32), unique=True, nullable=True)
    avatar = db.Column(db.String(128), nullable=True)
    created = db.Column(db.DateTime, default=datetime.utcnow)  # created_at

    @property
    def display_name(self):
        """The name the user is called by: their nickname."""
        return self.username

    @property
    def avatar_url(self):
        """Path of the display picture, or None for the default."""
        return self.avatar

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Story(db.Model):
    __tablename__ = "story"

    id = db.Column(db.String(64), primary_key=True)            # story_id (slug)
    contributor_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    title = db.Column(db.String(128), nullable=False)
    language = db.Column(db.String(64), nullable=False)
    level = db.Column(db.String(32), default="Beginner")
    status = db.Column(db.String(16), default="pending")  # pending | approved
    script_file = db.Column(db.String(128), default="")   # e.g. "wanjiru.json"
    description = db.Column(db.String(256), default="")
    created = db.Column(db.DateTime, default=datetime.utcnow)


class AudioRecording(db.Model):
    __tablename__ = "audio_recording"

    id = db.Column(db.Integer, primary_key=True)               # audio_id
    story_id = db.Column(db.String(64), db.ForeignKey("story.id"), nullable=False)
    contributor_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    scene_reference = db.Column(db.String(64), default="")
    file_name = db.Column(db.String(128), nullable=False)
    file_size_kb = db.Column(db.Integer, default=0)


class Progress(db.Model):
    __tablename__ = "progress"
    __table_args__ = (db.UniqueConstraint("user_id", "story_id"),)

    id = db.Column(db.Integer, primary_key=True)               # progress_id
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)   # learner_id
    story_id = db.Column(db.String(64), db.ForeignKey("story.id"), nullable=False)
    scenes_completed = db.Column(db.Integer, default=0)
    completion_status = db.Column(db.String(16), default="in_progress")  # in_progress | completed
    current_streak = db.Column(db.Integer, default=0)
    last_accessed = db.Column(db.DateTime, default=datetime.utcnow)
    scenes_seen = db.Column(db.Text, default="[]")  # bookkeeping for scenes_completed


class QuizResult(db.Model):
    __tablename__ = "quiz_result"

    id = db.Column(db.Integer, primary_key=True)               # result_id
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)   # learner_id
    story_id = db.Column(db.String(64), nullable=False)
    scene_id = db.Column(db.String(64), default="")  # extra column, see module docstring
    score = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)              # total_questions
    created = db.Column(db.DateTime, default=datetime.utcnow)  # date_taken


class Artwork(db.Model):
    __tablename__ = "artwork"
    __table_args__ = (db.UniqueConstraint("user_id", "artwork_id"),)

    id = db.Column(db.Integer, primary_key=True)               # artwork_id (row id)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    artwork_id = db.Column(db.String(64), nullable=False)     # e.g. "baobab"
    title = db.Column(db.String(128), default="")
    image_data = db.Column(db.Text, default="")  # finished painting, PNG data URL
    xp_awarded = db.Column(db.Integer, default=15)
    created = db.Column(db.DateTime, default=datetime.utcnow)


class ActivityLog(db.Model):
    __tablename__ = "activity_log"

    id = db.Column(db.Integer, primary_key=True)
    actor = db.Column(db.String(64), nullable=False)  # username, or "system" for CLI jobs
    action = db.Column(db.String(64), nullable=False)  # short label, e.g. "login"
    detail = db.Column(db.String(256), default="")     # plain words, e.g. "Admin logged in"
    created = db.Column(db.DateTime, default=datetime.utcnow)


class SiteSetting(db.Model):
    __tablename__ = "site_setting"

    key = db.Column(db.String(64), primary_key=True)
    value = db.Column(db.Text, default="")



DEFAULT_DAILY_GOAL = 30


def get_site_setting(key, default=None):
    row = SiteSetting.query.get(key)
    return row.value if row is not None else default


def set_site_setting(key, value):
    row = SiteSetting.query.get(key)
    if row is None:
        row = SiteSetting(key=key, value=value)
        db.session.add(row)
    else:
        row.value = value
    db.session.commit()


def get_first_languages():
    raw = get_site_setting("first_languages")
    if not raw:
        return None
    names = [name.strip() for name in raw.split(",") if name.strip()]
    return names or None


def get_daily_goal():
    """Daily XP goal (10, 20 or 30), or 30 when nothing is stored."""
    try:
        goal = int(get_site_setting("daily_goal", DEFAULT_DAILY_GOAL))
    except (TypeError, ValueError):
        return DEFAULT_DAILY_GOAL
    return goal if goal in (10, 20, 30) else DEFAULT_DAILY_GOAL
