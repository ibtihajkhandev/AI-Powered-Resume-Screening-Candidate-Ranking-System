# AI-Powered Resume Screening & Candidate Ranking System

A full-stack recruitment assistant with two roles. **Recruiters** upload PDF resumes, rank them against a job description and get AI feedback. **Candidates** practise role-specific interviews and receive scored feedback.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React_18-20232A?logo=react&logoColor=61DAFB)
![Supabase](https://img.shields.io/badge/Supabase-3FCF8E?logo=supabase&logoColor=white)
![Groq](https://img.shields.io/badge/Groq-gpt--oss--120b-F55036)

**Live demo:** coming soon

---

## Table of Contents

- [Screenshots](#screenshots)
- [Features](#features)
- [How Ranking Works](#how-ranking-works)
- [Tech Stack](#tech-stack)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Local Setup](#local-setup)
- [Tests](#tests)
- [Deployment](#deployment)
- [Known Limitations](#known-limitations)
- [Roadmap](#roadmap)

---

## Screenshots

### Sign Up
![Sign-up page with role selection](<img width="1359" height="686" alt="Screenshot 2026-12-26 184526" src="https://github.com/user-attachments/assets/37cb2cfe-ab43-49e0-a90e-941ab57537c0" />
)

### Candidate Dashboard
![Candidate dashboard with resume upload and resume list](<img width="1254" height="600" alt="Screenshot 2026-12-26 190147" src="https://github.com/user-attachments/assets/f3a2389c-6c66-469c-86c6-0d4aea9884e4" />
)

### Recruiter Dashboard
![Recruiter dashboard with job listings and uploaded resumes](<img width="851" height="639" alt="Screenshot 2026-12-26 190218" src="https://github.com/user-attachments/assets/828dedfa-71ec-4e64-9b75-c65ed2344d25" />
)

---

## Features

### Recruiter
- Upload up to 10 PDF resumes at a time (5 MB each)
- Automatic extraction of name, email, phone, skills and education
- Create, edit and delete job postings, with required skills detected from the description
- Ranked candidate leaderboard with skill gaps
- AI feedback per candidate: strengths, weaknesses, suggestions, missing keywords and rewritten bullet points

### Candidate
- Upload a resume and browse posted jobs
- Practise an interview for a posted job or a manually entered role
- 8 generated questions: 3 technical, 3 resume-specific, 2 behavioural
- Scores, feedback and model answers for every question
- Interview history

### Accounts and Security
- Email sign-up, login and password reset through Supabase Auth
- Role-based access (`recruiter` / `candidate`), with JWTs verified on the backend
- Row-level security on application tables and a private resume storage bucket
- The Supabase service-role key stays on the backend

---

## How Ranking Works

```
final score = 0.6 x text similarity (TF-IDF cosine) + 0.4 x skill overlap
```

| Component | What it measures |
|---|---|
| Text similarity | How closely the resume wording matches the job description |
| Skill overlap | Share of the job's detected skills that appear in the resume |

Skills are detected from a predefined keyword list. The AI model is used for feedback and interviews, not for the ranking score.

---

## Tech Stack

| Layer | Tools |
|---|---|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui, TanStack Query |
| Backend | FastAPI, Pydantic |
| NLP / ML | scikit-learn (TF-IDF), spaCy, pypdf |
| LLM | Groq API (`openai/gpt-oss-120b`) |
| Data | Supabase Auth, Postgres with RLS, Storage |

---

## Architecture

```mermaid
flowchart LR
    FE["React + Vite"] -->|Bearer JWT| API["FastAPI /api/v1"]
    FE -.->|Auth SDK| AUTH["Supabase Auth"]
    API --> AUTH
    API --> SVC["Services: pypdf, spaCy, TF-IDF"]
    API --> DB["Supabase Postgres + RLS"]
    API --> ST["Private resume storage"]
    API --> GROQ["Groq API"]
```

**Ranking flow:** upload resumes → create job → run analysis → leaderboard → AI suggestions

**Interview flow:** pick job and resume → answer 8 questions → scored feedback

### Database

| Table | Purpose |
|---|---|
| `profiles` | User role, linked to `auth.users` |
| `resumes` | File path, extracted text and fields |
| `jobs` | Title, description, required skills, owner |
| `analyses` | Scores, skill gaps, AI suggestions |
| `interview_sessions` | Questions, answers, feedback |
| `chat_messages` | Reserved for a future chat assistant |

---

## Project Structure

```
├── backend/
│   ├── app/
│   │   ├── api/routes/   # auth, resumes, jobs, analyses, interview
│   │   ├── core/         # config, security, Supabase clients
│   │   ├── schemas/      # request and response models
│   │   └── services/     # extraction, ranking, Groq, interview
│   └── tests/
├── frontend/src/         # pages, components, lib
└── supabase/             # SQL setup and migrations
```

---

## Local Setup

**Requirements:** Python 3.12, Node.js 18+, a Supabase project and a Groq API key.

### 1. Clone

```bash
git clone https://github.com/ibtihajkhandev/AI-Powered-Resume-Screening-Candidate-Ranking-System.git
cd AI-Powered-Resume-Screening-Candidate-Ranking-System
```

### 2. Database

Run these files in the Supabase SQL Editor, in order:

1. `supabase/migrations/20261221000000_profiles.sql`
2. `supabase/migrations/20261221001000_resumes.sql`
3. `supabase/setup.sql`
4. `supabase/interview_practice_fix.sql` (only needed to upgrade an older `interview_sessions` table)

### 3. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m spacy download en_core_web_sm
cp .env.example .env               # then fill in your keys
uvicorn app.main:app --reload
```

| Variable | Description |
|---|---|
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_ANON_KEY` | Anon / publishable key |
| `SUPABASE_SERVICE_ROLE_KEY` | Service-role / secret key (backend only) |
| `GROQ_API_KEY` | Groq API key |
| `GROQ_MODEL` | Defaults to `openai/gpt-oss-120b` |
| `SUPABASE_JWT_SECRET` | Legacy HS256 projects only. **Otherwise delete this line**, or login verification will fail |
| `CORS_ORIGINS` | JSON list of allowed frontend URLs |

### 4. Frontend

```bash
cd frontend
npm install
cp .env.example .env               # then fill in your values
npm run dev
```

| Variable | Description |
|---|---|
| `VITE_API_URL` | Backend URL ending in `/api/v1` |
| `VITE_SUPABASE_URL` | Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Anon / publishable key |

- Frontend: `http://localhost:5173`
- API docs: `http://localhost:8000/docs`
- Add `http://localhost:5173/reset-password` to Supabase → Auth → URL Configuration → Redirect URLs
- For local testing you can turn off **Confirm email** in Supabase Auth settings

---

## Tests

```bash
cd backend
python -m pytest        # Groq is mocked

cd ../frontend
npm run build           # type check and production build
```

The tests need the three `SUPABASE_*` variables to be set, either in `backend/.env` or in the environment. Placeholder values are enough.

---

## Deployment

### Backend on Render

| Setting | Value |
|---|---|
| Root Directory | `backend` |
| Build Command | `pip install -r requirements.txt && python -m spacy download en_core_web_sm` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/health` |

Add the backend environment variables. Set `CORS_ORIGINS` without a trailing slash:

```
CORS_ORIGINS=["https://your-app.vercel.app"]
```

### Frontend on Vercel

| Setting | Value |
|---|---|
| Root Directory | `frontend` |
| Framework Preset | Vite |

Add the three `VITE_*` variables, with `VITE_API_URL=https://your-api.onrender.com/api/v1`. Redeploy after changing any of them.

### Supabase

Set the Site URL to your Vercel URL and add `https://your-app.vercel.app/reset-password` to the Redirect URLs.

> Free hosting can put the backend to sleep when idle, so the first request may be slow. The frontend shows a "waking up" banner during this time.

---

## Known Limitations

- Skill detection uses substring matching, so false positives occur (for example, `java` is detected inside `javascript`)
- Ranking re-detects skills from the job description, so manual edits to required skills do not affect scores
- Scanned or image-only PDFs are not supported (no OCR)
- Users choose their own role at sign-up
- Recruiters rank only the resumes they uploaded themselves

---

## Roadmap

- [ ] Whole-word skill matching
- [ ] Use edited required skills in ranking
- [ ] RAG-based chat assistant over resumes (pgvector)
- [ ] Embedding-based semantic matching
- [ ] Demo seed data
- [ ] Better handling of Groq rate limits
