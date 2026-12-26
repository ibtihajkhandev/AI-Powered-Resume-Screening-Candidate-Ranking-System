# 🤖 AI-Powered Resume Screening & Interview Platform

Full-stack recruitment assistant: recruiters upload resumes, rank candidates against job descriptions (TF-IDF + skill overlap), get Groq-powered resume feedback, and candidates practice role-specific interviews with scored feedback.

**Stack:** FastAPI · React (Vite) · Supabase (Auth, Postgres + RLS, Storage) · Groq (`openai/gpt-oss-120b`) · spaCy · pypdf

🔗 **Live Demo:** `<add Vercel URL>` · **API Docs:** `<add Render URL>/docs`

---

## ✨ Features

**Recruiter**
- Upload up to 10 PDF resumes → text + skill extraction (pypdf + spaCy)
- Create, edit, delete jobs (required skills auto-checked)
- Rank candidates: **TF-IDF cosine 60% + skill overlap 40%** (reused from notebook)
- AI feedback per candidate via Groq: strengths, weaknesses, suggestions, missing keywords, rewritten bullets
- Skill-gap analysis vs job description

**Candidate**
- Upload own resume, browse posted jobs
- **Interview practice (candidate-only):** choose a posted job or enter one manually → get 8 generated questions (3 technical, 3 resume-specific, 2 behavioral) → answer → scored feedback + model answers + strengths/weaknesses
- Forgot/reset password via Supabase email flow

**Security**
- Two roles (`recruiter`, `candidate`) stored in protected `profiles` table; JWT verified backend-side
- Row-level security on all tables (own data only)
- Service-role key backend-only; never shipped to browser

---

## 🏗 Architecture

```mermaid
flowchart LR
    FE["React 18 + Vite<br/>Tailwind · shadcn/ui · TanStack Query"]
    API["FastAPI<br/>/api/v1 · JWT verification"]
    SVC["Services<br/>pypdf · spaCy · TF-IDF · Groq"]
    AUTH["Supabase Auth"]
    DB["Supabase Postgres + RLS<br/>profiles · resumes · jobs<br/>analyses · interview_sessions"]
    ST["Supabase Storage<br/>private resumes bucket"]
    GROQ["Groq API<br/>openai/gpt-oss-120b"]

    FE -->|Bearer JWT| API
    API --> SVC
    API --> AUTH
    API --> DB
    API --> ST
    SVC --> GROQ
    FE -.->|Auth SDK| AUTH
```

**Main flows**
- **Ranking:** upload resumes → create job → `POST /analyses/run` (TF-IDF + skills) → ranked leaderboard → `POST /analyses/{id}/suggestions` (Groq JSON feedback)
- **Interview:** candidate picks job + own resume → `POST /interview/start` (Groq generates 8 questions) → answers → `POST /interview/{id}/submit` (Groq evaluates) → results screen

---

## 🗄 Database (Supabase)

| Table | Purpose |
|---|---|
| `profiles` | user role + name (linked to `auth.users`) |
| `resumes` | file path, extracted text, skills, candidate name |
| `jobs` | title, description, required skills, recruiter owner |
| `analyses` | scores (0–1), skill gaps, Groq `suggestions jsonb` |
| `interview_sessions` | questions / answers / feedback jsonb, optional `job_id`, `manual_job` |
| `chat_messages` | reserved for future chat assistant (not mounted) |

SQL order: `supabase/migrations/20261221000000_profiles.sql` → `20261221001000_resumes.sql` → `supabase/setup.sql` → `supabase/interview_practice_fix.sql`

---

## 🚀 Local Setup

**Prereqs:** Python 3.11+, Node 18+, Supabase project, Groq API key

```powershell
# Backend
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m spacy download en_core_web_sm
# configure backend/.env: SUPABASE_URL, SUPABASE_ANON_KEY,
# SUPABASE_SERVICE_ROLE_KEY, GROQ_API_KEY
uvicorn app.main:app --reload

# Frontend (new terminal)
cd frontend
npm install
# configure frontend/.env: VITE_API_URL, VITE_SUPABASE_URL, VITE_SUPABASE_ANON_KEY
npm run dev
```

- API: `http://localhost:8000` · Swagger: `/docs`
- Frontend: `http://localhost:5173`
- **Dev tip:** Supabase → Auth → Providers → Email → turn **Confirm email OFF** locally (or confirm users manually in Auth → Users)
- **Password reset:** add `http://localhost:5173/reset-password` (and prod URL) to Supabase Auth → URL Configuration → Redirect URLs

---

## 🧪 Tests

```powershell
cd backend
python -m pytest        # Groq mocked; no real API calls
cd ..\frontend
npm run build
```

Covered: ranking scores, AI feedback parsing, interview question generation + retry, answer evaluation, role/ownership guards (403/400), job edit/delete ownership, empty history.

---

## ☁️ Deployment

| Part | Platform | Notes |
|---|---|---|
| Backend | Render / Railway | Build: `pip install -r requirements.txt && python -m spacy download en_core_web_sm` · Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Frontend | Vercel | `VITE_API_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` |
| DB/Auth/Storage | Supabase | same project |

Set backend env vars + `CORS_ORIGINS` with your Vercel URL; update Supabase Site URL / Redirect URLs. **Restart backend after `.env` changes.**

---

## 🗺 Roadmap

- [ ] Context-bound chat assistant over resumes (simple first, then RAG + pgvector)
- [ ] Demo seed data & screenshots
- [ ] Rate-limit friendly UX on Groq calls