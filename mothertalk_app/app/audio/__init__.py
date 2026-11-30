import os
from flask import Blueprint, send_from_directory, current_app, abort
from flask_login import login_required

bp = Blueprint("audio", __name__)


@bp.route("/<filename>")
@login_required
def clip(filename):
    folder = current_app.config["AUDIO_DIR"]
    path = os.path.join(folder, filename)
    if not os.path.isfile(path) or not filename.lower().endswith(".mp3"):
        abort(404)
    return send_from_directory(folder, filename)
