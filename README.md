# Trialshopy – AI Smart Student Mentor

An AI-assisted career development platform for students: profiles and onboarding,
career exploration, skill assessments, skill-gap analysis, personalized learning
resources, adaptive roadmaps with progress tracking, and an AI Mentor grounded in
administrator-approved sources (RAG with citations).

| Layer | Stack |
| --- | --- |
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4 |
| Backend | Python, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL |
| AI | Free local models via Ollama (`qwen2.5:3b` chat, `nomic-embed-text` embeddings); JSON-stored vectors with cosine retrieval. No paid API. |

## Design principles

- **No invented results.** Scores, proficiency, skill gaps, career rankings and roadmap
  ordering come from deterministic backend services over real assessment evidence.
  Missing evidence is shown as *unknown*, never as zero.
- **The LLM only explains.** The Mentor answers from retrieved, approved knowledge
  chunks and must cite their IDs; unsupported or uncited answers are replaced by a
  safe fallback. Personal numbers are returned separately as `student_context`.
- **Secrets stay on the server.** Provider keys are backend environment variables only.

## Repository layout

```
backend/   FastAPI app (app/), Alembic migrations, tests, docs/ (per-module design notes)
frontend/  Next.js app (src/app routes, src/components, src/lib API clients), tests, e2e
```

## Features and routes

| Student route | Purpose | Main APIs (`/api/v1`) |
| --- | --- | --- |
| `/register`, `/login`, `/verify-email`, `/forgot-password` | Password + Google auth, OTP, refresh rotation | `/auth/*` |
| `/onboarding` | Four-step profile with drafts | `/users/me/profile/draft`, `/complete` |
| `/dashboard` | Overview of profile, progress, gaps, careers, resources | several |
| `/dashboard/profile` | Edit profile | `/users/me`, `/users/me/profile` |
| `/dashboard/careers` | Browse careers, required skills, set target career | `/careers`, `/careers/{id}`, `/skills` |
| `/dashboard/skills` | Skill gaps and career recommendations | `/intelligence/skill-gaps`, `/intelligence/career-recommendations` |
| `/dashboard/assessments` | Catalog, attempts with saved drafts, results | `/assessments`, `/users/me/assessment-attempts/*` |
| `/dashboard/resources` | Personalized resources and full catalog | `/intelligence/learning-resources`, `/learning-resources` |
| `/dashboard/roadmap` | Generate roadmap, report progress, history | `/learning-progress/*` |
| `/dashboard/ai-tutor` | AI Mentor conversations with source citations | `/mentor/*` |
| `/admin` | Catalog (skills, careers, assessments, resources, Mentor documents), accounts, Mentor readiness | `/admin/*`, `/mentor/admin/*` |

Interactive API docs: `http://localhost:8000/docs`.

## Local setup

For this existing local installation, use the restricted primary-database runtime:

```powershell
cd E:\Trialshopy-AI-Mentor\backend
..\backend-venv\Scripts\python.exe run_server.py
```

It loads the ignored `.env.runtime` credentials. Keep `.env` for maintenance commands;
do not run the HTTP API with its PostgreSQL administrator account. The primary database
was verified at `e6b1a9c3d742` on 2 December 2026; do not reset or reseed it.
For a new local primary installation, first run `scripts/verify_primary.py`, then
`scripts/setup_runtime_access.py` once. Neither command resets existing records.

First Super Admin: from `backend`, run
`..\backend-venv\Scripts\python.exe -m app.commands.create_super_admin` and answer the
interactive prompts. Password input is hidden. It refuses to create a second Super Admin.
Sign in with the chosen username at `http://localhost:3000/staff/login`; the dashboard
is `/admin`. Students use `/login`. Existing staff recovery uses
`..\backend-venv\Scripts\python.exe -m app.commands.staff_access --help`.

Changing `SUPERADMIN_USERNAME` / `SUPERADMIN_PASSWORD` in an env file does not change an
account that already exists. To apply them, run
`..\backend-venv\Scripts\python.exe -m app.commands.staff_access sync-super-admin --database <name> --env-file .env --dry-run`
and then the same command without `--dry-run`. It renames and re-passwords the single
existing Super Admin (or creates one when none exists), never creates a second one, signs
its old sessions out, writes an audit event and prints no secrets. `--database` must name
the database the connection points at (`trialshopy_db` locally, `postgres` on Supabase).
Faculty and administrators are created in the staff portal (Staff accounts) and receive a
one-time temporary password that must be changed at first sign-in; a forgotten staff
password is reset the same way, never by email.

Start the frontend in another terminal with `cd E:\Trialshopy-AI-Mentor\frontend`
and `npm.cmd run dev`. Its API URL must be `http://localhost:8000`.

Prerequisites: Python 3.12+, Node.js 20+, PostgreSQL 15+.

### Backend

```powershell
cd backend
python -m venv ..\backend-venv
..\backend-venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env          # then edit values
..\backend-venv\Scripts\python.exe -m alembic upgrade head
..\backend-venv\Scripts\python.exe -m app.commands.create_super_admin
..\backend-venv\Scripts\python.exe -m app.commands.seed_development   # optional, local dev DB only
..\backend-venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

`seed_development` inserts a small sourced catalog (skills, careers, assessments,
resources). It never creates users, attempts or evidence, and refuses to run unless
the database is a local `trialshopy_dev_db` or `trialshopy_test_db`.

### Frontend

```powershell
cd frontend
npm install
copy .env.example .env.local     # NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
```

## AI Mentor configuration (free, local)

The Mentor runs entirely on your computer through [Ollama](https://ollama.com). It needs **no API
key and no paid service** - hosted AI APIs such as OpenAI are refused by the backend, and there is
no paid fallback. Full guide: `backend/docs/ollama-mentor-setup.md`.

```powershell
winget install Ollama.Ollama
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
```

```ini
# backend/.env (the same values ship in backend/.env.example)
MENTOR_PROVIDER=ollama
MENTOR_BASE_URL=http://localhost:11434
MENTOR_MODEL=qwen2.5:3b              # any model you have pulled; see the guide for 4 GB GPUs
MENTOR_EMBEDDING_MODEL=nomic-embed-text
MENTOR_TIMEOUT=60
MENTOR_NUM_CTX=8192
MENTOR_KEEP_ALIVE=30m
MENTOR_MAX_CONTEXT=8000
```

Leave `MENTOR_PROVIDER` empty to switch the Mentor off. If Ollama is not running, students see
"The AI Mentor is offline…" with recovery steps for the administrator.

Then:

1. Verify the local model (health check, one embedding + two chat calls, no DB writes):
   `..\backend-venv\Scripts\python.exe -m app.commands.check_mentor`
2. Index knowledge: `..\backend-venv\Scripts\python.exe -m app.commands.sync_mentor_knowledge`
   (or *Admin → Mentor documents → Sync catalog to Mentor*) turns active careers and learning
   resources into Mentor documents using catalog facts only. You can also add approved learning
   material in `/admin` → *Mentor documents* and mark it active.
   Documents are chunked and embedded on save. Changing the embedding model requires
   re-saving documents; the readiness panel shows how many are indexed.
3. Students can now ask questions in `/dashboard/ai-tutor`; each answer lists its sources.

## Tests

```powershell
cd backend;  ..\backend-venv\Scripts\python.exe -m pytest -q     # uses trialshopy_test_db only
cd frontend; npm test; npx tsc --noEmit; npm run lint; npm run build
```

Browser tests (Playwright + Edge) run against a disposable schema in `trialshopy_test_db`
with seeded catalog data and test accounts. No provider calls are made, and OTP emails are written
to `frontend/.playwright-outbox.json` instead of being sent:

```powershell
cd backend;  ..\backend-venv\Scripts\python.exe tests/browser_server.py            # API on :8100
cd frontend; $env:NEXT_PUBLIC_API_URL='http://localhost:8100'; npx next build; npx next start --port 3100
cd frontend; npx playwright test
```

Migration round-trip in a disposable schema of the test database:
`..\backend-venv\Scripts\python.exe tests/validate_intelligence_migrations.py`.

## Further documentation

- [27 November verification and unresolved failures](backend/docs/mentor-quality-verification-2026-11-27.md).
- `backend/docs/` — design notes per module (intelligence, assessments, skill gaps,
  career recommendations, learning resources, learning progress, AI Mentor RAG, onboarding).
- `frontend/PHASE10.md`, `frontend/PHASE12.md` — student frontend integration and onboarding.
