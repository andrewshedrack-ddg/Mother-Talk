# Dev tools — one-off checks and helpers, not part of the app

These scripts test the app or set up demo data. They are not used
by the app itself, so they live here, out of the way. Run them from
the project root with the project venv python. Exit code 0 means
every check passed.

- `verify_live_db.py` — smoke test for the current sign-up / log-in
  flow: the eight tables exist, register works (first name, second
  name, username, email, password), login works, a learner cannot
  open the admin panel, the admin login (name + secret code +
  password + authenticator code) opens the panel. Uses a throwaway
  database in /tmp by default, so the real database in `instance/`
  is never touched. Set DATABASE_URL to test a PostgreSQL database
  instead. Run like this:

    SECRET_KEY=test-only-secret DATABASE_URL=sqlite:////tmp/mt-test.db \
        /tmp/mt-venv/bin/python dev-tools/verify_live_db.py

- `test_leaderboard_live.py` — checks the leaderboard ranking (XP,
  then streak, then name), the live story count, and the admin
  approve flow, through the real app and real HTTP round-trips.
  Also uses a throwaway database in /tmp. Note: it was written
  before the 24 Nov rebuild (one centred sign-up form, username
  field, rebuilt admin portal), so it is now stale for the
  landing-page and admin-panel checks: on 24 Nov it gave 22/38,
  with the ranking, story-count and dashboard checks all passing
  and the 16 failures all in the old landing text and the old
  admin panel. `test_changes.py` covers the current flow end to
  end instead.

- `test_changes.py` — end-to-end check for the 24 Nov changes.
  Run it on the PC that runs the app (Flask on
  http://127.0.0.1:5000). It registers a learner and a contributor,
  logs in by email and by nickname, and checks the landing page,
  dashboard, leaderboard, stories and profile. It deletes the two
  test users at the end. Prints PASS/FAIL per check. Run like this:

    python dev-tools/test_changes.py

- `seed_demo_users.py` — seeds the leaderboard with 6 demo learners
  (emails ending @mothertalk.demo, password Demo123456) and sets
  first languages to Swahili and Kikuyu only, so the site looks
  live. Run once, with the Flask server stopped. Safe to run twice.
  Remove the demo users before a real launch (delete the
  @mothertalk.demo users in the admin portal).
