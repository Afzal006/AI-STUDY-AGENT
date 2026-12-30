from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Iterable

from app.models.db_models import StudyPlan, StudyPreferences, StudySession, Subject, SyllabusTopic, TimetableVersion


def _hhmm_to_mins(value: str) -> int:
    h, m = value.split(":")
    return int(h) * 60 + int(m)


def _mins_to_hhmm(value: int) -> str:
    value %= 24 * 60
    return f"{value // 60:02d}:{value % 60:02d}"


def _snapshot(db, plan: StudyPlan, reason: str) -> None:
    sessions = db.query(StudySession).filter(StudySession.plan_id == plan.id).all()
    db.add(TimetableVersion(
        user_id=plan.user_id,
        plan_id=plan.id,
        version_number=plan.version,
        reason=reason,
        sessions_snapshot=[{
            "id": s.id, "title": s.title, "scheduled_date": s.scheduled_date.isoformat(),
            "start_time": s.start_time, "end_time": s.end_time, "status": s.status,
        } for s in sessions],
    ))


def generate_study_plan(db, user_id: str, title: str = "Study Plan", horizon_days: int = 14,
                        weak_subject_names: Iterable[str] = ()) -> dict:
    prefs = db.query(StudyPreferences).filter(StudyPreferences.user_id == user_id).first()
    subjects = db.query(Subject).filter(Subject.user_id == user_id).all()
    topics = db.query(SyllabusTopic).filter(
        SyllabusTopic.user_id == user_id, SyllabusTopic.status != "completed"
    ).all()
    for old in db.query(StudyPlan).filter(StudyPlan.user_id == user_id).all():
        old.status = "superseded"
    plan = StudyPlan(user_id=user_id, title=title, horizon_days=horizon_days, status="active")
    db.add(plan)
    db.flush()
    weak = {x.lower() for x in weak_subject_names}
    subject_map = {s.id: s for s in subjects}
    sessions_created = 0
    start = date.today()
    cursor = 0
    available = prefs.available_days if prefs else ["mon", "tue", "wed", "thu", "fri"]
    day_names = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    duration = min(prefs.preferred_session_minutes if prefs else 50, 180)
    for topic in sorted(topics, key=lambda x: (-x.importance, -x.difficulty, x.order_index)):
        while cursor < horizon_days:
            d = start + timedelta(days=cursor)
            cursor += 1
            if day_names[d.weekday()] not in available:
                continue
            start_mins = 18 * 60
            subject = subject_map.get(topic.subject_id)
            priority = topic.importance * 10 + topic.difficulty * 5
            if subject and subject.name.lower() in weak:
                priority += 20
            db.add(StudySession(
                user_id=user_id, plan_id=plan.id, subject_id=topic.subject_id, topic_id=topic.id,
                title=f"Study: {topic.title}", session_type="study", scheduled_date=d,
                start_time=_mins_to_hhmm(start_mins), end_time=_mins_to_hhmm(start_mins + duration),
                duration_minutes=duration, status="scheduled", priority_score=priority,
            ))
            sessions_created += 1
            break
    _snapshot(db, plan, "initial")
    db.commit()
    db.refresh(plan)
    return {"plan": plan, "sessions_created": sessions_created, "conflicts": []}


def adapt_study_plan(db, user_id: str, plan_id: str | None = None, reason: str = "manual",
                     horizon_days: int = 14, missed_session_ids: list[str] | None = None,
                     extra_practice_topic_id: str | None = None, extra_practice_sessions: int = 0) -> dict:
    plan = db.query(StudyPlan).filter(StudyPlan.id == plan_id, StudyPlan.user_id == user_id).first() if plan_id else \
        db.query(StudyPlan).filter(StudyPlan.user_id == user_id, StudyPlan.status == "active").first()
    if not plan:
        result = generate_study_plan(db, user_id, horizon_days=horizon_days)
        plan = result["plan"]
    missed = set(missed_session_ids or [])
    moved = 0
    for session in db.query(StudySession).filter(StudySession.plan_id == plan.id).all():
        if session.id in missed or (session.status == "skipped" and reason == "missed_session"):
            session.status = "rescheduled"
            session.scheduled_date = date.today() + timedelta(days=1)
            moved += 1
    plan.version += 1
    plan.updated_at = datetime.utcnow()
    _snapshot(db, plan, reason)
    db.commit()
    db.refresh(plan)
    return {"plan": plan, "rescheduled_count": moved, "conflicts": []}

