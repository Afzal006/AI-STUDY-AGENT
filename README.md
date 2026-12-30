# STUDYMATE AI

**Your Personal AI. Your Smarter Learning Journey.**

STUDYMATE AI is a full-stack, AI-powered personal study planning and adaptive learning platform designed for school students, college students, university students, and competitive examination aspirants.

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

## Project Structure

```text
STUDYMATE-AI/
├── frontend/          # React + Vite + TypeScript + Tailwind CSS + Recharts
│   └── src/
│       ├── components/
│       ├── context/
│       ├── layouts/
│       ├── pages/
│       ├── services/
│       ├── types/
│       └── utils/
├── backend/           # FastAPI + SQLAlchemy + Pydantic + Gemini + PyMuPDF + ML
│   └── app/
│       ├── ai/
│       ├── api/
│       ├── core/
│       ├── ml/
│       ├── models/
│       ├── planner/
│       ├── schemas/
│       ├── services/
│       └── tests/
├── database/          # Supabase PostgreSQL schema, migrations, and optional seed
│   └── migrations/
├── docs/              # Architecture, setup, and API documentation
├── .env.example
└── .gitignore
```

## Quick Start (Local Development)

### 1. Backend

```bash
cd STUDYMATE-AI/backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
# Optional: create .env from ../.env.example and add GEMINI_API_KEY / SUPABASE_*
uvicorn app.main:app --reload --port 8000
```

API docs will be available at `http://localhost:8000/docs`.

### 2. Frontend

```bash
cd STUDYMATE-AI/frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

### 3. Run Automated Tests

```bash
cd STUDYMATE-AI/backend
pytest -v
```

### 4. Production Deployment (Vercel + Render + Supabase)

See [docs/setup.md](docs/setup.md) for full Supabase migration, Render backend, and Vercel frontend deployment instructions.
