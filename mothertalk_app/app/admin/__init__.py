"""Admin portal: dashboard, stories, users, admin accounts, a read-only
database view, the activity log and settings. Every route here is
admin-only (roles_required("admin"))."""
import os
from urllib.parse import urlparse

from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import current_user
from sqlalchemy import func

from app import db, log_activity
from app.models import (User, Story, QuizResult, Progress, AudioRecording,
                        Artwork, ActivityLog, get_site_setting,
                        set_site_setting, get_first_languages,
                        get_daily_goal)
from app.auth import roles_required, password_is_strong

bp = Blueprint("admin", __name__)


def _back_to(default):
    """Send the admin back to the admin page they came from (the
    stories page, the users page...), or to the given page. Only paths
    inside /admin are accepted, so a forged Referer cannot bounce
    anyone elsewhere."""
    path = urlparse(request.referrer or "").path
    if path.startswith("/admin"):
        return redirect(path)
    return redirect(default)


def _remove_story(story):
    """Delete a story and its JSON file. Used by reject (pending) and
    delete (approved) alike."""
    path = os.path.join(current_app.config["STORIES_DIR"], story.id + ".json")
    if os.path.isfile(path):
        os.remove(path)
    db.session.delete(story)
    db.session.commit()


def _mask_code(code):
    """Secret code, never shown: "Set" when one exists, "Not set"
    when it does not. No digit of the code is ever displayed."""
    return "Set" if code else "Not set"


@bp.route("/")
@roles_required("admin")
def panel():
    """Dashboard: live counts, stories waiting for review, learners,
    reports, and the latest activity."""
    from app import gamification

    pending = Story.query.filter_by(status="pending").order_by(Story.created.desc()).all()
    approved_stories = Story.query.filter_by(status="approved").order_by(Story.title).all()
    approved_count = len(approved_stories)
    pending_count = len(pending)
    learner_count = User.query.filter_by(role="learner").count()
    user_count = User.query.count()

    # Learners ranked, same order as the public leaderboard.
    learner_rows = gamification.leaderboard_rows()

    # Report 1: most played stories. PROGRESS holds one row per learner
    # and story (the design model), so popularity is counted in learners
    # plus the total scenes they completed.
    most_played = (db.session.query(Progress.story_id, func.count(Progress.id),
                                    func.coalesce(func.sum(Progress.scenes_completed), 0))
                   .group_by(Progress.story_id)
                   .order_by(func.count(Progress.id).desc()).all())

    # Report 2: weakest scores (lowest average quiz percentage per story).
    weak = (db.session.query(QuizResult.story_id,
                             func.sum(QuizResult.score).label("got"),
                             func.sum(QuizResult.total).label("total"))
            .group_by(QuizResult.story_id).all())
    weak_rows = []
    for sid, got, total in weak:
        rec = Story.query.get(sid)
        weak_rows.append({"title": rec.title if rec else sid,
                          "pct": round(100 * got / total) if total else 0,
                          "got": got, "total": total})
    weak_rows.sort(key=lambda r: r["pct"])

    recent = (ActivityLog.query
              .order_by(ActivityLog.created.desc(), ActivityLog.id.desc())
              .limit(15).all())

    return render_template("admin/panel.html", pending=pending,
                           learner_rows=learner_rows,
                           approved_stories=approved_stories,
                           approved_count=approved_count,
                           pending_count=pending_count,
                           learner_count=learner_count,
                           user_count=user_count,
                           most_played=most_played, weak_rows=weak_rows,
                           recent=recent)


@bp.route("/stories")
@roles_required("admin")
def stories():
    """Every story, whatever its status, with approve / reject / delete."""
    all_stories = Story.query.order_by(Story.title).all()
    rows = []
    for s in all_stories:
        contributor = User.query.get(s.contributor_id) if s.contributor_id else None
        rows.append({"story": s,
                     "contributor": contributor.username if contributor else "catalogue"})
    return render_template("admin/stories.html", rows=rows)


@bp.route("/approve/<story_id>", methods=["POST"])
@roles_required("admin")
def approve(story_id):
    story = Story.query.get_or_404(story_id)
    story.status = "approved"
    db.session.commit()
    log_activity(current_user.username, "story approved",
                 f"'{story.title}' ({story.language}) is now live for learners.")
    flash(f"'{story.title}' is now live for learners.")
    return _back_to(url_for("admin.panel"))


@bp.route("/reject/<story_id>", methods=["POST"])
@roles_required("admin")
def reject(story_id):
    story = Story.query.get_or_404(story_id)
    _remove_story(story)
    log_activity(current_user.username, "story rejected",
                 f"'{story.title}' was rejected and removed.")
    flash("Story rejected and removed.")
    return _back_to(url_for("admin.panel"))


@bp.route("/delete/<story_id>", methods=["POST"])
@roles_required("admin")
def delete_story(story_id):
    """Remove an approved story too: the row and its JSON file go."""
    story = Story.query.get_or_404(story_id)
    _remove_story(story)
    log_activity(current_user.username, "story deleted",
                 f"'{story.title}' was deleted.")
    flash("Story deleted.")
    return _back_to(url_for("admin.stories"))


@bp.route("/users")
@roles_required("admin")
def users():
    """Every account, with a username search. Role, activate and
    deactivate actions live here (the dashboard only summarises)."""
    from app import gamification
    query = request.args.get("q", "").strip()
    accounts = User.query
    if query:
        accounts = accounts.filter(User.username.ilike(f"%{query}%"))
    accounts = accounts.order_by(User.username).all()
    rows = []
    for u in accounts:
        xp = gamification.total_xp(u.id)
        rows.append({
            "user": u,
            "level": gamification.level_for(xp)[0],
            "xp": xp,
            "streak": gamification.streak_days(u.id),
            "stories_completed": gamification.stories_completed(u.id),
        })
    return render_template("admin/users.html", rows=rows, query=query)


@bp.route("/deactivate/<int:user_id>", methods=["POST"])
@roles_required("admin")
def deactivate(user_id):
    """FR-16: a deactivated account keeps its data but cannot log in."""
    user = User.query.get_or_404(user_id)
    if user.id == current_user.id:
        flash("You cannot deactivate your own account.")
    else:
        user.is_active = False
        db.session.commit()
        log_activity(current_user.username, "account deactivated",
                     f"{user.username} can no longer log in.")
        flash(f"{user.username} has been deactivated.")
    return _back_to(url_for("admin.panel"))


@bp.route("/activate/<int:user_id>", methods=["POST"])
@roles_required("admin")
def activate(user_id):
    user = User.query.get_or_404(user_id)
    user.is_active = True
    db.session.commit()
    log_activity(current_user.username, "account reactivated",
                 f"{user.username} can log in again.")
    flash(f"{user.username} has been reactivated.")
    return _back_to(url_for("admin.panel"))


@bp.route("/role/<int:user_id>", methods=["POST"])
@roles_required("admin")
def set_role(user_id):
    user = User.query.get_or_404(user_id)
    role = request.form.get("role", "")
    if role not in ("learner", "contributor", "admin"):
        flash("Unknown role.")
    else:
        user.role = role
        db.session.commit()
        log_activity(current_user.username, "role changed",
                     f"{user.username} is now a {role}.")
        flash(f"{user.username} is now a {role}.")
        if role == "admin" and not user.admission_number:
            # An admin with no secret code cannot pass the admin login
            # page. Say so now, while the admin who promoted them is
            # here to fix it (Accounts page, or the set-admission
            # command).
            flash(f"{user.username} has no secret code yet. Set one on "
                  "the Accounts page or they cannot log in as admin.")
    return _back_to(url_for("admin.panel"))


@bp.route("/accounts")
@roles_required("admin")
def accounts():
    """Admin accounts only: who they are, whether two-factor is on,
    and their (masked) secret code."""
    admins = User.query.filter_by(role="admin").order_by(User.username).all()
    rows = [{"user": u, "masked_code": _mask_code(u.admission_number),
             "two_factor": bool(u.totp_secret)} for u in admins]
    return render_template("admin/accounts.html", rows=rows)


@bp.route("/accounts/create", methods=["POST"])
@roles_required("admin")
def create_admin_account():
    """Create a new admin from the portal. Admin accounts can only be
    created here or with the create-admin command, never from the
    public register page."""
    username = request.form.get("username", "").strip()
    full_name = request.form.get("full_name", "").strip()
    admission = request.form.get("admission_number", "").strip()
    password = request.form.get("password", "")
    if not username or not admission or not password:
        flash("Username, secret code and password are all required.")
        return redirect(url_for("admin.accounts"))
    weak = password_is_strong(password)
    if weak:
        flash(weak)
        return redirect(url_for("admin.accounts"))
    if User.query.filter_by(username=username).first():
        flash("That username is taken.")
        return redirect(url_for("admin.accounts"))
    if User.query.filter_by(admission_number=admission).first():
        flash("That secret code is already used by another admin.")
        return redirect(url_for("admin.accounts"))
    user = User(username=username, full_name=full_name or username,
                role="admin", admission_number=admission)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    log_activity(current_user.username, "admin account created",
                 f"Admin '{username}' created from the portal.")
    flash(f"Admin '{username}' created. They must set up two-factor "
          "login the first time they sign in.")
    return redirect(url_for("admin.accounts"))


@bp.route("/accounts/password", methods=["POST"])
@roles_required("admin")
def change_own_password():
    """An admin changes their own password only. Nobody can change
    another admin's password from here."""
    current = request.form.get("current_password", "")
    new = request.form.get("new_password", "")
    confirm = request.form.get("confirm_password", "")
    if not current_user.check_password(current):
        flash("Your current password is wrong.")
        return redirect(url_for("admin.accounts"))
    weak = password_is_strong(new)
    if weak:
        flash(weak)
        return redirect(url_for("admin.accounts"))
    if new != confirm:
        flash("The new passwords do not match.")
        return redirect(url_for("admin.accounts"))
    current_user.set_password(new)
    db.session.commit()
    log_activity(current_user.username, "password changed",
                 "Admin changed their own password.")
    flash("Your password has been changed.")
    return redirect(url_for("admin.accounts"))


@bp.route("/accounts/secret-code/<int:user_id>", methods=["POST"])
@roles_required("admin")
def set_secret_code(user_id):
    """Set or change an admin's secret code. The code is what the
    admin login page checks, so it lives here with the other admin
    account settings, not on the public site."""
    user = User.query.get_or_404(user_id)
    if user.role != "admin":
        flash("Only admin accounts have a secret code.")
        return redirect(url_for("admin.accounts"))
    code = request.form.get("admission_number", "").strip()
    if not code:
        flash("The secret code cannot be empty.")
        return redirect(url_for("admin.accounts"))
    clash = User.query.filter_by(admission_number=code).first()
    if clash and clash.id != user.id:
        flash("That secret code is already used by another admin.")
        return redirect(url_for("admin.accounts"))
    user.admission_number = code
    db.session.commit()
    log_activity(current_user.username, "secret code changed",
                 f"Secret code set for admin '{user.username}'.")
    flash(f"Secret code set for {user.username}.")
    return redirect(url_for("admin.accounts"))


# --- Read-only database view. One entry per table: the model, and the
# column used to order the newest rows first. ---
DATABASE_TABLES = [
    ("user", User, "created"),
    ("story", Story, "created"),
    ("audio_recording", AudioRecording, "id"),
    ("progress", Progress, "last_accessed"),
    ("quiz_result", QuizResult, "created"),
    ("artwork", Artwork, "created"),
]


def _display_value(column_name, value):
    """Plain text for one cell. Passwords and authenticator secrets are
    never shown: the portal only says whether they are set."""
    if column_name == "password_hash":
        return "hashed, hidden"
    if column_name == "totp_secret":
        return "on" if value else "off"
    if value is None:
        return "—"
    text = str(value)
    return text if len(text) <= 80 else text[:77] + "..."


@bp.route("/database")
@roles_required("admin")
def database():
    """Read-only look at the six tables: row count and the 20 newest
    rows of each. Nothing here can be edited, and no raw SQL runs."""
    tables = []
    for name, model, order_column in DATABASE_TABLES:
        order = getattr(model, order_column)
        rows = (model.query.order_by(order.desc(), model.id.desc())
                .limit(20).all())
        columns = [c.name for c in model.__table__.columns]
        display_rows = [
            [_display_value(col, getattr(row, col)) for col in columns]
            for row in rows
        ]
        tables.append({"name": name, "columns": columns,
                       "count": model.query.count(), "rows": display_rows})
    return render_template("admin/database.html", tables=tables)


@bp.route("/activity")
@roles_required("admin")
def activity():
    """The activity log, newest first, 25 rows per page."""
    page = request.args.get("page", 1, type=int)
    pagination = (ActivityLog.query
                  .order_by(ActivityLog.created.desc(), ActivityLog.id.desc())
                  .paginate(page=page, per_page=25, error_out=False))
    return render_template("admin/activity.html", pagination=pagination)


@bp.route("/settings", methods=["GET", "POST"])
@roles_required("admin")
def settings():
    """Live settings. Only two can be changed here: the first languages
    shown to learners, and the daily XP goal. Everything else on the
    page is display-only."""
    import json
    languages_path = os.path.join(current_app.config["DATA_DIR"], "languages.json")
    with open(languages_path, encoding="utf-8") as f:
        known_languages = [entry["name"] for entry in json.load(f)["languages"]]

    if request.method == "POST":
        chosen = request.form.getlist("languages")
        bad = [name for name in chosen if name not in known_languages]
        goal_raw = request.form.get("daily_goal", "")
        try:
            goal = int(goal_raw)
        except ValueError:
            goal = None
        if bad:
            flash("Unknown language in the list. Nothing was changed.")
        elif not chosen:
            flash("Pick at least one language, or learners see no stories.")
        elif goal not in (10, 20, 30):
            flash("Daily goal must be 10, 20 or 30 XP.")
        else:
            # Choosing every language is the same as no filter at all,
            # so the setting is cleared and the old behaviour returns.
            if sorted(chosen) == sorted(known_languages):
                set_site_setting("first_languages", "")
            else:
                set_site_setting("first_languages", ", ".join(chosen))
            set_site_setting("daily_goal", str(goal))
            log_activity(current_user.username, "settings changed",
                         f"First languages: {', '.join(chosen)}; "
                         f"daily goal: {goal} XP.")
            flash("Settings saved.")
        return redirect(url_for("admin.settings"))

    db_uri = current_app.config["SQLALCHEMY_DATABASE_URI"]
    if db_uri.startswith("postgresql"):
        db_text = "PostgreSQL (host: " + urlparse(db_uri).hostname + ")"
    else:
        # File name only, never the full path on this machine.
        db_text = ("SQLite (local file: "
                   + os.path.basename(db_uri.replace("sqlite:///", "")) + ")")
    hours = current_app.config["PERMANENT_SESSION_LIFETIME"].total_seconds() / 3600
    return render_template(
        "admin/settings.html",
        known_languages=known_languages,
        current_languages=get_first_languages(),
        current_goal=get_daily_goal(),
        db_text=db_text,
        # Folder names only, never the full path on this machine.
        stories_dir=os.path.basename(current_app.config["STORIES_DIR"]),
        audio_dir=os.path.basename(current_app.config["AUDIO_DIR"]),
        data_dir=os.path.basename(current_app.config["DATA_DIR"]),
        session_hours=int(hours),
        story_count=Story.query.count(),
        user_count=User.query.count(),
        first_languages_setting=get_site_setting("first_languages"),
        daily_goal_setting=get_site_setting("daily_goal"),
    )
