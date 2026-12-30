from __future__ import annotations

from datetime import date, timedelta

from app.models.db_models import Achievement, SessionLog

ACHIEVEMENT_CATALOG = {
    "first_session": ("First Focus", "Complete your first study session."),
    "seven_day_streak": ("Week Warrior", "Maintain a seven-day study streak."),
}


def compute_study_streak(db, user_id: str) -> int:
    days = {row.completed_at.date() for row in db.query(SessionLog).filter(SessionLog.user_id == user_id).all()
            if row.completed_at}
    streak = 0
    day = date.today()
    if day not in days:
        day -= timedelta(days=1)
    while day in days:
        streak += 1
        day -= timedelta(days=1)
    return streak


def evaluate_achievements(db, user_id: str) -> list[Achievement]:
    earned = []
    existing = {x.code for x in db.query(Achievement).filter(Achievement.user_id == user_id).all()}
    logs = db.query(SessionLog).filter(SessionLog.user_id == user_id).count()
    candidates = []
    if logs >= 1:
        candidates.append("first_session")
    if compute_study_streak(db, user_id) >= 7:
        candidates.append("seven_day_streak")
    for code in candidates:
        if code in existing:
            continue
        title, description = ACHIEVEMENT_CATALOG[code]
        achievement = Achievement(user_id=user_id, code=code, title=title, description=description)
        db.add(achievement)
        earned.append(achievement)
    if earned:
        db.flush()
    return earned

