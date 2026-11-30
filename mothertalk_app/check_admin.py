import os
from pathlib import Path
secret_file = Path(__file__).resolve().parent / "SECRET_KEY.local.txt"
if not os.environ.get("SECRET_KEY") and secret_file.exists():
    raw = secret_file.read_bytes()
    secret = (raw.decode("utf-16").strip() if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff")
              else raw.decode("utf-8", errors="ignore").strip())
    os.environ["SECRET_KEY"] = secret
from app import create_app
from app.models import User, db
app = create_app()
with app.app_context():
    for u in User.query.filter(User.role == "admin").all():
        print(f"username={u.username!r} role={u.role} active={u.is_active} "
              f"secret_set={'yes' if getattr(u, 'admission_number', None) else 'no'} "
              f"email={u.email!r} email_verified={u.email_verified}")
    print("--- all users ---")
    for u in User.query.all():
        print(f"{u.username!r} role={u.role} active={u.is_active}")
