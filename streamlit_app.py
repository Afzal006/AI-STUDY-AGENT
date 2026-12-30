"""STUDYMATE AI — Complete Streamlit Web Application.

Reuses all existing Python business logic from backend/app/:
- Deterministic conflict-aware study planner & adaptive rescheduling engine
- SM-2 spaced repetition engine
- scikit-learn / pandas / numpy multi-signal weakness detection
- PyMuPDF PDF syllabus extraction + Gemini AI interpretation
- Google Gemini AI Tutor, Study Material Generator, & Quiz System
- Firebase Auth (REST + Admin SDK), Cloud Firestore sync, & Firebase Storage PDF uploads
- Automatic zero-config SQLite + PBKDF2 local fallback when Firebase secrets are unset

Deployable directly to Streamlit Community Cloud with no separate backend server required.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ----------------------------------------------------------------------------
# 1. Inject Streamlit Secrets into os.environ BEFORE importing backend modules
# ----------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def _load_streamlit_secrets_into_env() -> None:
    """Safely bridge st.secrets into os.environ without printing any secret values."""
    try:
        secrets = st.secrets
        secrets_dict = dict(secrets)
    except Exception:
        # No secrets.toml locally — fall back to backend/.env seamlessly
        return
    simple_keys = [
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "FIREBASE_WEB_API_KEY",
        "FIREBASE_PROJECT_ID",
        "FIREBASE_STORAGE_BUCKET",
        "FIREBASE_SERVICE_ACCOUNT_JSON",
        "FIREBASE_SERVICE_ACCOUNT_PATH",
        "AUTH_MODE",
        "LOCAL_JWT_SECRET",
        "DATABASE_URL",
        "FRONTEND_URL",
    ]
    for key in simple_keys:
        val = secrets_dict.get(key)
        if val is not None and str(val).strip():
            os.environ[key] = str(val).strip()
    if "firebase_service_account" in secrets_dict and not os.environ.get("FIREBASE_SERVICE_ACCOUNT_JSON"):
        try:
            sa_dict = dict(secrets_dict["firebase_service_account"])
            if sa_dict.get("project_id") and not str(sa_dict.get("private_key", "")).startswith("-----BEGIN PRIVATE KEY-----\nYOUR_KEY"):
                os.environ["FIREBASE_SERVICE_ACCOUNT_JSON"] = json.dumps(sa_dict)
        except Exception:
            pass


_load_streamlit_secrets_into_env()

# Reuse existing backend modules directly (zero duplicate algorithms)
from app.ai.gemini_client import GeminiNotConfiguredError, GeminiServiceError, gemini_client
from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.core.firebase import get_firestore_client, upload_pdf_to_storage
from app.core.firebase_auth_rest import (
    firebase_login_email,
    firebase_register_email,
    firebase_send_password_reset,
    is_firebase_web_auth_enabled,
)
from app.core.security import hash_password, verify_password
from app.ml.weakness import compute_weakness_report
from app.models.db_models import (
    AIConversation,
    AcademicProfile,
    Achievement,
    Exam,
    LearningAnalytics,
    Notification,
    Profile,
    QuizAttempt,
    QuizQuestion,
    RevisionRecord,
    SessionLog,
    StudyMaterial,
    StudyPlan,
    StudyPreferences,
    StudySession,
    Subject,
    SyllabusTopic,
    SyllabusUpload,
    TimetableVersion,
)
from app.planner.revision import complete_revision, schedule_initial_revision
from app.planner.scheduler import _hhmm_to_mins, _mins_to_hhmm, adapt_study_plan, generate_study_plan
from app.services.achievements import ACHIEVEMENT_CATALOG, compute_study_streak, evaluate_achievements
from app.services.firestore_sync import model_to_firestore_doc
from app.services.pdf_service import (
    analyze_syllabus_text,
    compute_sha256,
    extract_pdf_text,
    validate_pdf_bytes,
)

init_db()
settings = get_settings()

# ----------------------------------------------------------------------------
# 2. Page Config & Modern SaaS Styling
# ----------------------------------------------------------------------------
st.set_page_config(
    page_title="STUDYMATE AI — Smarter Learning Journey",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
      .stApp { background-color: #060a17; }
      div[data-testid="stMetric"] {
        background: #0b1121;
        border: 1px solid #1e2b4a;
        border-radius: 14px;
        padding: 14px 16px;
      }
      div[data-testid="stExpander"], div[data-testid="stForm"] {
        background: #0b1121;
        border: 1px solid #1e2b4a;
        border-radius: 14px;
      }
      .sm-badge {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 999px;
        font-size: 11px;
        font-weight: 700;
        background: rgba(124, 58, 237, 0.18);
        color: #c4b5fd;
        margin-right: 6px;
      }
      .sm-hero {
        background: linear-gradient(135deg, rgba(124,58,237,0.22), rgba(37,99,235,0.18));
        border: 1px solid rgba(124,58,237,0.35);
        border-radius: 18px;
        padding: 22px 26px;
        margin-bottom: 18px;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


def _mirror_to_firestore(collection: str, obj) -> None:
    """Best-effort mirror of user-owned records to Cloud Firestore when configured."""
    fs = get_firestore_client()
    if fs is None:
        return
    try:
        fs.collection(collection).document(str(obj.id)).set(model_to_firestore_doc(obj), merge=True)
    except Exception:
        pass


def _upsert_daily_analytics(db, user_id: str, d: date, add_minutes=0, add_completed=0, add_missed=0, add_rev=0):
    row = db.query(LearningAnalytics).filter(LearningAnalytics.user_id == user_id, LearningAnalytics.metric_date == d).first()
    if not row:
        row = LearningAnalytics(
            user_id=user_id, metric_date=d,
            study_minutes=0, sessions_completed=0, sessions_missed=0, revisions_completed=0,
        )
        db.add(row)
    row.study_minutes = (row.study_minutes or 0) + add_minutes
    row.sessions_completed = (row.sessions_completed or 0) + add_completed
    row.sessions_missed = (row.sessions_missed or 0) + add_missed
    row.revisions_completed = (row.revisions_completed or 0) + add_rev
    return row


def _ensure_local_profile(db, uid: str, email: str, full_name: str, password_hash: Optional[str] = None) -> Profile:
    user = db.query(Profile).filter(Profile.id == uid).first()
    if not user:
        user = db.query(Profile).filter(Profile.email == email.lower().strip()).first()
    if not user:
        user = Profile(
            id=uid,
            email=email.lower().strip(),
            full_name=full_name.strip() or email.split("@")[0],
            password_hash=password_hash,
            role="student",
            onboarding_completed=False,
        )
        db.add(user)
        db.flush()
        db.add(
            Notification(
                user_id=user.id,
                notification_type="system",
                title="Welcome to STUDYMATE AI!",
                message="Complete your academic onboarding to generate your personalized study plan.",
            )
        )
        db.commit()
        db.refresh(user)
        _mirror_to_firestore("profiles", user)
    return user


# ----------------------------------------------------------------------------
# 3. Authentication Screen (Firebase Auth Email/Password + Local Fallback)
# ----------------------------------------------------------------------------
def render_auth_screen() -> None:
    st.markdown(
        """
        <div class="sm-hero">
          <h1 style="margin:0; font-size:32px; color:#ffffff;">🎓 STUDYMATE AI</h1>
          <p style="margin:6px 0 0; color:#ddd6fe; font-size:15px;">
            Your Personal AI. Your Smarter Learning Journey.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_left, col_right = st.columns([1.1, 1], gap="large")
    with col_left:
        st.subheader("Why students choose STUDYMATE AI")
        for line in [
            "📄 **AI Syllabus PDF Analyzer** — extract, review, and edit topics before saving",
            "📅 **Deterministic Adaptive Study Planner** — conflict-aware timetables that reschedule missed sessions",
            "🤖 **Live Gemini AI Study Tutor** — Beginner / Intermediate / Advanced explanations scoped to your syllabus",
            "📝 **Smart Quizzes & ML Weakness Detection** — objective scoring + explainable multi-signal insights",
            "🔁 **Spaced Repetition Revision Centre** — SM-2 adaptive review scheduling",
            "⏱️ **Focus Mode & Real Analytics** — verified study durations, streaks, and Plotly charts",
        ]:
            st.markdown(line)

        st.divider()
        auth_label = "Firebase Authentication" if is_firebase_web_auth_enabled() else "Local Secure Auth (configure FIREBASE_WEB_API_KEY in Secrets for Firebase Auth)"
        gemini_label = f"Connected ({gemini_client.model_name})" if gemini_client.is_configured else "Not Configured"
        st.caption(f"Auth Mode: **{auth_label}**  |  Gemini AI: **{gemini_label}**")

    with col_right:
        tab_login, tab_register, tab_reset = st.tabs(["Sign In", "Create Account", "Reset Password"])

        with tab_login:
            with st.form("login_form"):
                email = st.text_input("Email", key="login_email", placeholder="student@university.edu")
                password = st.text_input("Password", type="password", key="login_pass")
                submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)
            if submitted:
                if not email or not password:
                    st.error("Please enter both email and password.")
                else:
                    try:
                        db = SessionLocal()
                        if is_firebase_web_auth_enabled():
                            fb = firebase_login_email(email, password)
                            uid = fb["localId"]
                            user = _ensure_local_profile(db, uid, email, fb.get("displayName") or email.split("@")[0])
                        else:
                            user = db.query(Profile).filter(Profile.email == email.lower().strip()).first()
                            if not user or not verify_password(password, user.password_hash):
                                db.close()
                                st.error("Invalid email or password.")
                                return
                        st.session_state["user_id"] = user.id
                        st.session_state["user_email"] = user.email
                        st.session_state["user_name"] = user.full_name
                        st.session_state["onboarding_completed"] = bool(user.onboarding_completed)
                        db.close()
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

        with tab_register:
            with st.form("register_form"):
                full_name = st.text_input("Full Name", key="reg_name", placeholder="Aarav Sharma")
                email = st.text_input("Email", key="reg_email", placeholder="student@university.edu")
                password = st.text_input("Password (min 6 chars)", type="password", key="reg_pass")
                submitted = st.form_submit_button("Create Account", type="primary", use_container_width=True)
            if submitted:
                if len(full_name.strip()) < 2 or not email or len(password) < 6:
                    st.error("Provide a valid name, email, and password (at least 6 characters).")
                else:
                    try:
                        db = SessionLocal()
                        if is_firebase_web_auth_enabled():
                            fb = firebase_register_email(email, password, full_name)
                            uid = fb["localId"]
                            user = _ensure_local_profile(db, uid, email, full_name)
                        else:
                            existing = db.query(Profile).filter(Profile.email == email.lower().strip()).first()
                            if existing:
                                db.close()
                                st.error("An account with this email already exists.")
                                return
                            import uuid
                            user = _ensure_local_profile(
                                db, str(uuid.uuid4()), email, full_name, password_hash=hash_password(password)
                            )
                        st.session_state["user_id"] = user.id
                        st.session_state["user_email"] = user.email
                        st.session_state["user_name"] = user.full_name
                        st.session_state["onboarding_completed"] = False
                        db.close()
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

        with tab_reset:
            with st.form("reset_form"):
                reset_email = st.text_input("Registered Email", key="reset_email")
                submitted = st.form_submit_button("Send Reset Link", use_container_width=True)
            if submitted:
                if is_firebase_web_auth_enabled():
                    try:
                        firebase_send_password_reset(reset_email)
                        st.success("Password reset email sent via Firebase Auth.")
                    except Exception as exc:
                        st.error(str(exc))
                else:
                    st.info("Enable Firebase Auth (`FIREBASE_WEB_API_KEY` in Secrets) to send automated password reset emails.")


# ----------------------------------------------------------------------------
# 4. Intelligent Student Onboarding
# ----------------------------------------------------------------------------
def render_onboarding(db, user: Profile) -> None:
    st.markdown(
        """
        <div class="sm-hero">
          <h2 style="margin:0; color:#fff;">Welcome to STUDYMATE AI — Let's personalize your journey</h2>
          <p style="margin:4px 0 0; color:#ddd6fe;">Tailored for school, college, university, and competitive exam students.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    acad = db.query(AcademicProfile).filter(AcademicProfile.user_id == user.id).first()
    prefs = db.query(StudyPreferences).filter(StudyPreferences.user_id == user.id).first()

    with st.form("onboarding_form"):
        c1, c2 = st.columns(2)
        with c1:
            level = st.selectbox(
                "Educational Level",
                ["school", "college", "university", "competitive"],
                index=["school", "college", "university", "competitive"].index(acad.education_level) if acad else 1,
                format_func=lambda x: {"school": "School Student", "college": "College Student", "university": "University Student", "competitive": "Competitive Exam Aspirant"}[x],
            )
            institution = st.text_input("Institution / School / Coaching", value=acad.institution_name if acad and acad.institution_name else "")
            program = st.text_input("Class / Degree / Target Exam", value=(acad.class_or_program or acad.exam_category) if acad else "")
            goals = st.text_area("Academic Goals", value=acad.academic_goals if acad and acad.academic_goals else "", placeholder="e.g. Score 90%+ in finals")
        with c2:
            avail_days = st.multiselect(
                "Available Study Days",
                ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
                default=prefs.available_days if prefs else ["mon", "tue", "wed", "thu", "fri", "sat"],
            )
            daily_hours = st.slider("Daily Study Hours", 1.0, 12.0, float(prefs.daily_study_hours if prefs else 4.0), 0.5)
            pref_time = st.selectbox(
                "Preferred Study Time",
                ["morning", "afternoon", "evening", "night", "flexible"],
                index=["morning", "afternoon", "evening", "night", "flexible"].index(prefs.preferred_study_time) if prefs else 0,
            )
            session_min = st.number_input("Preferred Session Duration (min)", 15, 180, int(prefs.preferred_session_minutes if prefs else 50))
            break_min = st.number_input("Break Duration (min)", 5, 60, int(prefs.break_duration_minutes if prefs else 10))

        subjects_raw = st.text_input(
            "Initial Subjects (comma-separated)",
            placeholder="Mathematics, Physics, Computer Science",
        )
        weak_raw = st.text_input("Weak Subjects (comma-separated, optional)")
        strong_raw = st.text_input("Strong Subjects (comma-separated, optional)")

        save_btn = st.form_submit_button("Save Preferences & Continue to Dashboard", type="primary", use_container_width=True)

    if save_btn:
        if not acad:
            acad = AcademicProfile(user_id=user.id)
            db.add(acad)
        acad.education_level = level
        acad.institution_name = institution.strip()
        acad.class_or_program = program.strip()
        acad.exam_category = program.strip() if level == "competitive" else acad.exam_category
        acad.academic_goals = goals.strip()
        weak_list = [w.strip() for w in weak_raw.split(",") if w.strip()]
        strong_list = [s.strip() for s in strong_raw.split(",") if s.strip()]
        acad.weak_subjects = weak_list
        acad.strong_subjects = strong_list

        if not prefs:
            prefs = StudyPreferences(user_id=user.id)
            db.add(prefs)
        all_days = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
        prefs.available_days = avail_days or ["mon", "tue", "wed", "thu", "fri"]
        prefs.weekly_holidays = [d for d in all_days if d not in prefs.available_days]
        prefs.daily_study_hours = float(daily_hours)
        prefs.preferred_study_time = pref_time
        prefs.preferred_session_minutes = int(session_min)
        prefs.break_duration_minutes = int(break_min)
        prefs.daily_focus_goal_minutes = int(round(float(daily_hours) * 60 * 0.75))

        palette = ["#7c3aed", "#2563eb", "#0891b2", "#059669", "#d97706", "#e11d48", "#6366f1"]
        existing_names = {s.name.lower() for s in db.query(Subject).filter(Subject.user_id == user.id).all()}
        weak_lower = {w.lower() for w in weak_list}
        strong_lower = {s.lower() for s in strong_list}
        for idx, raw_name in enumerate(subjects_raw.split(",")):
            name = raw_name.strip()
            if name and name.lower() not in existing_names:
                subj = Subject(
                    user_id=user.id, name=name, color=palette[idx % len(palette)],
                    difficulty=3, is_weak=name.lower() in weak_lower, is_strong=name.lower() in strong_lower,
                )
                db.add(subj)
                db.flush()
                _mirror_to_firestore("subjects", subj)
                existing_names.add(name.lower())

        user.onboarding_completed = True
        db.commit()
        _mirror_to_firestore("profiles", user)
        _mirror_to_firestore("academic_profiles", acad)
        _mirror_to_firestore("study_preferences", prefs)
        st.session_state["onboarding_completed"] = True
        st.success("Onboarding saved!")
        st.rerun()


# ----------------------------------------------------------------------------
# 5. Individual Application Pages
# ----------------------------------------------------------------------------
def page_dashboard(db, user: Profile) -> None:
    st.markdown(
        f"""
        <div class="sm-hero">
          <h2 style="margin:0; color:#fff;">Welcome back, {user.full_name.split()[0]}</h2>
          <p style="margin:4px 0 0; color:#ddd6fe;">Real-time progress from your study sessions, exams, revisions, and AI insights.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    today = date.today()
    prefs = db.query(StudyPreferences).filter(StudyPreferences.user_id == user.id).first()
    subjects = db.query(Subject).filter(Subject.user_id == user.id).all()
    topics = db.query(SyllabusTopic).filter(SyllabusTopic.user_id == user.id).all()
    logs = db.query(SessionLog).filter(SessionLog.user_id == user.id).all()
    today_mins = sum(l.duration_minutes for l in logs if l.completed_at and l.completed_at.date() == today)
    completed_sessions = db.query(StudySession).filter(StudySession.user_id == user.id, StudySession.status == "completed").count()
    pending_tasks = db.query(StudySession).filter(StudySession.user_id == user.id, StudySession.status == "scheduled", StudySession.scheduled_date >= today).count()
    streak = compute_study_streak(db, user.id)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Daily Target", f"{today_mins/60:.1f}h / {prefs.daily_study_hours if prefs else 4.0}h")
    c2.metric("Completed Sessions", completed_sessions)
    c3.metric("Pending Tasks", pending_tasks)
    c4.metric("Study Streak", f"{streak} day{'s' if streak != 1 else ''}")

    if not subjects and not topics and not logs:
        st.info("Your workspace is clean! No fabricated statistics are shown. Head to **Subjects & Syllabus** to upload a PDF or add subjects, then generate your timetable in **My Study Planner**.")

    col_chart, col_exams = st.columns([1.6, 1])
    with col_chart:
        st.subheader("Weekly Study Hours")
        week_start = today - timedelta(days=6)
        daily = {week_start + timedelta(days=i): 0 for i in range(7)}
        for l in logs:
            if l.completed_at and l.completed_at.date() in daily:
                daily[l.completed_at.date()] += l.duration_minutes
        df_week = pd.DataFrame([{"Day": d.strftime("%a %d"), "Hours": round(m / 60.0, 2)} for d, m in sorted(daily.items())])
        fig = px.bar(df_week, x="Day", y="Hours", color_discrete_sequence=["#7c3aed"])
        fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=280, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, use_container_width=True)

    with col_exams:
        st.subheader("Upcoming Exams")
        exams = db.query(Exam).filter(Exam.user_id == user.id, Exam.exam_date >= today).order_by(Exam.exam_date.asc()).limit(5).all()
        if not exams:
            st.caption("No upcoming exams scheduled.")
        for ex in exams:
            days_left = (ex.exam_date - today).days
            st.markdown(f"**{ex.title}** — `{ex.exam_date.isoformat()}` ({'Today' if days_left == 0 else f'{days_left}d left'})")

    col_s, col_p = st.columns([1.3, 1])
    with col_s:
        st.subheader("Today's Schedule")
        today_sess = db.query(StudySession).filter(StudySession.user_id == user.id, StudySession.scheduled_date == today).order_by(StudySession.start_time.asc()).all()
        if not today_sess:
            st.caption("No sessions scheduled for today.")
        for s in today_sess:
            st.markdown(f"- **{s.start_time}–{s.end_time}** | {s.title} (`{s.status}`)")
    with col_p:
        st.subheader("Subject Progress")
        if not subjects:
            st.caption("No subjects added yet.")
        for s in subjects:
            st_topics = [t for t in topics if t.subject_id == s.id]
            done = sum(1 for t in st_topics if t.status == "completed")
            pct = (done / len(st_topics)) if st_topics else 0.0
            st.caption(f"{s.name}: {done}/{len(st_topics)} ({pct*100:.0f}%)")
            st.progress(pct)

    weak = compute_weakness_report(db, user.id)
    if weak["recommendations"]:
        st.subheader("Adaptive Recommendations")
        for rec in weak["recommendations"][:3]:
            st.warning(rec["message"])


def page_planner(db, user: Profile) -> None:
    st.title("📅 My Study Planner")
    st.caption("Deterministic conflict-aware timetable engine with automatic adaptive rescheduling.")

    acad = db.query(AcademicProfile).filter(AcademicProfile.user_id == user.id).first()
    weak_names = set(acad.weak_subjects or []) if acad else set()
    active_plan = db.query(StudyPlan).filter(StudyPlan.user_id == user.id, StudyPlan.status == "active").first()

    c1, c2, c3, c4 = st.columns([1, 1.3, 1.3, 1])
    horizon = c1.selectbox("Horizon (days)", [7, 14, 30, 60], index=1, label_visibility="collapsed")
    if c2.button("⚡ Generate Timetable", type="primary", use_container_width=True):
        res = generate_study_plan(db, user.id, title=f"Personalized Study Plan ({horizon}d)", horizon_days=horizon, weak_subject_names=weak_names)
        evaluate_achievements(db, user.id)
        st.success(f"Generated {res['sessions_created']} session(s). Conflicts: {len(res['conflicts'])}.")
        st.rerun()
    if c3.button("🔄 Adaptive Reschedule", use_container_width=True, disabled=active_plan is None):
        res = adapt_study_plan(db, user.id, plan_id=active_plan.id if active_plan else None, reason="manual_rebalance", horizon_days=horizon)
        st.success(f"Timetable adapted to v{res['plan'].version}: {res['rescheduled_count']} session(s) placed.")
        st.rerun()
    show_versions = c4.toggle("Versions", value=False)

    if active_plan and active_plan.has_conflicts:
        st.warning(f"**{len(active_plan.conflict_summary or [])} scheduling conflict(s) detected.** STUDYMATE AI never silently overbooks your study hours.")
        for c in (active_plan.conflict_summary or [])[:6]:
            st.caption(f"• **{c.get('topic')}** — {c.get('reason')}")

    if show_versions:
        versions = db.query(TimetableVersion).filter(TimetableVersion.user_id == user.id).order_by(TimetableVersion.created_at.desc()).limit(15).all()
        with st.expander(f"Timetable Version History ({len(versions)})", expanded=True):
            for v in versions:
                st.markdown(f"**v{v.version_number}** — {v.reason} ({len(v.sessions_snapshot or [])} sessions)")

    subjects = db.query(Subject).filter(Subject.user_id == user.id).all()
    subj_map = {s.id: s.name for s in subjects}

    with st.expander("➕ Add Custom Study Task"):
        with st.form("custom_task_form"):
            ct1, ct2, ct3, ct4, ct5 = st.columns([2, 1.2, 1.2, 1, 0.8])
            t_title = ct1.text_input("Task Title", placeholder="Solve past paper")
            t_subj = ct2.selectbox("Subject", [""] + [s.id for s in subjects], format_func=lambda x: "General" if not x else subj_map.get(x, "Subject"))
            t_date = ct3.date_input("Date", value=date.today())
            t_time = ct4.time_input("Start", value=datetime.strptime("16:00", "%H:%M").time())
            t_dur = ct5.number_input("Min", 15, 240, 50)
            if st.form_submit_button("Add Task", type="primary"):
                if t_title.strip():
                    s_str = t_time.strftime("%H:%M")
                    ns = StudySession(
                        user_id=user.id,
                        plan_id=active_plan.id if active_plan else None,
                        subject_id=t_subj or None,
                        title=t_title.strip(),
                        session_type="custom",
                        scheduled_date=t_date,
                        start_time=s_str,
                        end_time=_mins_to_hhmm(_hhmm_to_mins(s_str) + int(t_dur)),
                        duration_minutes=int(t_dur),
                        status="scheduled",
                        is_custom=True,
                    )
                    db.add(ns)
                    db.commit()
                    _mirror_to_firestore("study_sessions", ns)
                    st.success("Custom task added!")
                    st.rerun()

    sessions = db.query(StudySession).filter(StudySession.user_id == user.id).order_by(StudySession.scheduled_date.asc(), StudySession.start_time.asc()).all()
    if not sessions:
        st.info("No sessions scheduled yet. Add syllabus topics and click **Generate Timetable**.")
        return

    grouped: dict[date, list[StudySession]] = {}
    for s in sessions:
        grouped.setdefault(s.scheduled_date, []).append(s)

    for d_key, items in grouped.items():
        total_m = sum(x.duration_minutes for x in items)
        with st.expander(f"📆 {d_key.isoformat()} ({len(items)} sessions, {total_m} min)", expanded=(d_key >= date.today() and d_key <= date.today() + timedelta(days=2))):
            for s in items:
                cols = st.columns([3.5, 1, 0.8, 0.8, 0.8, 0.6])
                cols[0].markdown(f"**{s.title}**  \n`{s.start_time}–{s.end_time}` ({s.duration_minutes}m) • {subj_map.get(s.subject_id, 'General')} • P{int(s.priority_score or 0)}")
                cols[1].markdown(f"<span class='sm-badge'>{s.status}</span>", unsafe_allow_html=True)
                if s.status == "scheduled":
                    if cols[2].button("✅ Done", key=f"done_{s.id}"):
                        s.status = "completed"
                        s.actual_minutes = s.duration_minutes
                        db.add(SessionLog(user_id=user.id, session_id=s.id, subject_id=s.subject_id, topic_id=s.topic_id, mode="study", duration_minutes=s.duration_minutes, focus_rating=4))
                        _upsert_daily_analytics(db, user.id, date.today(), add_minutes=s.duration_minutes, add_completed=1)
                        if s.topic_id:
                            tp = db.query(SyllabusTopic).filter(SyllabusTopic.id == s.topic_id).first()
                            if tp:
                                tp.completed_minutes = (tp.completed_minutes or 0) + s.duration_minutes
                                tp.status = "completed"
                                schedule_initial_revision(db, user.id, tp, days_from_now=1)
                        db.commit()
                        evaluate_achievements(db, user.id)
                        st.rerun()
                    if cols[3].button("⏭ Skip", key=f"skip_{s.id}"):
                        s.status = "skipped"
                        db.commit()
                        st.rerun()
                    if cols[4].button("⚠ Miss", key=f"miss_{s.id}"):
                        _upsert_daily_analytics(db, user.id, date.today(), add_missed=1)
                        adapt_study_plan(db, user.id, plan_id=active_plan.id if active_plan else None, reason="missed_session", missed_session_ids=[s.id], horizon_days=horizon)
                        st.rerun()
                if cols[5].button("🗑", key=f"del_s_{s.id}"):
                    db.delete(s)
                    db.commit()
                    st.rerun()


def page_subjects(db, user: Profile) -> None:
    st.title("📚 Subjects, Syllabus PDF Analyzer & Exams")

    # PDF Upload
    with st.expander("📄 Upload Syllabus PDF for AI Extraction & Review", expanded=False):
        uploaded = st.file_uploader("Choose a PDF syllabus file (max 15 MB)", type=["pdf"])
        if uploaded is not None and st.button("Extract Syllabus", type="primary"):
            data = uploaded.getvalue()
            try:
                validate_pdf_bytes(data, max_mb=settings.MAX_UPLOAD_MB)
                file_hash = compute_sha256(data)
                dup = db.query(SyllabusUpload).filter(SyllabusUpload.user_id == user.id, SyllabusUpload.file_hash == file_hash).first()
                if dup:
                    st.session_state["pdf_preview"] = {
                        "upload_id": dup.id,
                        "filename": dup.filename,
                        "notice": "Duplicate upload detected — showing previously extracted syllabus.",
                        "subjects": dup.extracted_json or [],
                    }
                else:
                    text, page_count = extract_pdf_text(data)
                    parsed, method, notice = analyze_syllabus_text(text, uploaded.name)
                    storage_path = upload_pdf_to_storage(user.id, uploaded.name, data)
                    up = SyllabusUpload(
                        user_id=user.id, filename=uploaded.name, file_hash=file_hash,
                        storage_path=storage_path, page_count=page_count, char_count=len(text),
                        extraction_method=method, status="pending_review", extracted_json=parsed,
                    )
                    db.add(up)
                    db.commit()
                    db.refresh(up)
                    _mirror_to_firestore("syllabus_uploads", up)
                    st.session_state["pdf_preview"] = {
                        "upload_id": up.id, "filename": uploaded.name, "notice": notice, "subjects": parsed,
                    }
            except Exception as exc:
                st.error(str(exc))

        preview = st.session_state.get("pdf_preview")
        if preview:
            st.info(f"**{preview['filename']}** — {preview['notice']}")
            rows = []
            for s in preview["subjects"]:
                for t in s.get("topics") or []:
                    rows.append({
                        "subject_name": s.get("subject_name", "General"),
                        "unit_name": t.get("unit_name", "General"),
                        "title": t.get("title", ""),
                        "difficulty": int(t.get("difficulty") or 3),
                        "importance": int(t.get("importance") or 3),
                        "estimated_minutes": int(t.get("estimated_minutes") or 60),
                    })
            edited_df = st.data_editor(pd.DataFrame(rows), num_rows="dynamic", use_container_width=True, key="pdf_editor")
            c_save, c_cancel = st.columns(2)
            if c_save.button("✅ Confirm & Save Syllabus Topics", type="primary"):
                palette = ["#7c3aed", "#2563eb", "#0891b2", "#059669", "#d97706", "#e11d48"]
                existing_s = {s.name.lower(): s for s in db.query(Subject).filter(Subject.user_id == user.id).all()}
                saved = 0
                for idx, row in edited_df.iterrows():
                    sn = str(row.get("subject_name") or "").strip()
                    tt = str(row.get("title") or "").strip()
                    if not sn or not tt:
                        continue
                    subj = existing_s.get(sn.lower())
                    if not subj:
                        subj = Subject(user_id=user.id, name=sn, color=palette[len(existing_s) % len(palette)], difficulty=3)
                        db.add(subj)
                        db.flush()
                        existing_s[sn.lower()] = subj
                        _mirror_to_firestore("subjects", subj)
                    tp = SyllabusTopic(
                        user_id=user.id, subject_id=subj.id,
                        unit_name=str(row.get("unit_name") or "General"),
                        title=tt,
                        difficulty=max(1, min(5, int(row.get("difficulty") or 3))),
                        importance=max(1, min(5, int(row.get("importance") or 3))),
                        estimated_minutes=max(15, int(row.get("estimated_minutes") or 60)),
                        source="pdf_extracted",
                        order_index=int(idx),
                    )
                    db.add(tp)
                    db.flush()
                    _mirror_to_firestore("syllabus_topics", tp)
                    saved += 1
                db.commit()
                st.session_state.pop("pdf_preview", None)
                st.success(f"Saved {saved} topic(s)!")
                st.rerun()
            if c_cancel.button("Cancel Preview"):
                st.session_state.pop("pdf_preview", None)
                st.rerun()

    col_sub, col_top = st.columns([1, 1.8])
    subjects = db.query(Subject).filter(Subject.user_id == user.id).order_by(Subject.created_at.asc()).all()
    topics = db.query(SyllabusTopic).filter(SyllabusTopic.user_id == user.id).order_by(SyllabusTopic.order_index.asc()).all()

    with col_sub:
        st.subheader("Subjects")
        with st.form("add_subj_form"):
            sn = st.text_input("New Subject Name")
            sd = st.slider("Difficulty", 1, 5, 3)
            sw = st.checkbox("Mark as Weak Subject")
            if st.form_submit_button("Add Subject", type="primary") and sn.strip():
                if not db.query(Subject).filter(Subject.user_id == user.id, Subject.name == sn.strip()).first():
                    subj = Subject(user_id=user.id, name=sn.strip(), difficulty=sd, is_weak=sw)
                    db.add(subj)
                    db.commit()
                    db.refresh(subj)
                    _mirror_to_firestore("subjects", subj)
                    st.rerun()
                else:
                    st.error("Subject already exists.")
        for s in subjects:
            sc1, sc2 = st.columns([4, 1])
            sc1.markdown(f"**{s.name}** (Diff {s.difficulty}/5){' • ⚠️ Weak' if s.is_weak else ''}")
            if sc2.button("🗑", key=f"del_sub_{s.id}"):
                db.delete(s)
                db.commit()
                st.rerun()

    with col_top:
        st.subheader("Syllabus Topics")
        if subjects:
            with st.form("add_topic_form"):
                tc1, tc2 = st.columns(2)
                t_sub = tc1.selectbox("Subject", [s.id for s in subjects], format_func=lambda x: next(s.name for s in subjects if s.id == x))
                t_unit = tc2.text_input("Unit", value="Unit 1")
                t_title = st.text_input("Topic Title")
                tc3, tc4 = st.columns(2)
                t_min = tc3.number_input("Est. Minutes", 15, 600, 60)
                t_diff = tc4.slider("Topic Difficulty", 1, 5, 3)
                if st.form_submit_button("Add Topic", type="primary") and t_title.strip():
                    tp = SyllabusTopic(user_id=user.id, subject_id=t_sub, unit_name=t_unit, title=t_title.strip(), estimated_minutes=int(t_min), difficulty=t_diff)
                    db.add(tp)
                    db.commit()
                    db.refresh(tp)
                    _mirror_to_firestore("syllabus_topics", tp)
                    st.rerun()

        subj_name_map = {s.id: s.name for s in subjects}
        for t in topics:
            tc1, tc2, tc3 = st.columns([3.5, 1, 0.6])
            tc1.markdown(f"{'~~' if t.status == 'completed' else ''}**{t.title}**{'~~' if t.status == 'completed' else ''}  \n{subj_name_map.get(t.subject_id, '')} • {t.unit_name} • {t.estimated_minutes}m • D{t.difficulty}")
            if tc2.button("Undo" if t.status == "completed" else "Done", key=f"tog_t_{t.id}"):
                t.status = "pending" if t.status == "completed" else "completed"
                db.commit()
                st.rerun()
            if tc3.button("🗑", key=f"del_t_{t.id}"):
                db.delete(t)
                db.commit()
                st.rerun()

    st.divider()
    st.subheader("Examination Dates")
    with st.form("add_exam_form"):
        ec1, ec2, ec3, ec4 = st.columns([2, 1.5, 1.2, 1])
        ex_title = ec1.text_input("Exam Title", placeholder="Midterm / Final / Mock")
        ex_sub = ec2.selectbox("Exam Subject", [""] + [s.id for s in subjects], format_func=lambda x: "General" if not x else next(s.name for s in subjects if s.id == x))
        ex_date = ec3.date_input("Exam Date", value=date.today() + timedelta(days=14))
        if ec4.form_submit_button("Add Exam", type="primary") and ex_title.strip():
            ex = Exam(user_id=user.id, subject_id=ex_sub or None, title=ex_title.strip(), exam_date=ex_date)
            db.add(ex)
            db.commit()
            db.refresh(ex)
            _mirror_to_firestore("exams", ex)
            st.rerun()
    for ex in db.query(Exam).filter(Exam.user_id == user.id).order_by(Exam.exam_date.asc()).all():
        ec1, ec2 = st.columns([5, 1])
        ec1.markdown(f"**{ex.title}** — `{ex.exam_date.isoformat()}`")
        if ec2.button("🗑", key=f"del_ex_{ex.id}"):
            db.delete(ex)
            db.commit()
            st.rerun()


def page_assistant(db, user: Profile) -> None:
    st.title("🤖 AI Study Assistant (Gemini Tutor)")
    if not gemini_client.is_configured:
        st.warning("Configure `GEMINI_API_KEY` and `GEMINI_MODEL` in Streamlit Secrets (or `backend/.env`) to enable live Gemini AI tutoring.")
    subjects = db.query(Subject).filter(Subject.user_id == user.id).all()
    topics = db.query(SyllabusTopic).filter(SyllabusTopic.user_id == user.id).all()

    c1, c2, c3 = st.columns(3)
    subj_id = c1.selectbox("Subject Context", [""] + [s.id for s in subjects], format_func=lambda x: "General" if not x else next(s.name for s in subjects if s.id == x))
    f_topics = [t for t in topics if t.subject_id == subj_id] if subj_id else topics
    topic_id = c2.selectbox("Topic Context", [""] + [t.id for t in f_topics], format_func=lambda x: "Any Topic" if not x else next(t.title for t in f_topics if t.id == x))
    level = c3.selectbox("Explanation Level", ["beginner", "intermediate", "advanced"], index=1)

    conv = db.query(AIConversation).filter(AIConversation.user_id == user.id).order_by(AIConversation.updated_at.desc()).first()
    messages = list(conv.messages or []) if conv else []
    for m in messages:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

    if prompt := st.chat_input("Ask any academic question, request examples, or summarize a topic..."):
        with st.chat_message("user"):
            st.markdown(prompt)
        subj_name = next((s.name for s in subjects if s.id == subj_id), "General")
        topic_name = next((t.title for t in topics if t.id == topic_id), "")
        sys_inst = f"You are STUDYMATE AI, a personal academic tutor. Subject: {subj_name}. Topic: {topic_name}. Level: {level}."
        hist_txt = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in messages[-8:])
        full_prompt = (f"Conversation history:\n{hist_txt}\n\n" if hist_txt else "") + f"STUDENT: {prompt}"
        try:
            with st.spinner("Thinking with Gemini..."):
                reply = gemini_client.generate_text(full_prompt, system_instruction=sys_inst, temperature=0.5)
            with st.chat_message("assistant"):
                st.markdown(reply)
            if not conv:
                conv = AIConversation(user_id=user.id, subject_id=subj_id or None, topic_id=topic_id or None, title=prompt[:60], explanation_level=level, messages=[])
                db.add(conv)
            now_iso = datetime.now(timezone.utc).isoformat()
            messages.append({"role": "user", "content": prompt, "timestamp": now_iso})
            messages.append({"role": "assistant", "content": reply, "timestamp": now_iso})
            conv.messages = messages
            db.commit()
            _mirror_to_firestore("ai_conversations", conv)
        except (GeminiNotConfiguredError, GeminiServiceError) as exc:
            st.error(str(exc))

    if conv and st.button("Start New Conversation"):
        new_c = AIConversation(user_id=user.id, title="New Study Chat", explanation_level=level, messages=[])
        db.add(new_c)
        db.commit()
        st.rerun()


def page_materials(db, user: Profile) -> None:
    st.title("✨ AI Study Material Generator")
    subjects = db.query(Subject).filter(Subject.user_id == user.id).all()
    topics = db.query(SyllabusTopic).filter(SyllabusTopic.user_id == user.id).all()

    with st.form("mat_gen_form"):
        mc1, mc2, mc3 = st.columns(3)
        mat_type = mc1.selectbox("Material Type", ["summary", "short_notes", "detailed_notes", "flashcards", "mcq", "short_answer", "long_answer", "practice_exam", "key_concepts"])
        subj_id = mc2.selectbox("Subject", [""] + [s.id for s in subjects], format_func=lambda x: "General" if not x else next(s.name for s in subjects if s.id == x))
        difficulty = mc3.selectbox("Difficulty", ["beginner", "intermediate", "advanced"], index=1)
        focus_title = st.text_input("Topic / Focus", placeholder="e.g. Newton's Laws of Motion")
        if st.form_submit_button("Generate with Gemini", type="primary"):
            if not focus_title.strip():
                st.error("Enter a topic or focus.")
            else:
                try:
                    prompt = (
                        f"Create 5 items or a structured '{mat_type}' study resource for: {focus_title}. "
                        f"Difficulty: {difficulty}. Return strictly valid JSON: "
                        '{"title":"string","summary_text":"string","items":[{"prompt":"string","answer":"string"}]}'
                    )
                    with st.spinner("Generating AI study material..."):
                        content = gemini_client.generate_json(prompt, temperature=0.4)
                    mat = StudyMaterial(
                        user_id=user.id, subject_id=subj_id or None, material_type=mat_type,
                        title=(content.get("title") if isinstance(content, dict) else None) or f"{mat_type}: {focus_title}",
                        content=content if isinstance(content, dict) else {"summary_text": str(content)},
                        is_ai_generated=True,
                    )
                    db.add(mat)
                    db.commit()
                    db.refresh(mat)
                    _mirror_to_firestore("study_materials", mat)
                    st.success("Generated and saved!")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    for m in db.query(StudyMaterial).filter(StudyMaterial.user_id == user.id).order_by(StudyMaterial.created_at.desc()).all():
        with st.expander(f"📘 {m.title} ({m.material_type} • AI-generated)"):
            if m.content and m.content.get("summary_text"):
                st.markdown(m.content["summary_text"])
            for it in (m.content or {}).get("items") or []:
                st.markdown(f"**Q / Front:** {it.get('prompt')}  \n*A / Back:* {it.get('answer')}")
            if st.button("Delete", key=f"del_m_{m.id}"):
                db.delete(m)
                db.commit()
                st.rerun()


def page_quizzes(db, user: Profile) -> None:
    st.title("📝 Practice, Quizzes & ML Weakness Detection")
    subjects = db.query(Subject).filter(Subject.user_id == user.id).all()
    topics = db.query(SyllabusTopic).filter(SyllabusTopic.user_id == user.id).all()

    with st.form("quiz_gen_form"):
        qc1, qc2, qc3, qc4 = st.columns([1.5, 1.5, 1, 0.8])
        subj_id = qc1.selectbox("Subject", [""] + [s.id for s in subjects], format_func=lambda x: "General" if not x else next(s.name for s in subjects if s.id == x))
        focus = qc2.text_input("Topic", placeholder="e.g. Linear Equations")
        diff = qc3.selectbox("Difficulty", ["beginner", "intermediate", "advanced"], index=1)
        num_q = qc4.number_input("Questions", 1, 15, 5)
        if st.form_submit_button("Generate Quiz", type="primary"):
            if not focus.strip():
                st.error("Enter a topic.")
            else:
                try:
                    prompt = (
                        f"Generate a {diff} MCQ quiz with {int(num_q)} questions on {focus}. Return valid JSON: "
                        '{"title":"string","questions":[{"question_text":"string","options":["A","B","C","D"],"correct_answer":"exact matching option","explanation":"string"}]}'
                    )
                    with st.spinner("Generating quiz via Gemini..."):
                        data = gemini_client.generate_json(prompt, temperature=0.35)
                    q_list = (data.get("questions") if isinstance(data, dict) else None) or []
                    attempt = QuizAttempt(
                        user_id=user.id, subject_id=subj_id or None, title=data.get("title") or f"Quiz: {focus}",
                        difficulty=diff, source="ai_generated", total_questions=len(q_list), status="in_progress",
                    )
                    db.add(attempt)
                    db.flush()
                    for idx, qr in enumerate(q_list):
                        db.add(QuizQuestion(
                            attempt_id=attempt.id, user_id=user.id, question_type="mcq",
                            question_text=str(qr.get("question_text", "")),
                            options=list(qr.get("options") or []),
                            correct_answer=str(qr.get("correct_answer", "")),
                            explanation=str(qr.get("explanation", "")),
                            order_index=idx,
                        ))
                    db.commit()
                    st.session_state["active_quiz_id"] = attempt.id
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    aq_id = st.session_state.get("active_quiz_id")
    if aq_id:
        attempt = db.query(QuizAttempt).filter(QuizAttempt.id == aq_id, QuizAttempt.user_id == user.id).first()
        if attempt and attempt.status == "in_progress":
            qs = db.query(QuizQuestion).filter(QuizQuestion.attempt_id == attempt.id).order_by(QuizQuestion.order_index).all()
            st.subheader(f"Active Quiz: {attempt.title}")
            with st.form("submit_quiz_form"):
                chosen = {}
                for i, q in enumerate(qs):
                    chosen[q.id] = st.radio(f"{i+1}. {q.question_text}", q.options or ["No options"], key=f"q_{q.id}")
                if st.form_submit_button("Submit Quiz", type="primary"):
                    correct = 0
                    for q in qs:
                        q.user_answer = chosen[q.id]
                        q.is_correct = q.user_answer.strip().lower() == (q.correct_answer or "").strip().lower()
                        if q.is_correct:
                            correct += 1
                    score = round((correct / max(1, len(qs))) * 100.0, 1)
                    attempt.correct_answers = correct
                    attempt.score_percentage = score
                    attempt.status = "completed"
                    attempt.completed_at = datetime.now(timezone.utc)
                    db.commit()
                    _mirror_to_firestore("quiz_attempts", attempt)
                    st.success(f"Score: {score}% ({correct}/{len(qs)})")
                    for i, q in enumerate(qs):
                        st.markdown(f"{'✅' if q.is_correct else '❌'} **{i+1}. {q.question_text}** — Correct: `{q.correct_answer}` | {q.explanation}")
                    st.session_state.pop("active_quiz_id", None)

    st.divider()
    col_w, col_h = st.columns(2)
    with col_w:
        st.subheader("Explainable Weakness Detection")
        rep = compute_weakness_report(db, user.id)
        st.caption(rep["summary"])
        for rec in rep["recommendations"]:
            st.warning(rec["message"])
            if st.button(f"Add {rec['suggested_sessions']} practice sessions: {rec['topic_title']}", key=f"wk_{rec['topic_id']}"):
                adapt_study_plan(db, user.id, reason="weakness_practice", extra_practice_topic_id=rec["topic_id"], extra_practice_sessions=rec["suggested_sessions"])
                st.success("Practice sessions scheduled!")
                st.rerun()
    with col_h:
        st.subheader("Quiz History")
        hist = db.query(QuizAttempt).filter(QuizAttempt.user_id == user.id).order_by(QuizAttempt.started_at.desc()).limit(10).all()
        if not hist:
            st.caption("No quizzes taken yet.")
        for h in hist:
            st.markdown(f"- **{h.title}** (`{h.difficulty}`) — **{f'{h.score_percentage}%' if h.score_percentage is not None else h.status}**")


def page_revisions(db, user: Profile) -> None:
    st.title("🔁 Revision Centre (Spaced Repetition)")
    topics = db.query(SyllabusTopic).filter(SyllabusTopic.user_id == user.id).all()
    t_map = {t.id: t.title for t in topics}

    with st.form("sched_rev_form"):
        rc1, rc2, rc3 = st.columns([3, 1, 1])
        tid = rc1.selectbox("Topic", [t.id for t in topics] if topics else [""], format_func=lambda x: "Add topics first" if not x else t_map.get(x, "Topic"))
        days = rc2.number_input("Days from now", 0, 90, 1)
        if rc3.form_submit_button("Schedule", type="primary") and tid:
            tp = db.query(SyllabusTopic).filter(SyllabusTopic.id == tid, SyllabusTopic.user_id == user.id).first()
            if tp:
                rec = schedule_initial_revision(db, user.id, tp, int(days))
                db.commit()
                _mirror_to_firestore("revision_records", rec)
                st.rerun()

    today = date.today()
    due = db.query(RevisionRecord).filter(RevisionRecord.user_id == user.id, RevisionRecord.status.in_(["due", "overdue"])).order_by(RevisionRecord.next_review_date.asc()).all()
    st.subheader(f"Due & Upcoming Revisions ({len(due)})")
    if not due:
        st.info("No pending revisions.")
    for r in due:
        cols = st.columns([3, 0.8, 0.8, 0.8, 0.8])
        status_tag = "Overdue" if r.next_review_date < today else r.next_review_date.isoformat()
        cols[0].markdown(f"**{t_map.get(r.topic_id, 'Topic')}** — `{status_tag}` (Review #{r.revision_number}, EF {r.ease_factor})")
        for idx, (label, q) in enumerate([("Forgot", 1), ("Hard", 3), ("Good", 4), ("Easy", 5)], start=1):
            if cols[idx].button(label, key=f"rev_{q}_{r.id}"):
                nxt = complete_revision(db, r, quality=q)
                _upsert_daily_analytics(db, user.id, today, add_rev=1)
                db.commit()
                evaluate_achievements(db, user.id)
                st.success(f"Next review in {nxt.interval_days} day(s).")
                st.rerun()


def page_analytics(db, user: Profile) -> None:
    st.title("📊 Performance Analytics")
    days = st.selectbox("Date Range", [7, 14, 30, 90], index=2)
    end = date.today()
    start = end - timedelta(days=days - 1)
    logs = db.query(SessionLog).filter(SessionLog.user_id == user.id).all()
    daily = {start + timedelta(days=i): 0 for i in range(days)}
    for l in logs:
        if l.completed_at and start <= l.completed_at.date() <= end:
            daily[l.completed_at.date()] += l.duration_minutes
    total_h = sum(daily.values()) / 60.0
    consistency = (sum(1 for m in daily.values() if m > 0) / days) * 100.0
    quizzes = db.query(QuizAttempt).filter(QuizAttempt.user_id == user.id, QuizAttempt.status == "completed").order_by(QuizAttempt.completed_at.asc()).all()
    avg_q = round(sum(q.score_percentage or 0 for q in quizzes) / len(quizzes), 1) if quizzes else None

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Study Hours", f"{total_h:.1f}h")
    c2.metric("Consistency", f"{consistency:.0f}%")
    c3.metric("Avg Quiz Score", f"{avg_q}%" if avg_q is not None else "—")
    c4.metric("Streak", f"{compute_study_streak(db, user.id)}d")

    df_trend = pd.DataFrame([{"Date": d, "Hours": round(m / 60.0, 2)} for d, m in sorted(daily.items())])
    fig = px.area(df_trend, x="Date", y="Hours", color_discrete_sequence=["#7c3aed"])
    fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=320)
    st.plotly_chart(fig, use_container_width=True)

    col_a, col_b = st.columns(2)
    with col_a:
        st.subheader("Subject Completion (%)")
        subjects = db.query(Subject).filter(Subject.user_id == user.id).all()
        topics = db.query(SyllabusTopic).filter(SyllabusTopic.user_id == user.id).all()
        if subjects:
            s_rows = []
            for s in subjects:
                st_t = [t for t in topics if t.subject_id == s.id]
                done = sum(1 for t in st_t if t.status == "completed")
                s_rows.append({"Subject": s.name, "Completion %": round((done / len(st_t)) * 100.0, 1) if st_t else 0.0})
            fig_s = px.bar(pd.DataFrame(s_rows), x="Subject", y="Completion %", color_discrete_sequence=["#2563eb"])
            fig_s.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=280)
            st.plotly_chart(fig_s, use_container_width=True)
    with col_b:
        st.subheader("Quiz Score Progression")
        if quizzes:
            q_df = pd.DataFrame([{"Quiz": q.title[:22], "Score %": q.score_percentage or 0} for q in quizzes])
            fig_q = go.Figure(go.Scatter(x=q_df["Quiz"], y=q_df["Score %"], mode="lines+markers", line=dict(color="#10b981", width=3)))
            fig_q.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=280, yaxis_range=[0, 100])
            st.plotly_chart(fig_q, use_container_width=True)
        else:
            st.caption("Complete quizzes to see your score progression.")


def page_focus(db, user: Profile) -> None:
    st.title("⏱️ Focus & Productivity Mode")
    st.caption("Only verified actual study duration is logged — opening the timer never counts as completed.")
    subjects = db.query(Subject).filter(Subject.user_id == user.id).all()
    prefs = db.query(StudyPreferences).filter(StudyPreferences.user_id == user.id).first()
    goal = prefs.daily_focus_goal_minutes if prefs else 180
    today_mins = sum(l.duration_minutes for l in db.query(SessionLog).filter(SessionLog.user_id == user.id).all() if l.completed_at and l.completed_at.date() == date.today())

    c1, c2 = st.columns([1.4, 1])
    with c1:
        mode = st.radio("Mode", ["Pomodoro (25m)", "Short Break (5m)", "Long Break (15m)", "Custom"], horizontal=True)
        subj_id = st.selectbox("Subject", [""] + [s.id for s in subjects], format_func=lambda x: "General" if not x else next(s.name for s in subjects if s.id == x))
        started_at = st.session_state.get("focus_started_at")
        if started_at is None:
            if st.button("▶ Start Focus Timer", type="primary", use_container_width=True):
                st.session_state["focus_started_at"] = time.time()
                st.session_state["focus_mode"] = "pomodoro" if "Pomodoro" in mode else "custom_timer"
                st.rerun()
        else:
            elapsed_sec = int(time.time() - started_at)
            st.metric("Elapsed Focus Time", f"{elapsed_sec // 60:02d}:{elapsed_sec % 60:02d}")
            fc1, fc2 = st.columns(2)
            if fc1.button("⏹ Finish & Log Session", type="primary", use_container_width=True):
                mins = max(1, round(elapsed_sec / 60))
                if elapsed_sec < 30:
                    st.warning("Study for at least 30 seconds before logging a completed session.")
                else:
                    log = SessionLog(user_id=user.id, subject_id=subj_id or None, mode=st.session_state.get("focus_mode", "pomodoro"), duration_minutes=mins, focus_rating=4)
                    db.add(log)
                    _upsert_daily_analytics(db, user.id, date.today(), add_minutes=mins, add_completed=1)
                    db.commit()
                    _mirror_to_firestore("session_logs", log)
                    evaluate_achievements(db, user.id)
                    st.session_state.pop("focus_started_at", None)
                    st.success(f"Logged {mins} minute(s) of real focus time!")
                    st.rerun()
            if fc2.button("Discard Timer", use_container_width=True):
                st.session_state.pop("focus_started_at", None)
                st.rerun()

    with c2:
        st.metric("Daily Focus Goal", f"{today_mins} / {goal} min")
        st.progress(min(1.0, today_mins / max(1, goal)))
        st.metric("Current Streak", f"{compute_study_streak(db, user.id)} day(s)")


def page_achievements(db, user: Profile) -> None:
    st.title("🏆 Achievements")
    unlocked = {a.code: a for a in db.query(Achievement).filter(Achievement.user_id == user.id).all()}
    st.caption(f"{len(unlocked)} / {len(ACHIEVEMENT_CATALOG)} milestones unlocked through verified activity.")
    cols = st.columns(3)
    for idx, item in enumerate(ACHIEVEMENT_CATALOG):
        ach = unlocked.get(item["code"])
        with cols[idx % 3]:
            st.markdown(f"### {'🌟' if ach else '🔒'} {item['title']}")
            st.caption(item["description"])
            if ach:
                st.success(f"Unlocked {ach.unlocked_at.strftime('%Y-%m-%d')}")


def page_notifications_settings(db, user: Profile) -> None:
    st.title("🔔 Notifications & Settings")
    t1, t2, t3 = st.tabs(["Notifications", "Profile & Preferences", "System Status"])
    with t1:
        notifs = db.query(Notification).filter(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(30).all()
        if notifs and st.button("Mark All Read"):
            db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read.is_(False)).update({"is_read": True})
            db.commit()
            st.rerun()
        for n in notifs:
            st.markdown(f"{'🔵' if not n.is_read else '⚪'} **{n.title}** — {n.message}")
    with t2:
        with st.form("profile_update_form"):
            new_name = st.text_input("Full Name", value=user.full_name)
            if st.form_submit_button("Save Profile", type="primary"):
                user.full_name = new_name.strip() or user.full_name
                db.commit()
                _mirror_to_firestore("profiles", user)
                st.success("Profile updated.")
        if st.button("Edit Onboarding Preferences"):
            st.session_state["onboarding_completed"] = False
            st.rerun()
    with t3:
        st.json({
            "app": "STUDYMATE AI (Streamlit)",
            "firebase_web_auth_enabled": is_firebase_web_auth_enabled(),
            "firebase_admin_configured": settings.firebase_configured,
            "firebase_storage_configured": settings.firebase_storage_configured,
            "firestore_mirror_ready": get_firestore_client() is not None,
            "gemini_configured": gemini_client.is_configured,
            "gemini_model": gemini_client.model_name if gemini_client.is_configured else None,
            "database_mode": "sqlite_local" if settings.is_sqlite else "postgresql",
        })


# ----------------------------------------------------------------------------
# 6. Main App Router
# ----------------------------------------------------------------------------
def main() -> None:
    if not st.session_state.get("user_id"):
        render_auth_screen()
        return

    db = SessionLocal()
    try:
        user = db.query(Profile).filter(Profile.id == st.session_state["user_id"]).first()
        if not user:
            st.session_state.clear()
            st.rerun()
            return

        if not st.session_state.get("onboarding_completed", user.onboarding_completed):
            render_onboarding(db, user)
            return

        unread = db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read.is_(False)).count()
        with st.sidebar:
            st.markdown("## 🎓 STUDYMATE AI")
            st.caption(f"Signed in as **{user.full_name}**")
            nav = st.radio(
                "Navigation",
                [
                    "Dashboard",
                    "My Study Planner",
                    "Subjects & Syllabus",
                    "AI Study Assistant",
                    "Study Materials",
                    "Practice & Quizzes",
                    "Revision Centre",
                    "Performance Analytics",
                    "Focus Mode",
                    "Achievements",
                    f"Notifications & Settings ({unread})" if unread else "Notifications & Settings",
                ],
                label_visibility="collapsed",
            )
            st.divider()
            if st.button("Sign Out", use_container_width=True):
                st.session_state.clear()
                st.rerun()

        if nav == "Dashboard":
            page_dashboard(db, user)
        elif nav == "My Study Planner":
            page_planner(db, user)
        elif nav == "Subjects & Syllabus":
            page_subjects(db, user)
        elif nav == "AI Study Assistant":
            page_assistant(db, user)
        elif nav == "Study Materials":
            page_materials(db, user)
        elif nav == "Practice & Quizzes":
            page_quizzes(db, user)
        elif nav == "Revision Centre":
            page_revisions(db, user)
        elif nav == "Performance Analytics":
            page_analytics(db, user)
        elif nav == "Focus Mode":
            page_focus(db, user)
        elif nav == "Achievements":
            page_achievements(db, user)
        else:
            page_notifications_settings(db, user)
    finally:
        db.close()


if __name__ == "__main__":
    main()
