import os
import secrets
import string
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def read_secret():
    p = os.path.join(HERE, "SECRET_KEY.local.txt")
    with open(p, "rb") as f:
        raw = f.read()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16").strip()
    return raw.decode("utf-8").strip()


def strong_password():
    alphabet = string.ascii_letters + string.digits
    while True:
        pw = "".join(secrets.choice(alphabet) for _ in range(14))
        if (any(c.isalpha() for c in pw) and any(c.isdigit() for c in pw)
                and any(c.islower() for c in pw) and any(c.isupper() for c in pw)):
            return pw


os.environ["SECRET_KEY"] = read_secret()
from app import create_app, db
from app.models import User

app = create_app()
new_passwords = {}
with app.app_context():
    for username in ("admin", "learner", "contributor"):
        u = User.query.filter_by(username=username).first()
        if not u:
            print("missing", username)
            continue
        pw = strong_password()
        u.set_password(pw)
        new_passwords[username] = pw
    db.session.commit()
print("New demo passwords (give these to Andrew):")
for username, pw in new_passwords.items():
    print(username, "->", pw)
print("done")
