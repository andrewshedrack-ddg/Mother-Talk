import http.cookiejar
import re
import urllib.request
import urllib.parse
import urllib.error

BASE = "http://127.0.0.1:5000"
PASS = []
FAIL = []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name)
    print(("PASS " if ok else "FAIL ") + name + ((" — " + detail) if detail else ""))


class Client:
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar))

    def get(self, path):
        req = urllib.request.Request(BASE + path, method="GET")
        return self.opener.open(req, timeout=15).read().decode("utf-8", "replace")

    def post(self, path, data):
        body = urllib.parse.urlencode(data).encode()
        req = urllib.request.Request(BASE + path, data=body, method="POST")
        try:
            return self.opener.open(req, timeout=15).read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.read().decode("utf-8", "replace")


def csrf(html):
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    return m.group(1) if m else ""


def main():
    c = Client()

    landing = c.get("/")
    check("landing 200 and single form", "auth-single" in landing)
    check("landing has username field", 'name="username"' in landing)
    check("landing has first/second name + email + password",
          all(x in landing for x in ['name="first_name"', 'name="last_name"',
                                      'name="email"', 'name="password"']))
    check("landing has 'Have an account? Log in'",
          "Have an account?" in landing and "Log in" in landing)
    check("landing has live password rules", 'id="pw-rules"' in landing)
    check("landing has no hero", "hero" not in landing.lower()
          or 'class="hero"' not in landing)

    # --- 2. Register page has the username field ---
    reg = c.get("/auth/register")
    check("register page has username field", 'name="username"' in reg)

    # --- 3. Bad email is rejected (not just "@") ---
    token = csrf(reg)
    bad = c.post("/auth/register", {
        "csrf_token": token, "first_name": "Test", "last_name": "User",
        "username": "testbad", "email": "notanemail",
        "password": "Test123456", "role": "learner"})
    check("bad email rejected", "valid email" in bad.lower())

    # --- 4. Bad username is rejected ---
    token = csrf(c.get("/auth/register"))
    bad2 = c.post("/auth/register", {
        "csrf_token": token, "first_name": "Test", "last_name": "User",
        "username": "ab", "email": "testbad2@example.com",
        "password": "Test123456", "role": "learner"})
    check("short username rejected", "Username must be" in bad2)

    # --- 5. Register a learner with a nickname ---
    token = csrf(c.get("/auth/register"))
    out = c.post("/auth/register", {
        "csrf_token": token, "first_name": "Test", "last_name": "Learner",
        "username": "TestLearner", "email": "testlearner@example.com",
        "password": "Test123456", "role": "learner"})
    check("learner registered (redirected to login)",
          "Log in" in out or "Account created" in out)

    # --- 6. Duplicate username is rejected ---
    token = csrf(c.get("/auth/register"))
    dup = c.post("/auth/register", {
        "csrf_token": token, "first_name": "Test", "last_name": "Other",
        "username": "TestLearner", "email": "other@example.com",
        "password": "Test123456", "role": "learner"})
    check("duplicate username rejected", "username is taken" in dup.lower())

    token = csrf(c.get("/auth/register"))
    out2 = c.post("/auth/register", {
        "csrf_token": token, "first_name": "Test", "last_name": "Contributor",
        "username": "TestContrib", "email": "testcontrib@example.com",
        "password": "Test123456", "role": "contributor"})
    check("contributor registered", "Log in" in out2 or "Account created" in out2)

    # --- 8. Login by email ---
    login_page = c.get("/auth/login")
    token = csrf(login_page)
    dash = c.post("/auth/login", {
        "csrf_token": token, "email": "testlearner@example.com",
        "password": "Test123456"})
    check("login by email works", "Karibu, TestLearner" in dash)
    check("dashboard greets by nickname", "Karibu, TestLearner!" in dash)
    check("dashboard shows level", "Level:" in dash and "Mgeni" in dash)
    check("dashboard shows email-not-confirmed note",
          "not confirmed yet" in dash)

    # --- 9. Profile page ---
    prof = c.get("/auth/profile")
    check("profile page loads", "My profile" in prof)
    check("profile shows nickname", "TestLearner" in prof)
    check("profile has 6 cartoon choices",
          prof.count("avatar-choice") >= 6)
    check("profile has upload field", 'name="photo"' in prof)
    check("profile has username change", 'name="username"' in prof)

    # --- 10. Pick a cartoon avatar ---
    token = csrf(prof)
    prof2 = c.post("/auth/profile", {
        "csrf_token": token, "avatar": "img/avatars/lion.webp"})
    check("avatar picked", "display picture is updated" in prof2.lower())
    prof3 = c.get("/auth/profile")
    check("avatar shown on profile", "img/avatars/lion.webp" in prof3)

    # --- 11. Change nickname ---
    token = csrf(prof3)
    prof4 = c.post("/auth/profile", {
        "csrf_token": token, "username": "TestLearner2"})
    check("nickname changed", "TestLearner2" in prof4)
    dash2 = c.get("/dashboard")
    check("dashboard uses new nickname", "Karibu, TestLearner2" in dash2)

    board = c.get("/leaderboard")
    check("leaderboard loads", "Leaderboard" in board)
    for name in ["Zawadi", "Mgeni", "Amina", "Baraka", "Neema", "Juma"]:
        check(f"leaderboard shows {name}", name in board)
    check("leaderboard shows XP", "XP" in board)
    check("leaderboard shows avatars", "board-avatar" in board)
    check("leaderboard shows my row", "You" in board)

    # --- 13. Nav says Leaderboard (not Board) ---
    check("nav says Leaderboard", ">Leaderboard<" in board)
    check("nav has Profile link", "Profile" in board)

    stories = c.get("/stories")
    check("stories page loads", "Choose a story" in stories)
    check("stories shows Wanjiru", "Wanjiru" in stories)
    check("stories shows Mombasa", "Mombasa" in stories)
    check("stories shows Zanzibar", "Zanzibar" in stories)
    check("stories hides Kamba", "Kamba" not in stories)
    check("stories hides Dholuo/Luo", "Luo" not in stories
          and "Ochieng" not in stories)
    check("stories hides Luganda", "Luganda" not in stories
          and "Nakato" not in stories)
    check("stories shows 3 available", "3 stories available" in stories)
    check("Mombasa cover image present", "mombasa-cover.webp" in stories)
    check("Zanzibar cover image present", "zanzibar-cover.webp" in stories)
    check("Wanjiru cover image present", "scene-01.png" in stories)
    check("quiz points + XP shown", "quiz points" in stories
          and "XP" in stories)

    # --- 15. Cover images actually load ---
    for img in ["mombasa-cover.webp", "zanzibar-cover.webp"]:
        try:
            req = urllib.request.Request(
                BASE + "/static/img/scenes/" + img, method="GET")
            resp = c.opener.open(req, timeout=15)
            check(f"cover {img} loads ({resp.status})",
                  resp.status == 200 and len(resp.read()) > 1000)
        except Exception as e:
            check(f"cover {img} loads", False, str(e))
    for av in ["lion", "giraffe", "elephant", "zebra", "baobab", "dhow"]:
        try:
            req = urllib.request.Request(
                BASE + f"/static/img/avatars/{av}.webp", method="GET")
            resp = c.opener.open(req, timeout=15)
            check(f"avatar {av} loads ({resp.status})",
                  resp.status == 200 and len(resp.read()) > 1000)
        except Exception as e:
            check(f"avatar {av} loads", False, str(e))

    # --- 16. Login by nickname (username fallback) ---
    c2 = Client()
    lp = c2.get("/auth/login")
    token = csrf(lp)
    dash3 = c2.post("/auth/login", {
        "csrf_token": token, "email": "TestLearner2",
        "password": "Test123456"})
    check("login by nickname works", "Karibu, TestLearner2" in dash3)

    c3 = Client()
    lp3 = c3.get("/auth/login")
    token = csrf(lp3)
    contrib = c3.post("/auth/login", {
        "csrf_token": token, "email": "testcontrib@example.com",
        "password": "Test123456"})
    check("contributor login works", "contributor code" in contrib.lower())
    check("contributor code format MT-C-",
          "MT-C-" in contrib)

    # --- Cleanup: delete the two test users ---
    import os
    os.environ.setdefault("SECRET_KEY", "")
    # Read the real secret the server uses.
    secret = ""
    for name in ("SECRET_KEY.local.txt", "SECRET_KEY.txt"):
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
        if os.path.isfile(p):
            with open(p, "rb") as f:
                raw = f.read()
            if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
                secret = raw.decode("utf-16").strip()
            else:
                secret = raw.decode("utf-8", errors="ignore").strip()
            break
    if secret:
        os.environ["SECRET_KEY"] = secret
    from app import create_app, db
    from app.models import User, QuizResult, Artwork
    app = create_app()
    with app.app_context():
        for uname in ("TestLearner2", "TestContrib"):
            u = User.query.filter_by(username=uname).first()
            if u:
                QuizResult.query.filter_by(user_id=u.id).delete()
                Artwork.query.filter_by(user_id=u.id).delete()
                db.session.delete(u)
                db.session.commit()
                print("deleted test user", uname)
            else:
                print("test user not found (already gone):", uname)

    print(f"\n{len(PASS)} passed, {len(FAIL)} failed.")
    if FAIL:
        print("FAILED:", ", ".join(FAIL))
        raise SystemExit(1)
    print("ALL OK")


if __name__ == "__main__":
    main()
