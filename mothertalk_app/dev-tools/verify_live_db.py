#!/usr/bin/env python3
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # project root (this script lives in dev-tools/)

from app import create_app, db  # noqa: E402
from app.models import User, Story, AudioRecording  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f" -- {detail}" if detail else ""))


def csrf(client, path):
    resp = client.get(path)
    m = re.search(r'name="csrf_token" value="([^"]+)"', resp.get_data(as_text=True))
    return m.group(1) if m else None


def main():
    app = create_app()
    with app.app_context():
        db.drop_all()
        db.create_all()
        from sqlalchemy import inspect
        tables = sorted(inspect(db.engine).get_table_names())
        check("eight tables created", tables == ["activity_log", "artwork",
                                                "audio_recording", "progress",
                                                "quiz_result", "site_setting",
                                                "story", "user"], str(tables))
        story = Story(id="wanjiru", title="Wanjiru's Market Day", language="Kikuyu",
                      level="Beginner", status="approved", script_file="wanjiru.json",
                      description="A market day story in Kikuyu.")
        db.session.add(story)
        db.session.commit()  # story first, so the audio row can point at it
        db.session.add(AudioRecording(story_id="wanjiru", contributor_id=None,
                                      scene_reference="scene1", file_name="wanjiru_s1.mp3",
                                      file_size_kb=120))
        db.session.commit()
        check("seed story + audio rows", Story.query.count() == 1
              and AudioRecording.query.count() == 1)

    client = app.test_client()

    token = csrf(client, "/auth/register")
    check("register page loads with CSRF token", token is not None)
    r = client.post("/auth/register", data={"first_name": "Test",
                                            "last_name": "Learner",
                                            "username": "testlearner",
                                            "email": "testlearner@example.com",
                                            "password": "testpass12",
                                            "role": "learner",
                                            "csrf_token": token},
                    follow_redirects=False)
    check("register redirects to login", r.status_code == 302
          and r.headers["Location"].endswith("/auth/login"))
    with app.app_context():
        u = User.query.filter_by(email="testlearner@example.com").first()
        check("learner row created, role learner, username is the nickname",
              u is not None and u.role == "learner"
              and u.username == "testlearner"
              and u.email == "testlearner@example.com")
        check("password stored as hash, not plain text",
              u is not None and u.password_hash != "testpass12"
              and u.password_hash.startswith("scrypt:"))
    token = csrf(client, "/auth/register")
    r = client.post("/auth/register", data={"first_name": "Test",
                                            "last_name": "Learner",
                                            "username": "othername",
                                            "email": "testlearner@example.com",
                                            "password": "testpass12",
                                            "role": "learner",
                                            "csrf_token": token})
    check("taken email rejected",
          b"already exists" in r.data)
    token = csrf(client, "/auth/register")
    r = client.post("/auth/register", data={"first_name": "Short",
                                            "last_name": "Pass",
                                            "username": "shorty",
                                            "email": "shorty@example.com",
                                            "password": "short",
                                            "role": "learner",
                                            "csrf_token": token})
    check("short password rejected",
          b"at least 10 characters" in r.data)

    # --- login: wrong then right (email login) ---
    token = csrf(client, "/auth/login")
    r = client.post("/auth/login", data={"email": "testlearner@example.com",
                                         "password": "wrongpass",
                                         "csrf_token": token})
    check("wrong password rejected",
          b"Wrong email or password" in r.data)
    token = csrf(client, "/auth/login")
    r = client.post("/auth/login", data={"email": "testlearner@example.com",
                                         "password": "testpass12",
                                         "csrf_token": token},
                    follow_redirects=False)
    check("learner login redirects to the dashboard",
          r.status_code == 302 and r.headers["Location"].endswith("/dashboard"))

    # --- learner pages ---
    r = client.get("/stories")
    check("learner story list loads and shows the approved story",
          r.status_code == 200 and b"Wanjiru" in r.data)
    r = client.get("/admin/", follow_redirects=False)
    check("learner cannot open admin panel (sent back to stories)",
          r.status_code == 302 and r.headers["Location"].endswith("/stories"))

    # --- contributor + admin role redirects ---
    import pyotp
    with app.app_context():
        c = User(username="testcontrib@example.com",
                 email="testcontrib@example.com",
                 full_name="Test Contributor", role="contributor")
        c.set_password("contrib123")
        a = User(username="testadmin", full_name="Test Admin", role="admin",
                 admission_number="227177",
                 totp_secret=pyotp.random_base32())
        a.set_password("admin12345")
        db.session.add_all([c, a])
        db.session.commit()
        admin_secret = a.totp_secret
    client2 = app.test_client()
    token = csrf(client2, "/auth/login")
    r = client2.post("/auth/login", data={"email": "testcontrib@example.com",
                                          "password": "contrib123",
                                          "csrf_token": token},
                     follow_redirects=False)
    check("contributor login redirects to the contribute dashboard",
          r.status_code == 302
          and r.headers["Location"].endswith("/contribute/dashboard"))
    # Admins are refused on the normal login page.
    client3 = app.test_client()
    token = csrf(client3, "/auth/login")
    r = client3.post("/auth/login", data={"email": "testadmin",
                                          "password": "admin12345",
                                          "csrf_token": token},
                     follow_redirects=False)
    check("normal login refuses an admin and points to admin login",
          r.status_code == 302
          and r.headers["Location"].endswith("/auth/admin-login"))
    token = csrf(client3, "/auth/admin-login")
    r = client3.post("/auth/admin-login", data={"username": "testadmin",
                                                "secret_code": "227177",
                                                "password": "admin12345",
                                                "csrf_token": token},
                     follow_redirects=False)
    check("admin login with name + secret code + password goes to the code page",
          r.status_code == 302
          and r.headers["Location"].endswith("/auth/verify-code"))
    token = csrf(client3, "/auth/verify-code")
    code = pyotp.TOTP(admin_secret).now()
    r = client3.post("/auth/verify-code", data={"code": code,
                                                "csrf_token": token},
                     follow_redirects=False)
    check("authenticator code opens the admin panel",
          r.status_code == 302 and r.headers["Location"].endswith("/admin/"))
    r = client3.get("/admin/")
    check("admin panel loads for admin", r.status_code == 200)
    client4 = app.test_client()
    token = csrf(client4, "/auth/admin-login")
    r = client4.post("/auth/admin-login", data={"username": "testadmin",
                                                "secret_code": "999999",
                                                "password": "admin12345",
                                                "csrf_token": token})
    check("wrong secret code rejected",
          b"Wrong name, secret code or password" in r.data)

    # --- logged out ---
    anon = app.test_client()
    r = anon.get("/stories", follow_redirects=False)
    check("logged-out visitor opening /stories is sent to login",
          r.status_code == 302 and "/auth/login" in r.headers["Location"])

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    if failed:
        print("FAILED:", ", ".join(failed))
        sys.exit(1)
    print("Database + auth verified.")


if __name__ == "__main__":
    main()
