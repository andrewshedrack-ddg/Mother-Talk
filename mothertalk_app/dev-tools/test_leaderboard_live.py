#!/usr/bin/env python3
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta

TMPDIR = tempfile.mkdtemp(prefix="mothertalk-leaderboard-test-")
os.environ["SECRET_KEY"] = "test-only-secret-for-leaderboard-test"
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(TMPDIR, "test.db")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # project root (this script lives in dev-tools/)

from app import create_app, db  # noqa: E402
from app.models import Artwork, Progress, QuizResult, Story, User  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + (f" -- {detail}" if detail else ""))


def csrf(client, path):
    resp = client.get(path)
    m = re.search(r'name="csrf_token" value="([^"]+)"', resp.get_data(as_text=True))
    return m.group(1) if m else None


def login(client, username, password):
    token = csrf(client, "/auth/login")
    return client.post("/auth/login", data={"username": username,
                                            "password": password,
                                            "csrf_token": token},
                       follow_redirects=False)


def add_quiz(user_id, points, days_ago=0):
    row = QuizResult(user_id=user_id, story_id="wanjiru", scene_id="scene1",
                     score=points, total=points)
    if days_ago:
        row.created = datetime.utcnow() - timedelta(days=days_ago)
    db.session.add(row)


def main():
    app = create_app()
    today = datetime.utcnow().date()
    _ = today
    with app.app_context():
        check("seed approved 6 catalogue stories",
              Story.query.filter_by(status="approved").count() == 6,
              f"approved={Story.query.filter_by(status='approved').count()}")
        # One story waiting for approval.
        db.session.add(Story(id="teststory", title="Test Story",
                             language="Swahili", level="Beginner",
                             status="pending", script_file="teststory.json",
                             description="A story waiting for approval."))
        db.session.commit()

        learners = {
            "lulu":   ("Lulu",   [(15, 0)], 0, []),
            "zawadi": ("Zawadi", [(8, 0), (1, 1)], 0, []),
            "kito":   ("Kito",   [(9, 0)], 0, ["wanjiru", "mombasa"]),
            "esi":    ("Esi",    [(4, 0), (1, 1)], 0, []),
            "amina":  ("Amina",  [(5, 0)], 0, ["wanjiru"]),
            "doto":   ("Doto",   [(5, 0)], 0, []),
            "baraka": ("Baraka", [(3, 0)], 1, []),
            "gitu":   ("Gitu",   [(1, 0)], 0, []),
            "halima": ("Halima", [(1, 0)], 0, []),
            "imani":  ("Imani",  [(1, 0)], 0, []),
            "juma":   ("Juma",   [(1, 0)], 0, []),
            "kamau":  ("Kamau",  [(1, 0)], 0, []),
            "femi":   ("Femi",   [], 0, []),
        }
        ids = {}
        for username, (full_name, quizzes, artworks, completed) in learners.items():
            u = User(username=username, full_name=full_name, role="learner")
            u.set_password("password1")
            db.session.add(u)
            db.session.flush()
            ids[username] = u.id
            for points, days_ago in quizzes:
                add_quiz(u.id, points, days_ago)
            for i in range(artworks):
                db.session.add(Artwork(user_id=u.id, artwork_id=f"art{i}",
                                       title="Art", xp_awarded=15))
            for sid in completed:
                db.session.add(Progress(user_id=u.id, story_id=sid,
                                        completion_status="completed",
                                        scenes_completed=3))
        admin = User(username="boss", full_name="Boss Admin", role="admin")
        admin.set_password("adminpass1")
        db.session.add(admin)
        db.session.commit()

    expected = ["lulu", "zawadi", "kito", "esi", "amina", "doto", "baraka",
                "gitu", "halima", "imani", "juma", "kamau", "femi"]
    expected_xp = {"lulu": 150, "zawadi": 90, "kito": 90, "esi": 50,
                   "amina": 50, "doto": 50, "baraka": 45, "gitu": 10,
                   "halima": 10, "imani": 10, "juma": 10, "kamau": 10,
                   "femi": 0}
    expected_level = {"lulu": "Msomi", "zawadi": "Mwanafunzi",
                      "kito": "Mwanafunzi", "esi": "Mwanafunzi",
                      "amina": "Mwanafunzi", "doto": "Mwanafunzi",
                      "baraka": "Mgeni", "femi": "Mgeni"}
    expected_streak = {"zawadi": 2, "esi": 2, "lulu": 1, "kito": 1,
                       "amina": 1, "baraka": 1, "femi": 0}
    expected_done = {"amina": 1, "kito": 2}

    anon = app.test_client()

    # --- 1. live story count, before approval ---
    r = anon.get("/")
    check("landing shows live approved count 6",
          r.status_code == 200 and b"<strong>6</strong><span>stories</span>" in r.data)
    check("landing does not show the old seed-catalogue count of 7",
          b"<strong>7</strong><span>stories</span>" not in r.data)

    r = anon.get("/api/leaderboard")
    data = r.get_json()
    board = data["leaderboard"]
    check("api returns all 13 learners (not just top 10)",
          len(board) == 13, f"got {len(board)}")
    check("api total_learners is 13", data.get("total_learners") == 13)
    check("api ranking order is XP, streak, name",
          [row["username"] for row in board] == expected,
          str([row["username"] for row in board]))
    check("api ranks are 1..13",
          [row["rank"] for row in board] == list(range(1, 14)))
    check("api rank labels (1st, 2nd, 3rd, 11th, 12th, 13th)",
          board[0]["rank_label"] == "1st" and board[1]["rank_label"] == "2nd"
          and board[2]["rank_label"] == "3rd" and board[10]["rank_label"] == "11th"
          and board[11]["rank_label"] == "12th" and board[12]["rank_label"] == "13th")
    check("api xp values correct",
          all(row["xp"] == expected_xp[row["username"]] for row in board))
    check("api level titles correct (Msomi at 150, Mwanafunzi at 50-90, Mgeni below 50)",
          all(row["level"] == expected_level[row["username"]]
              for row in board if row["username"] in expected_level))
    check("api streaks correct (2-day streak beats 1-day on a tie)",
          all(row["streak"] == expected_streak[row["username"]]
              for row in board if row["username"] in expected_streak))
    check("api stories_completed correct",
          all(row["stories_completed"] == expected_done.get(row["username"], 0)
              for row in board))
    check("api rows carry every required field",
          all(set(("rank", "name", "level", "xp", "streak",
                   "stories_completed")) <= set(row) for row in board))

    amina_client = app.test_client()
    login(amina_client, "amina", "password1")
    r = amina_client.get("/leaderboard")
    html = r.get_data(as_text=True)
    check("leaderboard page loads for a learner", r.status_code == 200)
    check("standing shown: 'You are 5th of 13 learners'",
          "You are <strong>5th</strong> of 13 learners" in html)
    check("signed-in learner row highlighted in the top 10",
          'board-card is-you' in html and "Amina" in html)
    check("level + streak + stories completed shown on the page",
          "Mwanafunzi" in html and "1 day streak" in html
          and "1 story completed" in html)
    check("zero-XP learner still ranked (Femi, 13th) on the API, not hidden",
          board[-1]["username"] == "femi" and board[-1]["xp"] == 0)

    femi_client = app.test_client()
    login(femi_client, "femi", "password1")
    r = femi_client.get("/leaderboard")
    html = r.get_data(as_text=True)
    check("standing shown for last place: 'You are 13th of 13 learners'",
          "You are <strong>13th</strong> of 13 learners" in html)
    check("outside-top-10 learner gets a separate 'Your place' row",
          "Your place on the board" in html)
    check("outside-top-10 learner is not in the main top-10 list",
          html.split("Your place on the board")[0].count("Femi") == 0)

    r = amina_client.get("/stories")
    check("/stories shows '6 stories available now'",
          r.status_code == 200 and b"6 stories available now" in r.data)
    r = amina_client.get("/dashboard")
    check("/dashboard shows 6 stories available",
          r.status_code == 200 and b"stories available" in r.data
          and b">6<" in r.data)

    admin_client = app.test_client()
    login(admin_client, "boss", "adminpass1")
    r = admin_client.get("/admin/")
    html = r.get_data(as_text=True)
    check("rebuilt admin panel loads for admin", r.status_code == 200)
    check("admin panel shows live approved count 6",
          "6</div><div class=\"lbl\">stories live for learners" in html)
    check("admin panel shows 1 story awaiting approval",
          "1</div><div class=\"lbl\">stories awaiting approval" in html)
    check("admin panel lists the pending story", "Test Story" in html)
    check("admin panel shows the ranked learners table with levels",
          "Learners (13)" in html and "Msomi" in html and "Mwanafunzi" in html)
    check("admin panel shows all accounts with role and level",
          "All accounts (14)" in html and "Boss Admin" in html)
    token = csrf(admin_client, "/admin/")
    r = admin_client.post("/admin/approve/teststory",
                          data={"csrf_token": token}, follow_redirects=False)
    check("admin approve redirects back to the panel",
          r.status_code == 302 and r.headers["Location"].endswith("/admin/"))
    with app.app_context():
        check("story row is approved in the database",
              Story.query.get("teststory").status == "approved")
        check("approved count is now 7 in the database",
              Story.query.filter_by(status="approved").count() == 7)
    r = anon.get("/")
    check("landing count changes to 7 after approval, no code change",
          b"<strong>7</strong><span>stories</span>" in r.data)
    r = admin_client.get("/admin/")
    html = r.get_data(as_text=True)
    check("admin panel approved count is 7 after approval",
          "7</div><div class=\"lbl\">stories live for learners" in html)
    check("admin panel pending count is 0 after approval",
          "0</div><div class=\"lbl\">stories awaiting approval" in html)
    check("approved story appears in the approved-stories list",
          "Test Story" in html)
    r = amina_client.get("/stories")
    check("/stories count is 7 after approval",
          b"7 stories available now" in r.data)

    r = anon.get("/leaderboard")
    html = r.get_data(as_text=True)
    check("anonymous visitor sees the board but no 'You are' line",
          r.status_code == 200 and "You are" not in html
          and "13 learners on the board" in html)

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    if failed:
        print("FAILED:", ", ".join(failed))
        sys.exit(1)
    print("Leaderboard, live story count and admin panel verified.")


if __name__ == "__main__":
    main()
