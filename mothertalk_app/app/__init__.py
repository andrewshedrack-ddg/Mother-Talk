import click
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from werkzeug.middleware.proxy_fix import ProxyFix

from app.extensions import csrf, limiter

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "auth.login"


def create_app():
    app = Flask(__name__)
    app.config.from_object("config.Config")

    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1,
                            x_port=1)

    import os
    if not app.config["SECRET_KEY"]:
        if os.environ.get("MOTHERTALK_ALLOW_DEV_SECRET") == "1":
            app.logger.warning(
                "SECRET_KEY is not set, using the dev-only default. "
                "Never run in production like this.")
            app.config["SECRET_KEY"] = "dev-only-change-me"
        else:
            raise RuntimeError(
                "SECRET_KEY is not set. Set the SECRET_KEY environment "
                "variable (or MOTHERTALK_ALLOW_DEV_SECRET=1 for local "
                "development only).")

    db.init_app(app)
    login_manager.init_app(app)
    limiter.init_app(app)
    csrf.init_app(app)

    from app.models import User  # noqa: F401  (registers models)

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    from app.auth import bp as auth_bp
    from app.story import bp as story_bp
    from app.audio import bp as audio_bp
    from app.assessment import bp as assessment_bp
    from app.contribute import bp as contribute_bp
    from app.admin import bp as admin_bp
    from app.api import bp as api_bp
    from app.colouring import bp as colouring_bp

    app.register_blueprint(api_bp, url_prefix="/api")
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(story_bp)
    app.register_blueprint(audio_bp, url_prefix="/audio")
    app.register_blueprint(assessment_bp, url_prefix="/api/assessment")
    app.register_blueprint(contribute_bp, url_prefix="/contribute")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(colouring_bp)

    csrf.exempt(app.view_functions["story.record_choice"])
    csrf.exempt(app.view_functions["assessment.submit"])

    @app.cli.command("create-admin")
    @click.option("--username", prompt=True, help="Admin username.")
    @click.option("--password", prompt=True, hide_input=True,
                  confirmation_prompt=True, help="Admin password.")
    @click.option("--admission-number", default=None,
                  help="Admin secret code.")
    def create_admin(username, password, admission_number):
        """Create the first admin account. Run once after first deploy."""
        if User.query.filter_by(username=username).first():
            click.echo(f"User '{username}' already exists.")
            return
        from app.auth import password_is_strong
        weak = password_is_strong(password)
        if weak:
            click.echo(weak)
            return
        if admission_number and User.query.filter_by(
                admission_number=admission_number.strip()).first():
            click.echo(f"Admission number '{admission_number}' is already used.")
            return
        user = User(username=username, role="admin",
                    admission_number=(admission_number.strip()
                                      if admission_number else None))
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        log_activity("system", "admin account created",
                     f"Admin '{username}' created from the command line.")
        click.echo(f"Admin '{username}' created. Keep the password safe.")

    @app.cli.command("set-admission")
    @click.option("--username", prompt=True, help="Admin username.")
    @click.option("--admission-number", prompt=True,
                  help="Secret code.")
    def set_admission(username, admission_number):
        user = User.query.filter_by(username=username).first()
        if not user:
            click.echo(f"No account named '{username}'.")
            return
        if user.role != "admin":
            click.echo(f"'{username}' is not an admin.")
            return
        admission_number = admission_number.strip()
        clash = User.query.filter_by(admission_number=admission_number).first()
        if clash and clash.id != user.id:
            click.echo(f"Admission number '{admission_number}' is already used.")
            return
        user.admission_number = admission_number
        db.session.commit()
        log_activity("system", "secret code changed",
                     f"Secret code set for admin '{username}' from the command line.")
        click.echo(f"Secret code set for '{username}'.")

    @app.cli.command("disable-2fa")
    @click.option("--username", prompt=True, help="Admin username.")
    def disable_2fa(username):
        user = User.query.filter_by(username=username).first()
        if not user:
            click.echo(f"No account named '{username}'.")
            return
        user.totp_secret = None
        db.session.commit()
        log_activity("system", "two-factor disabled",
                     f"Two-factor login cleared for '{username}' from the command line.")
        click.echo(f"Two-factor login disabled for '{username}'.")

    with app.app_context():
        os.makedirs(app.instance_path, exist_ok=True)
        db.create_all()
        ensure_user_active_column()
        ensure_user_totp_secret_column()
        ensure_user_admission_number_column()
        ensure_user_email_verified_column()
        ensure_user_contributor_code_column()
        ensure_user_avatar_column()
        seed_catalogue_data()

    return app


def log_activity(actor, action, detail=""):
    from app.models import ActivityLog
    db.session.add(ActivityLog(actor=actor, action=action, detail=detail))
    db.session.commit()


def ensure_user_admission_number_column():
    from sqlalchemy import inspect, text
    columns = [c["name"] for c in inspect(db.engine).get_columns("user")]
    if "admission_number" not in columns:
        db.session.execute(text(
            "ALTER TABLE user ADD COLUMN admission_number VARCHAR(32)"))
        db.session.commit()


def ensure_user_email_verified_column():
    from sqlalchemy import inspect, text
    columns = [c["name"] for c in inspect(db.engine).get_columns("user")]
    if "email_verified" not in columns:
        db.session.execute(text(
            "ALTER TABLE user ADD COLUMN email_verified BOOLEAN NOT NULL DEFAULT FALSE"))
        db.session.commit()


def ensure_user_contributor_code_column():
    from sqlalchemy import inspect, text
    columns = [c["name"] for c in inspect(db.engine).get_columns("user")]
    if "contributor_code" not in columns:
        db.session.execute(text(
            "ALTER TABLE user ADD COLUMN contributor_code VARCHAR(32)"))
        db.session.commit()


def ensure_user_avatar_column():
    from sqlalchemy import inspect, text
    columns = [c["name"] for c in inspect(db.engine).get_columns("user")]
    if "avatar" not in columns:
        db.session.execute(text(
            "ALTER TABLE user ADD COLUMN avatar VARCHAR(128)"))
        db.session.commit()


def ensure_user_totp_secret_column():
    from sqlalchemy import inspect, text
    columns = [c["name"] for c in inspect(db.engine).get_columns("user")]
    if "totp_secret" not in columns:
        db.session.execute(text(
            "ALTER TABLE user ADD COLUMN totp_secret TEXT"))
        db.session.commit()


def ensure_user_active_column():
    from sqlalchemy import inspect, text
    columns = [c["name"] for c in inspect(db.engine).get_columns("user")]
    if "is_active" not in columns:
        db.session.execute(text(
            "ALTER TABLE user ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT TRUE"))
        db.session.commit()


def seed_catalogue_data():
    from app.models import Story
    if Story.query.first():
        return  # already seeded, never run twice
    import json
    import os
    from flask import current_app
    catalogue_path = os.path.join(current_app.config["DATA_DIR"], "catalogue.json")
    with open(catalogue_path, encoding="utf-8") as f:
        catalogue = json.load(f)
    for entry in catalogue:
        db.session.add(Story(
            id=entry["id"],
            title=entry["title"],
            language=entry["language"],
            description=entry["description"],
            status="approved",
            level="Beginner",
            script_file=entry["id"] + ".json",
            contributor_id=None,
        ))
    db.session.flush()
    from app.models import AudioRecording
    audio_dir = current_app.config["AUDIO_DIR"]
    if os.path.isdir(audio_dir):
        for file_name in sorted(os.listdir(audio_dir)):
            if not file_name.endswith(".mp3"):
                continue
            stem = file_name[:-4]
            story_id, _, scene_ref = stem.partition("_")
            if Story.query.get(story_id):
                db.session.add(AudioRecording(
                    story_id=story_id,
                    contributor_id=None,
                    scene_reference=scene_ref,
                    file_name=file_name,
                    file_size_kb=round(os.path.getsize(
                        os.path.join(audio_dir, file_name)) / 1024),
                ))
    db.session.commit()
