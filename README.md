# STUDYMATE AI

**Your Personal AI. Your Smarter Learning Journey.**

This repository currently contains a Streamlit entry point, Firebase configuration templates/rules, deployment dependency declarations, and a credential audit. The entry point is intended to provide an AI-powered study planning and tutoring application for Streamlit Community Cloud.

> **Current repository status:** `streamlit_app.py` imports `backend/app`, but that package is not present in this checkout. Restore the missing backend source or correct the imports before deploying. No real API credentials are included in this repository.

## Key Features

- **Complete Authentication & Security**: Registration, login, logout, password recovery, protected routes, profile management, JWT verification, and Supabase Row Level Security (RLS) SQL policies. Supports **Supabase Auth + PostgreSQL** in production and an automatic **local SQLite + JWT** mode for zero-config local development and automated testing.
- **Intelligent Student Onboarding**: Multi-step onboarding tailored to School, College, University, and Competitive Exam profiles — capturing subjects, syllabus preferences, exams, strengths/weaknesses, goals, availability, and break rules.
- **AI Syllabus Analyzer**: Upload syllabus PDFs (validated with PyMuPDF for magic bytes, size, empty/scanned docs, and SHA-256 duplicate detection). Extracts hierarchical subjects → units → topics → subtopics with Gemini AI (or transparent structural extraction when Gemini is unconfigured) for student review and editing before saving.
- **Deterministic Personalized Study Planner & Adaptive Rescheduling Engine**: Pure Python scheduling algorithm using priority scoring (exam urgency, difficulty, weakness, importance, revision need). Avoids overlaps, respects breaks/availability/holidays, detects real scheduling conflicts (never silently overbooks), snapshots timetable versions, and dynamically adapts when sessions are missed, topics finish early, exams move, or quiz scores drop.
- **Gemini AI Personal Study Assistant**: Context-aware AI tutor supporting Beginner / Intermediate / Advanced explanation levels, subject/topic scoping, conversation history persistence, and streaming responses when Gemini is configured.
- **AI Study Material Generator**: Generate and save summaries, short/detailed notes, flashcards, MCQs, short/long-answer questions, practice exams, and key concepts — clearly marked as AI-generated suggestions.
- **Smart Quiz & Performance System**: Subject/topic-wise quizzes with objective auto-scoring, Gemini-assisted subjective feedback, explanations, history, and score comparison over time.
- **ML Weakness Detection (`scikit-learn` / `pandas` / `numpy`)**: Multi-signal weakness analysis requiring multiple data points (never labels a student weak from a single quiz alone), with explainable, overridable recommendations.
- **Smart Spaced Repetition Revision Centre**: SM-2 inspired revision scheduling adjusted by quiz accuracy and self-reported confidence.
- **Focus & Productivity Mode**: Pomodoro and custom study timer with breaks, daily focus goals, streaks, and verified actual duration tracking.
- **Dashboard, Analytics, Notifications & Achievements**: Real database-backed Recharts analytics, meaningful empty states, customizable notifications, and milestone-driven achievements.

## Current Project Structure

```text
STUDYMATE-AI/
├── .streamlit/
│   └── secrets.toml.example
├── docs/
│   └── STREAMLIT_API_CONFIGURATION_REPORT.md
├── streamlit_app.py
├── requirements.txt
├── firebase.json
├── firestore.rules
├── storage.rules
├── firestore.indexes.json
├── .env.example
└── .gitignore
```

## Configuration

Before running or deploying, follow [docs/STREAMLIT_API_CONFIGURATION_REPORT.md](docs/STREAMLIT_API_CONFIGURATION_REPORT.md). Never commit `.env` or `.streamlit/secrets.toml`.

For local Streamlit testing:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .streamlit\secrets.toml.example .streamlit\secrets.toml
streamlit run streamlit_app.py
```

Replace the example values in `.streamlit/secrets.toml` with real credentials. Do not commit that file.
