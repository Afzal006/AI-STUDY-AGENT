from __future__ import annotations

from datetime import date, timedelta

from app.models.db_models import RevisionRecord, SyllabusTopic


def schedule_initial_revision(db, user_id: str, topic: SyllabusTopic, days_from_now: int = 1) -> RevisionRecord:
    existing = db.query(RevisionRecord).filter(
        RevisionRecord.user_id == user_id, RevisionRecord.topic_id == topic.id,
        RevisionRecord.status == "scheduled"
    ).first()
    if existing:
        existing.next_review_date = date.today() + timedelta(days=max(1, days_from_now))
        db.flush()
        return existing
    record = RevisionRecord(
        user_id=user_id, topic_id=topic.id, interval_days=max(1, days_from_now),
        next_review_date=date.today() + timedelta(days=max(1, days_from_now)),
    )
    db.add(record)
    db.flush()
    return record


def complete_revision(db, record: RevisionRecord, quality: int) -> RevisionRecord:
    quality = max(0, min(5, int(quality)))
    if quality < 3:
        record.repetitions = 0
        record.interval_days = 1
        record.ease_factor = max(1.3, record.ease_factor - 0.2)
    else:
        record.repetitions += 1
        record.interval_days = max(1, round(record.interval_days * record.ease_factor))
        record.ease_factor = max(1.3, record.ease_factor + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02)))
    record.next_review_date = date.today() + timedelta(days=record.interval_days)
    record.status = "scheduled"
    db.flush()
    return record

