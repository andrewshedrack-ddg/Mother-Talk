import os
from pathlib import Path

secret_file = Path(__file__).resolve().parent / "SECRET_KEY.local.txt"
if not os.environ.get("SECRET_KEY") and secret_file.exists():
    raw = secret_file.read_bytes()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        secret = raw.decode("utf-16").strip()
    else:
        secret = raw.decode("utf-8", errors="ignore").strip()
    os.environ["SECRET_KEY"] = secret

mail_file = Path(__file__).resolve().parent / "MAIL.local.txt"
if mail_file.exists():
    for line in mail_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key and value and not os.environ.get(key):
            os.environ[key] = value

from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)
