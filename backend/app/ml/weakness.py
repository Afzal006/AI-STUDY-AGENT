from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.models.db_models import QuizAttempt, QuizQuestion, Subject


def compute_weakness_report(db, user_id: str) -> dict[str, Any]:
    subjects = {s.id: s for s in db.query(Subject).filter(Subject.user_id == user_id).all()}
    attempts = db.query(QuizAttempt).filter(QuizAttempt.user_id == user_id).all()
    by_subject: dict[str, list[float]] = defaultdict(list)
    for attempt in attempts:
        if attempt.status == "completed" and attempt.subject_id:
            by_subject[attempt.subject_id].append(float(attempt.score_percentage or 0))
    weak = []
    recommendations = []
    for subject_id, scores in by_subject.items():
        if len(scores) < 2:
            continue
        mean = sum(scores) / len(scores)
        if mean < 65:
            name = subjects.get(subject_id).name if subject_id in subjects else "Subject"
            weak.append({"subject_id": subject_id, "subject_name": name, "mean_score": round(mean, 1), "attempts": len(scores)})
            recommendations.append({
                "subject_id": subject_id,
                "topic_id": None,
                "suggested_sessions": 2,
                "message": f"{name} is a current weakness (average {mean:.0f}% across {len(scores)} quizzes).",
            })
    return {"weak_subjects": weak, "recommendations": recommendations}

