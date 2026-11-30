from datetime import date, timedelta

from app.models import (Artwork, Progress, QuizResult, User,
                      get_daily_goal)

XP_PER_POINT = 10
XP_PER_ARTWORK = 15

LEVELS = [
    (0, "Mgeni"),          # guest
    (50, "Mwanafunzi"),    # student
    (150, "Msomi"),        # scholar
    (300, "Mpenda Lugha"), # language lover
    (500, "Shujaa"),       # hero
    (800, "Mzee"),         # elder
]


def artwork_xp(user_id):
    return sum(a.xp_awarded for a in Artwork.query.filter_by(user_id=user_id).all())


def total_xp(user_id):
    points = sum(a.score for a in QuizResult.query.filter_by(user_id=user_id).all())
    return points * XP_PER_POINT + artwork_xp(user_id)


def level_for(xp):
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
    days = sorted({a.created.date() for a in
                   QuizResult.query.filter_by(user_id=user_id).all()}, reverse=True)
    streak, cursor = 0, date.today()
    for d in days:
        if d == cursor:
            streak += 1
            cursor -= timedelta(days=1)
        elif d == cursor - timedelta(days=1) and streak == 0:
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
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def stories_completed(user_id):
    return Progress.query.filter_by(
        user_id=user_id, completion_status="completed").count()


def leaderboard_rows():
    rows = []
    for user in User.query.filter_by(role="learner").all():
        xp = total_xp(user.id)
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
