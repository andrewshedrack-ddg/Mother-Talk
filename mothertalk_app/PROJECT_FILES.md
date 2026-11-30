# MotherTalk project files — what is what

Short guide to this folder, in plain words. The code you must
understand for the defence is in `app/`. The rest is tools, content
and things the computer manages for you.

## What .gitignore does

`.gitignore` is a list of things Git must never upload to GitHub.
It protects you in three ways:

- **Your database stays private.** `instance/` holds `mothertalk.db`,
  the real database with real users, passwords and quiz results.
  It must never go to GitHub, or anyone could download it.
- **Your secret stays secret.** `.env` would hold passwords and keys.
  There is no `.env` file here now, and if one ever appears, Git
  ignores it.
- **Junk stays out.** `venv/` is the Python install (thousands of
  files, very large), `__pycache__/` is bytecode the computer makes
  by itself, and `*.bak-*` are old backup copies. None of these
  belong on GitHub. GitHub should hold only your code and your
  content, so anyone can download it and run it fresh.

If a file is ignored, it still works on your computer. Ignored only
means "do not upload".

## Folders

- `app/` — the actual program. This is the code to learn for the
  defence (see below).
- `stories/` — the six story scripts (JSON files). Each story is one
  file: scenes, choices, quizzes and the words in the language.
- `audio/` — the native-speaker MP3 clips (Wanjiru story, 3 scenes).
- `data/` — small lists the app reads: `catalogue.json` (story list),
  `languages.json` (the languages), `colouring.json` (the 30
  colouring artworks).
- `instance/` — the live database file, `mothertalk.db`. Made by the
  app the first time it runs. Never delete it, never upload it.
- `venv/` — the Python install for this project (Flask and friends).
  Made once with `python -m venv venv`. Never delete it while the
  app runs from it, never upload it.
- `dev-tools/` — test scripts and one-off helpers
  (`verify_live_db.py`, `test_leaderboard_live.py`,
  `test_changes.py`, `seed_demo_users.py`). Not part of
  the app. Read `dev-tools/README.md` for how to run them.

## Files at the top

- `run.py` — starts the app for local development (debug server).
  For the defence demo, use `run_live.py` instead.
- `run_live.py` — starts the app the way you run it on your PC:
  reads the secret from `SECRET_KEY.local.txt`, serves on
  http://127.0.0.1:5000. This is the file to run.
- `start_flask.ps1` — starts the server on your PC (runs
  `run_live.py` in the background). `restart_flask.ps1` — stops
  it and starts it again. Windows only; use these instead of
  typing the command by hand.
- `wsgi.py` — the start file for a real host (Render,
  PythonAnywhere). You do not need it while running locally.
- `config.py` — the settings: where the database lives (SQLite file
  here, PostgreSQL when DATABASE_URL is set), where the stories,
  audio and data folders are, and the session rules.
- `requirements.txt` — the list of Python packages the app needs
  (Flask, Flask-Login, Flask-SQLAlchemy, Flask-Limiter, Flask-WTF,
  pyotp, qrcode, gunicorn, psycopg). Install with
  `pip install -r requirements.txt`.
- `README.md` — the project overview. `DOCUMENTATION.md` — the
  longer write-up. Both describe the project; read them before
  the defence, and fix them if they fall behind the code.
- `.gitignore` — the do-not-upload list, explained above.
- `SECRET_KEY.local.txt` — your secret key for running locally.
  Only on your PC, never on GitHub.

## The code to learn for the defence (all inside `app/`)

- `app/__init__.py` — builds the app: loads the settings, starts
  the database, registers the blueprints, and holds the
  `create-admin`, `set-admission` and `disable-2fa` commands.
- `app/models.py` — the database tables as Python classes: User,
  Story, AudioRecording, Progress, QuizResult, Artwork,
  ActivityLog, SiteSetting. If you can explain these eight tables,
  you can explain the whole database. User also carries the
  nickname (username), email check, contributor code and picture.
- `app/auth/` — sign up, log in, log out, the admin login
  (name + secret code + password + authenticator code), the
  profile page (picture and username), and email confirmation.
- `app/email_utils.py` — sends the welcome email and checks the
  confirmation link. If no email server is set up, sign-up
  still works and the email is simply skipped.
- `app/admin/` — the admin portal: dashboard, stories, users,
  accounts, database view, activity log, settings.
- `app/story/` — the front door (sign up / log in gate), the story
  list, the story player, the learner dashboard, the leaderboard.
- `app/assessment/` — marking a quiz (one small file).
- `app/contribute/` — contributors upload story scripts and audio.
- `app/audio/` — serves the MP3 clips to logged-in learners.
- `app/api/` — the public JSON data endpoints (languages, stories,
  leaderboard). A future phone app would read these.
- `app/colouring/` — Colouring Studio: gallery, painting page,
  saving a finished painting (+15 XP, once per artwork).
- `app/gamification.py` — XP, levels (Mgeni to Mzee), streaks,
  daily goal and the leaderboard ranking.
- `app/extensions.py` — two shared tools: the login rate limit
  and the form protection (CSRF).
- `app/templates/` — the pages (HTML). `base.html` is the frame
  every page sits in; the rest are the single pages.
- `app/static/` — CSS, JavaScript, images and the service worker
  (`sw.js`, the offline cache).

## What you can safely ignore

`venv/`, `__pycache__/`, `instance/` (except that the database
lives there), and `dev-tools/` are tools and working files, not
code to explain. If the defence panel asks how the app works,
walk them through `app/models.py`, then one blueprint
(`app/story/` for learners, `app/admin/` for the portal), then
one template. That covers it.
