import json
import os

from flask import Blueprint, abort, current_app, jsonify
from flask_login import current_user, login_required

from app import gamification
from app.models import Story
from app.story import load_story

bp = Blueprint("api", __name__)


def _load_data(name):
    path = os.path.join(current_app.config["DATA_DIR"], name)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@bp.route("/languages")
def languages():
    return jsonify(_load_data("languages.json"))


@bp.route("/languages/<code>")
def language(code):
    for lang in _load_data("languages.json")["languages"]:
        if lang["code"] == code.lower():
            return jsonify(lang)
    abort(404)


@bp.route("/stories")
def stories():
    out = []
    for entry in _load_data("catalogue.json"):
        out.append({
            "id": entry["id"], "title": entry["title"],
            "language": entry["language"], "country": entry["country"],
            "flag": entry["flag"], "description": entry["description"],
            "url": "/api/stories/" + entry["id"],
        })
    return jsonify({"stories": out})


@bp.route("/stories/<story_id>")
def story(story_id):
    record = Story.query.filter_by(id=story_id, status="approved").first()
    data = load_story(story_id)
    if not record or not data:
        abort(404)
    return jsonify(data)


@bp.route("/leaderboard")
def leaderboard():
    rows = gamification.leaderboard_rows()
    return jsonify({"leaderboard": rows, "total_learners": len(rows)})


@bp.route("/me")
@login_required
def me():
    """The signed-in learner's gamification summary."""
    data = gamification.summary(current_user.id)
    data["username"] = current_user.username
    return jsonify(data)
