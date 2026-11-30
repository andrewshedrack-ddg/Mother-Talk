import os
import sys
from datetime import datetime, timedelta

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

SECRET = os.environ.get("SECRET_KEY", "")
if not SECRET:
    for name in ("SECRET_KEY.local.txt", "SECRET_KEY.txt"):
        path = os.path.join(PROJECT_ROOT, name)
        if os.path.isfile(path):
            with open(path, "rb") as f:
                raw = f.read()
            if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
                SECRET = raw.decode("utf-16").strip()
            else:
                SECRET = raw.decode("utf-8", errors="ignore").strip()
            break
if SECRET:
    os.environ["SECRET_KEY"] = SECRET

from app import create_app, db
from app.models import User, QuizResult, Artwork, set_site_setting

DEMO_PASSWORD = "Demo123456"

DEMOS = [
    ("Zawadi", "Zawadi Demo", "img/avatars/dhow.webp", 11, 3, [0, 1, 2]),
    ("Mgeni", "Mgeni Demo", "img/avatars/lion.webp", 11, 0, [0, 1]),
    ("Amina", "Amina Demo", "img/avatars/giraffe.webp", 8, 0, [0]),
    ("Baraka", "Baraka Demo", "img/avatars/elephant.webp", 5, 0, [0]),
    ("Neema", "Neema Demo", "img/avatars/zebra.webp", 3, 0, [1]),
    ("Juma", "Juma Demo", "img/avatars/baobab.webp", 1, 0, [3]),
]

SCENES = [
    ("wanjiru", "scene1", 1),
    ("wanjiru", "scene2", 2),
    ("wanjiru", "scene3", 1),
    ("mombasa", "scene1", 1),
    ("mombasa", "scene2", 1),
    ("mombasa", "scene3", 1),
    ("zanzibar", "scene1", 2),
    ("zanzibar", "scene2", 1),
    ("zanzibar", "scene3", 1),
]


def main():
    app = create_app()
    with app.app_context():
        # First languages: Swahili and Kikuyu only.
        set_site_setting("first_languages", "Swahili, Kikuyu")
        print("first_languages = Swahili, Kikuyu")

        today = datetime.utcnow().date()
        for nickname, full_name, avatar, points, artworks, streak_days in DEMOS:
            email = f"{nickname.lower()}@mothertalk.demo"
            user = User.query.filter_by(username=nickname).first()
            if user is None:
                user = User(username=nickname, full_name=full_name,
                            email=email, role="learner", avatar=avatar)
                user.set_password(DEMO_PASSWORD)
                db.session.add(user)
                db.session.commit()
                print(f"created {nickname} ({email})")
            else:
                # Keep the nickname and avatar fresh on re-run.
                user.avatar = avatar
                db.session.commit()
                print(f"{nickname} already exists, keeping it")

            QuizResult.query.filter_by(user_id=user.id).delete()
            Artwork.query.filter_by(user_id=user.id).delete()
            db.session.commit()

            remaining = points
            day_index = 0
            for story_id, scene_id, total in SCENES:
                if remaining <= 0:
                    break
                score = min(total, remaining)
                remaining -= score
                day = today - timedelta(days=streak_days[
                    min(day_index, len(streak_days) - 1)])
                day_index += 1
                db.session.add(QuizResult(
                    user_id=user.id, story_id=story_id, scene_id=scene_id,
                    score=score, total=total,
                    created=datetime(day.year, day.month, day.day, 12, 0, 0)))
            # Finished artworks, 15 XP each.
            for i, art_id in enumerate(["baobab", "lion", "elephant"][:artworks]):
                db.session.add(Artwork(
                    user_id=user.id, artwork_id=art_id,
                    title=f"Demo {art_id}", image_data="", xp_awarded=15,
                    created=datetime.utcnow()))
            db.session.commit()

            from app import gamification
            game = gamification.summary(user.id)
            print(f"  {nickname}: {game['xp']} XP, level {game['level']}, "
                  f"{game['streak']} day streak, avatar {avatar}")

        from app import gamification
        print("\nLeaderboard now:")
        for row in gamification.leaderboard_rows():
            print(f"  {row['rank_label']}. {row['name']} — {row['xp']} XP, "
                  f"{row['level']}, {row['streak']} day streak")


if __name__ == "__main__":
    main()
