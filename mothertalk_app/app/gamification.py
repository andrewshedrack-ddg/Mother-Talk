"""Duolingo-style motivation layer: XP, levels, streaks and a daily goal.

One quiz point = 10 XP. Finishing a colouring artwork = 15 XP, once per
artwork per learner (the ARTWORK table's unique constraint is what makes
it once-only). XP is always derived from real work in the database,
never stored as a number that can drift.
"""
from datetime import date, timedelta

from app.models import (Artwork, Progress, QuizResult, User,
                      get_daily_goal)

XP_PER_POINT = 10
XP_PER_ARTWORK = 15

# (minimum XP, Swahili title). Climb from guest to elder.
LEVELS = [
    (0, "Mgeni"),          # guest
    (50, "Mwanafunzi"),    # student
    (150, "Msomi"),        # scholar
    (300, "Mpenda Lugha"), # language lover
    (500, "Shujaa"),       # hero
    (800, "Mzee"),         # elder
]


def artwork_xp(user_id):
    """XP from finished colouring artworks: 15 XP each, once per artwork."""
    return sum(a.xp_awarded for a in Artwork.query.filter_by(user_id=user_id).all())


def total_xp(user_id):
    points = sum(a.score for a in QuizResult.query.filter_by(user_id=user_id).all())
    return points * XP_PER_POINT + artwork_xp(user_id)


def level_for(xp):
    """Return (title, xp_into_level, xp_needed_for_next, progress_percent)."""
    current = LEVELS[0]
    nxt = None
    for i, lvl in enumerate(LEVELS):
        if xp >= lvl[0]:
            current = lvl
            nxt = LEVELS[i + 1] if i + 1 < len(LEVELS) else None
    if nxt is None:
        return current[1], xp - current[0], 0, 100
    span = nxt[0] - current[0]
    into = xp - current[0]
    return current[1], into, span - into, round(100 * into / span)


def streak_days(user_id):
    """Consecutive days with at least one quiz attempt, counting back from today."""
    days = sorted({a.created.date() for a in
                   QuizResult.query.filter_by(user_id=user_id).all()}, reverse=True)
    streak, cursor = 0, date.today()
    for d in days:
        if d == cursor:
            streak += 1
            cursor -= timedelta(days=1)
        elif d == cursor - timedelta(days=1) and streak == 0:
            # Last activity yesterday still keeps the streak alive today.
            streak += 1
            cursor = d - timedelta(days=1)
        else:
            break
    return streak


def xp_today(user_id):
    today = date.today()
    quiz_xp = sum(a.score for a in QuizResult.query.filter_by(user_id=user_id).all()
                  if a.created.date() == today) * XP_PER_POINT
    art_xp = sum(a.xp_awarded for a in Artwork.query.filter_by(user_id=user_id).all()
                 if a.created.date() == today)
    return quiz_xp + art_xp


def summary(user_id):
    xp = total_xp(user_id)
    title, into, needed, pct = level_for(xp)
    today = xp_today(user_id)
    # Daily goal comes from the admin settings page when set (10/20/30);
    # with nothing stored it is 30, exactly as before.
    goal = get_daily_goal()
    return {
        "xp": xp,
        "level": title,
        "level_progress_pct": pct,
        "xp_to_next_level": needed,
        "streak": streak_days(user_id),
        "daily_goal_xp": goal,
        "xp_today": today,
        "daily_goal_pct": min(100, round(100 * today / goal)),
    }


def ordinal(n):
    """1 -> "1st", 2 -> "2nd", 3 -> "3rd", 4 -> "4th", 11 -> "11th" ..."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def stories_completed(user_id):
    """Stories this learner has finished (PROGRESS marked completed)."""
    return Progress.query.filter_by(
        user_id=user_id, completion_status="completed").count()


def leaderboard_rows():
    """Every learner, ranked: XP first, then longer streak, then name A-Z.

    One row per learner, even with 0 XP, so a new learner can see where
    they stand from their first day. Rank and rank_label are filled in
    after sorting. No new tables or columns: everything is derived from
    quiz results, finished artworks and progress rows.
    """
    rows = []
    for user in User.query.filter_by(role="learner").all():
        xp = total_xp(user.id)
        # The name on the board is the nickname (username), the name
        # the learner chose to be called by. It is unique, so the
        # board never shows two learners with the same name.
        rows.append({
            "name": user.username,
            "username": user.username,
            "avatar": user.avatar,
            "xp": xp,
            "level": level_for(xp)[0],
            "streak": streak_days(user.id),
            "stories_completed": stories_completed(user.id),
        })
    rows.sort(key=lambda r: (-r["xp"], -r["streak"], r["name"].lower(),
                             r["username"].lower()))
    for i, row in enumerate(rows, start=1):
        row["rank"] = i
        row["rank_label"] = ordinal(i)
    return rows
