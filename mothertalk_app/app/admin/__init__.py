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
    path = urlparse(request.referrer or "").path
    if path.startswith("/admin"):
        return redirect(path)
    return redirect(default)


def _remove_story(story):
    path = os.path.join(current_app.config["STORIES_DIR"], story.id + ".json")
    if os.path.isfile(path):
        os.remove(path)
    db.session.delete(story)
    db.session.commit()


def _mask_code(code):
    return "Set" if code else "Not set"


@bp.route("/")
@roles_required("admin")
def panel():
    from app import gamification

    pending = Story.query.filter_by(status="pending").order_by(Story.created.desc()).all()
    approved_stories = Story.query.filter_by(status="approved").order_by(Story.title).all()
    approved_count = len(approved_stories)
    pending_count = len(pending)
    learner_count = User.query.filter_by(role="learner").count()
    user_count = User.query.count()

    learner_rows = gamification.leaderboard_rows()

    most_played = (db.session.query(Progress.story_id, func.count(Progress.id),
                                    func.coalesce(func.sum(Progress.scenes_completed), 0))
                   .group_by(Progress.story_id)
                   .order_by(func.count(Progress.id).desc()).all())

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


@bp.route("/reports")
@roles_required("admin")
def reports():
    # Reports: story popularity and score analysis, by period
    # (daily, weekly, monthly, yearly). Data comes from the live
    # progress and quiz_result tables.
    from datetime import datetime, timedelta

    now = datetime.utcnow()
    # Rolling periods: last 24 hours, 7 days, 30 days, 365 days.
    period_defs = [
        ("Daily", "Last 24 hours", now - timedelta(hours=24)),
        ("Weekly", "Last 7 days", now - timedelta(days=7)),
        ("Monthly", "Last 30 days", now - timedelta(days=30)),
        ("Yearly", "Last 365 days", now - timedelta(days=365)),
    ]

    def _story_title(sid):
        rec = Story.query.get(sid)
        return (rec.title if rec else sid, rec.language if rec else "")

    def _popularity_for(start):
        # Stories played in the period, most played first.
        rows = (db.session.query(Progress.story_id, func.count(Progress.id),
                                 func.coalesce(func.sum(Progress.scenes_completed), 0))
                .filter(Progress.last_accessed >= start)
                .group_by(Progress.story_id)
                .order_by(func.count(Progress.id).desc()).all())
        finished_q = (db.session.query(Progress.story_id, func.count(Progress.id))
                      .filter(Progress.completion_status == "completed",
                              Progress.last_accessed >= start)
                      .group_by(Progress.story_id).all())
        finished_map = dict(finished_q)
        out = []
        for sid, learners, scenes in rows:
            title, language = _story_title(sid)
            out.append({"title": title, "language": language,
                        "learners": learners, "scenes": int(scenes),
                        "finished": finished_map.get(sid, 0)})
        top = max((r["learners"] for r in out), default=0)
        for r in out:
            r["pct"] = round(100 * r["learners"] / top) if top else 0
        return out

    def _quiz_count_for(start):
        # Quiz attempts in the period.
        return QuizResult.query.filter(QuizResult.created >= start).count()

    periods = []
    for name, label, start in period_defs:
        stories = _popularity_for(start)
        periods.append({"name": name, "label": label,
                        "stories": stories,
                        "quiz_attempts": _quiz_count_for(start),
                        "most_played": stories[0]["title"] if stories else None,
                        "learners_active": sum(r["learners"] for r in stories)})

    # All time: story popularity.
    pop_rows = _popularity_for(datetime(2000, 1, 1))
    # All time: score analysis, weakest first.
    weak = (db.session.query(QuizResult.story_id,
                             func.sum(QuizResult.score).label("got"),
                             func.sum(QuizResult.total).label("total"),
                             func.count(QuizResult.id).label("attempts"))
            .group_by(QuizResult.story_id).all())
    score_rows = []
    for sid, got, total, attempts in weak:
        title, language = _story_title(sid)
        score_rows.append({"title": title, "language": language,
                           "pct": round(100 * got / total) if total else 0,
                           "got": got, "total": total, "attempts": attempts})
    score_rows.sort(key=lambda r: r["pct"])

    return render_template("admin/reports.html", periods=periods,
                           pop_rows=pop_rows, score_rows=score_rows)


@bp.route("/stories")
@roles_required("admin")
def stories():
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
            flash(f"{user.username} has no secret code yet. Set one on "
                  "the Accounts page or they cannot log in as admin.")
    return _back_to(url_for("admin.panel"))


@bp.route("/accounts")
@roles_required("admin")
def accounts():
    admins = User.query.filter_by(role="admin").order_by(User.username).all()
    rows = [{"user": u, "masked_code": _mask_code(u.admission_number),
             "two_factor": bool(u.totp_secret)} for u in admins]
    return render_template("admin/accounts.html", rows=rows)


@bp.route("/accounts/create", methods=["POST"])
@roles_required("admin")
def create_admin_account():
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


DATABASE_TABLES = [
    ("user", User, "created"),
    ("story", Story, "created"),
    ("audio_recording", AudioRecording, "id"),
    ("progress", Progress, "last_accessed"),
    ("quiz_result", QuizResult, "created"),
    ("artwork", Artwork, "created"),
]


def _display_value(column_name, value):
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
        db_text = ("SQLite (local file: "
                   + os.path.basename(db_uri.replace("sqlite:///", "")) + ")")
    hours = current_app.config["PERMANENT_SESSION_LIFETIME"].total_seconds() / 3600
    return render_template(
        "admin/settings.html",
        known_languages=known_languages,
        current_languages=get_first_languages(),
        current_goal=get_daily_goal(),
        db_text=db_text,
        stories_dir=os.path.basename(current_app.config["STORIES_DIR"]),
        audio_dir=os.path.basename(current_app.config["AUDIO_DIR"]),
        data_dir=os.path.basename(current_app.config["DATA_DIR"]),
        session_hours=int(hours),
        story_count=Story.query.count(),
        user_count=User.query.count(),
        first_languages_setting=get_site_setting("first_languages"),
        daily_goal_setting=get_site_setting("daily_goal"),
    )
