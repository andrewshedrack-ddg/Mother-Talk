import os
import traceback
from pathlib import Path

secret_file = Path(__file__).resolve().parent / "SECRET_KEY.local.txt"
print("secret-file-exists:", secret_file.exists())
if not os.environ.get("SECRET_KEY") and secret_file.exists():
    os.environ["SECRET_KEY"] = secret_file.read_text().strip()
    print("secret-loaded-from-file")
try:
    from app import create_app
    app = create_app()
    print("app-created-ok")
except Exception:
    traceback.print_exc()
