"""Data model. Mirrors the ERD in the Chapter 4 design document
(System Analysis and Design): USER, STORY, AUDIO_RECORDING, PROGRESS,
QUIZ_RESULT, ARTWORK, with the same relationships: a contributor uploads stories,
a story contains audio recordings, PROGRESS resolves the many-to-many
between learner and story, and QUIZ_RESULT stores every marked quiz.
ARTWORK is the designed store for Colouring Studio saves (process 6.0,
FR-46/47/48, store D6): one row per learner and artwork, holding the
finished painting so the +15 XP award can never be given twice.

Documented implementation choices (kept honest, on purpose):
- story_id is TEXT (the story slug, e.g. "wanjiru"), not INTEGER,
  because it must match the story's JSON script file name exactly.
- QUIZ_RESULT carries one extra column, scene_id: quizzes live inside
  scenes (FR-22), so a result must name its scene.
- PROGRESS carries one extra bookkeeping column, scenes_seen (a JSON
  list), so scenes_completed counts distinct scenes exactly.
- USER logs in with an email address (or, for older accounts, the
  username). The username is the nickname the user chose at sign-up,
  the name they want to be called by in the system, shown on the
  dashboard and the leaderboard. It is unique, so no two learners
  share a name on the board. full_name is the real first and second
  name, used in the admin portal, and email is required at
  registration and unique when given.
- USER carries one extra column, email_verified: kept in the table
  but not used. No welcome or confirmation email is sent; the email
  check is the format check at sign-up.
- USER carries one extra column, contributor_code: a unique code
  given to a contributor at sign-up (for example MT-C-A1B2C3), so a
  contributor has their own identity apart from a learner.
- USER carries one extra column, avatar: the display picture the user
  picked, either a built-in cartoon (img/avatars/lion.webp) or their
  own uploaded image. Null means the default (initials) picture.
- USER carries one extra column, is_active: FR-16 (administrator
  deactivates an account) needs a stored account status, and a
  deactivated account must fail login even with the right password.
- USER carries one extra column, totp_secret: an admin can turn on
  two-factor login (TOTP, e.g. Google Authenticator). Null means
  two-factor is off and login works with the password alone, so
  existing accounts keep working until the admin enables it.
- USER carries one extra column, admission_number: the admin's secret
  code for the admin login page (their Strathmore admission number,
  e.g. 227177). Only admins have one, and it is checked together with
  the name and password, so knowing the password alone is not enough
  to reach the admin portal. Unique when given, null for everyone else.
- ACTIVITY_LOG records what happened and who did it (logins, story
  approvals, account changes), so the admin portal can show a recent
  activity list and the two admins can see each other's actions.
- SITE_SETTING is a tiny key/value store for the two settings an admin
  may change from the portal (first languages shown to learners, daily
  XP goal). Everything else stays in config.py, where it belongs.
- STORY carries one extra column, description: the story selection
  screen shows a one-line summary per story (catalogue data), which
  the ERD does not list as an attribute.
"""
from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app import db


class User(UserMixin, db.Model):
    """ERD: USER. Learner, contributor (native speaker) or admin.
    Passwords are only ever stored hashed (FR-11)."""
    __tablename__ = "user"

    id = db.Column(db.Integer, primary_key=True)               # user_id
    # The nickname the user chose at sign-up, the name they want to
    # be called by. Unique, so the leaderboard never shows two
    # learners with the same name. This is also the name the admin
    # login page asks for.
    username = db.Column(db.String(64), unique=True, nullable=False)
    full_name = db.Column(db.String(128), default="")
    email = db.Column(db.String(128), unique=True, nullable=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(16), default="learner")  # learner | contributor | admin
    is_active = db.Column(db.Boolean, default=True, nullable=False)  # FR-16
    totp_secret = db.Column(db.Text, nullable=True)  # TOTP secret, admin 2FA only; null = off
    # Admin secret code, checked at the admin login page together
    # with name and password. It is a secret: it is never shown on
    # any page. Null for non-admins.
    admission_number = db.Column(db.String(32), unique=True, nullable=True)
    # False until the user clicks the confirmation link in the welcome
    # email. A made-up address stays unverified.
    email_verified = db.Column(db.Boolean, default=False, nullable=False)
    # Password-reset code: the hash of the 6-digit code emailed to the
    # address the account was registered with, and when it stops
    # working. The code itself is never stored, only its hash, and
    # both fields are cleared as soon as the code is used. Null when
    # no reset is waiting.
    reset_otp_hash = db.Column(db.String(256), nullable=True)
    reset_otp_expires = db.Column(db.DateTime, nullable=True)
    # Unique code given to a contributor at sign-up (MT-C-XXXXXX).
    # Null for learners and admins.
    contributor_code = db.Column(db.String(32), unique=True, nullable=True)
    # Display picture: a built-in cartoon (img/avatars/lion.webp) or
    # the user's own uploaded image. Null = default initials picture.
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
    """ERD: STORY. Catalogue entry for one story JSON script file.
    Only 'approved' stories are shown to learners (FR-14)."""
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
    """ERD: AUDIO_RECORDING. One native-speaker MP3 for one story scene (D3)."""
    __tablename__ = "audio_recording"

    id = db.Column(db.Integer, primary_key=True)               # audio_id
    story_id = db.Column(db.String(64), db.ForeignKey("story.id"), nullable=False)
    contributor_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    scene_reference = db.Column(db.String(64), default="")
    file_name = db.Column(db.String(128), nullable=False)
    file_size_kb = db.Column(db.Integer, default=0)


class Progress(db.Model):
    """ERD: PROGRESS. One row per learner and story: how far they got.
    Updated every time the learner makes a story choice (FR-31)."""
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
    """ERD: QUIZ_RESULT. One marked quiz: score out of total_questions (FR-32)."""
    __tablename__ = "quiz_result"

    id = db.Column(db.Integer, primary_key=True)               # result_id
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)   # learner_id
    story_id = db.Column(db.String(64), nullable=False)
    scene_id = db.Column(db.String(64), default="")  # extra column, see module docstring
    score = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)              # total_questions
    created = db.Column(db.DateTime, default=datetime.utcnow)  # date_taken


class Artwork(db.Model):
    """ERD: ARTWORK (store D6, process 6.0 Manage Colouring Artwork).
    One row per learner and colouring artwork: the finished painting is
    stored as a PNG data URL so it can be shown back in the gallery.
    The unique constraint is what makes the +15 XP award once-only:
    a learner can finish an artwork many times, but only the first
    finish creates a row and earns XP (FR-46/47/48)."""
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
    """One row per thing that happened: who did it, what it was, and
    when. Shown in the admin portal (Dashboard recent activity and the
    Activity page) so both admins can see what the other did."""
    __tablename__ = "activity_log"

    id = db.Column(db.Integer, primary_key=True)
    actor = db.Column(db.String(64), nullable=False)  # username, or "system" for CLI jobs
    action = db.Column(db.String(64), nullable=False)  # short label, e.g. "login"
    detail = db.Column(db.String(256), default="")     # plain words, e.g. "Admin logged in"
    created = db.Column(db.DateTime, default=datetime.utcnow)


class SiteSetting(db.Model):
    """One row per setting an admin may change from the portal:
    first_languages (comma-separated language names) and daily_goal
    (the daily XP goal, 10/20/30). Anything not stored here falls back
    to the built-in default, so a fresh database behaves exactly like
    the old code."""
    __tablename__ = "site_setting"

    key = db.Column(db.String(64), primary_key=True)
    value = db.Column(db.Text, default="")


# --- Site settings: small helpers, used by the story list, the daily
# goal and the admin settings page. They read the database, so they
# only work inside a request (or another app context). ---

DEFAULT_DAILY_GOAL = 30


def get_site_setting(key, default=None):
    """Stored value for a setting, or default when nothing is stored."""
    row = SiteSetting.query.get(key)
    return row.value if row is not None else default


def set_site_setting(key, value):
    """Store a setting (create the row the first time, update after)."""
    row = SiteSetting.query.get(key)
    if row is None:
        row = SiteSetting(key=key, value=value)
        db.session.add(row)
    else:
        row.value = value
    db.session.commit()


def get_first_languages():
    """Languages shown to learners, or None for "all of them" (the old
    behaviour). Stored as a comma-separated list of language names."""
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
