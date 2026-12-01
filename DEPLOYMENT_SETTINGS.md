# Deployment settings: Vercel + Render + Supabase + Brevo SMTP + free-tier cloud AI

Prepared 2026-12-01, updated the same day for Brevo, cloud AI and persistent uploads. Every service stays on a free plan: Vercel Hobby, Render Free, Supabase Free (database + Storage),
Brevo Free (300 emails/day), Cloudflare Workers AI free plan (+ optional Groq free tier). Local development keeps Ollama
(`qwen2.5:3b` + `nomic-embed-text`). See `DEPLOYMENT_GUIDE.md` for general operations.

**Never upgrade to Workers Paid or add a billing method** to the Cloudflare or Groq account. Without one they cannot charge;
when a free quota runs out the Mentor answers "free usage limit reached, try again in a minute".

Placeholders: `<RENDER_URL>` = `https://<service-name>.onrender.com`, `<VERCEL_URL>` = `https://<project>.vercel.app`
(no trailing slash on either).

## 0. Order of setup

1. Supabase project → copy the Session pooler connection string.
2. Migrate + seed the empty Supabase database from this computer (section 2). Creates **no** student data.
3. Render web service (section 3), with `FRONTEND_ORIGINS` temporarily set to `http://localhost:3000`.
4. Vercel project (section 4), with `NEXT_PUBLIC_API_URL=<RENDER_URL>`.
5. Set Render `FRONTEND_ORIGINS` and `FRONTEND_PUBLIC_URL` to `<VERCEL_URL>` → Render redeploys.
6. Supabase Storage bucket (section 8) and the cloud AI key + knowledge index (section 7).
7. Verify (section 6), then add the uptime monitor (section 9).

## 1. Supabase (fresh project, no real student data)

| Setting | Value |
|---|---|
| Plan | Free (the project pauses after about 7 days without activity; resume it from the dashboard) |
| Region | **Southeast Asia (Singapore)**, the same region as the Render service |
| Database password | Use the 32+ character password generator. Store it in a password manager. Avoid `@ : / ? #` or URL-encode them |
| Security / connections | **"Only connection string"**: turn **off** the Data API. The app never uses PostgREST, and Alembic creates tables in `public` without RLS. Leaving the Data API on would expose them to anyone holding the project's anon key. If the Data API was already enabled, disable it under Project Settings → Data API |
| Extensions | None needed (embeddings are stored as JSON, not pgvector) |
| Connection to use | **Connect → Session pooler** (port **5432**, IPv4). Do not use the Direct connection (IPv6-only without the paid IPv4 add-on; Render cannot reach it) or the Transaction pooler on 6543 (psycopg prepared statements) |

`DATABASE_URL` format (change `postgresql://` to `postgresql+psycopg://` and add `sslmode`):

```
postgresql+psycopg://postgres.<PROJECT_REF>:<DB_PASSWORD>@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres?sslmode=require
```

Copy the host name exactly as the Supabase "Connect" dialog shows it (the `aws-0`/`aws-1` prefix varies).

## 2. Initialise the database (run locally; approval required before running)

Rehearsed on 2026-12-01 against a brand-new empty local database (`trialshopy_deploy_rehearsal`): migration
empty → `d4f901b36708` exit 0; catalog = 15 skills, 53 resources, 17 assessments (113 questions), 7 careers; 0 users.

```powershell
cd E:\Trialshopy-AI-Mentor\backend
$env:DATABASE_URL = "<Supabase session-pooler URL from section 1>"
..\backend-venv\Scripts\python.exe scripts\db_identity.py                                  # read-only check
..\backend-venv\Scripts\python.exe -m alembic upgrade head                                 # expect d4f901b36708
..\backend-venv\Scripts\python.exe -m app.commands.seed_catalog --database postgres --dry-run
..\backend-venv\Scripts\python.exe -m app.commands.seed_catalog --database postgres        # catalog only, no people
..\backend-venv\Scripts\python.exe -m app.commands.create_super_admin                      # interactive; first staff account
Remove-Item Env:DATABASE_URL
```

Do **not** run `seed_development` (it refuses non-local databases anyway), and do not enable `ACADEMIC_SYNTHETIC_DATA`.
Render Free has no shell or pre-deploy command, so future migrations also run this way, from this computer.

## 3. Render (backend API)

| Setting | Value |
|---|---|
| Type | Web Service → connect the GitHub repo, branch `main` |
| Region | **Singapore** |
| Root Directory | `backend` |
| Runtime | Python 3 |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --proxy-headers --forwarded-allow-ips="*"` |
| Health Check Path | `/health/ready` (returns 503 if the database is unreachable or the schema is not at head) |
| Auto-Deploy | **Off** until the first deployment has been verified |
| Instance type | **Free**. Render Free blocks outbound SMTP on 25/465/587 but **not 2525**, which Brevo supports |

`--proxy-headers --forwarded-allow-ips="*"` is **required**: login/OTP throttling keys on the client IP. Without the
flag, every student shares Render's proxy IP and a few failed logins would lock everybody out.

Environment variables (Render → Environment). Do not set any variable that is not listed here.

| Key | Value |
|---|---|
| `PYTHON_VERSION` | `3.12.10` (the tested version) |
| `APP_ENV` | `production` |
| `DEBUG` | `False` |
| `DATABASE_URL` | Supabase session-pooler URL (section 1) |
| `JWT_SECRET_KEY` | 64+ random characters, e.g. `python -c "import secrets; print(secrets.token_urlsafe(64))"`. New value, not the local one |
| `JWT_ALGORITHM` | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` |
| `FRONTEND_ORIGINS` | `<VERCEL_URL>` (exact; add a custom domain comma-separated later) |
| `FRONTEND_PUBLIC_URL` | `<VERCEL_URL>` |
| `MENTOR_PROVIDER` | `cloud` (section 7) |
| `MENTOR_BASE_URL` | `https://api.cloudflare.com/client/v4/accounts/<CLOUDFLARE_ACCOUNT_ID>/ai/v1` |
| `MENTOR_API_KEY` | Cloudflare API token with Workers AI permission (section 7) |
| `MENTOR_MODEL` | `@cf/google/gemma-4-26b-a4b-it` |
| `MENTOR_EMBEDDING_MODEL` | `@cf/baai/bge-m3` (multilingual: English, Hindi, Hinglish) |
| `MENTOR_THINKING` | `disabled` (**required** for gemma-4: otherwise its hidden reasoning uses up `max_tokens`, answers come back empty and each turn costs ~6x more neurons) |
| `MENTOR_FALLBACK_BASE_URL` | Optional: `https://api.groq.com/openai/v1` (used for chat when Cloudflare is rate-limited/down) |
| `MENTOR_FALLBACK_API_KEY` | Optional: Groq API key |
| `MENTOR_FALLBACK_MODEL` | Optional: `llama-3.1-8b-instant` |
| `MENTOR_WARMUP` | `disabled` |
| `MENTOR_MIN_SIMILARITY` | `0.45` (bge-m3, section 7) |
| `MENTOR_STRONG_SIMILARITY` | `0.68` (bge-m3, section 7) |
| `ACADEMIC_STORAGE` | `supabase` (section 8) |
| `SUPABASE_URL` | `https://<PROJECT_REF>.supabase.co` |
| `SUPABASE_SERVICE_KEY` | Supabase **secret** key (`sb_secret_...`) or legacy `service_role` key. Backend only |
| `SUPABASE_STORAGE_BUCKET` | `academic-documents` |
| `MENTOR_CODE_EXECUTION` | `disabled` |
| `MULTI_TENANT` | `true` |
| `ACADEMIC_SYNTHETIC_DATA` | `disabled` |
| `ENABLE_HSTS` | `true` (Render serves HTTPS only) |
| `ENABLE_API_DOCS` | leave unset: with `APP_ENV=production` the API hides `/docs`, `/redoc`, `/openapi.json` (404) unless `true` |
| `GOOGLE_CLIENT_ID` | Optional: same value as the frontend `NEXT_PUBLIC_GOOGLE_CLIENT_ID` |
| `SMTP_HOST` | `smtp-relay.brevo.com` |
| `SMTP_PORT` | `2525` (STARTTLS) |
| `SMTP_USERNAME` | the Brevo **SMTP login** `xxxxxxx@smtp-brevo.com` (Brevo → SMTP & API → SMTP). Not your account email |
| `SMTP_PASSWORD` | a Brevo **SMTP key** starting `xsmtpsib-` (not an API key `xkeysib-`) |
| `SMTP_FROM_EMAIL` | a sender address verified in Brevo → Senders |
| `CONTACT_TO_EMAIL` | the inbox that should receive contact-form messages |
| `REPORT_FONT_DIR` | *(leave unset)*: PDFs are Latin-only until Noto fonts are approved |

Render Free limits: the service sleeps after 15 minutes idle (first request takes about a minute), 512 MB RAM, and the
filesystem is ephemeral. Student documents therefore go to Supabase Storage (`ACADEMIC_STORAGE=supabase`), never to
the Render disk.

## 4. Vercel (frontend)

| Setting | Value |
|---|---|
| Import | the same GitHub repo |
| Root Directory | `frontend` |
| Framework Preset | Next.js (16.4.6 detected) |
| Install / Build / Output | defaults (`npm install`/`npm ci`, `next build`, `.next`) |
| Node.js Version | **22.x** (tested on 22.17.0) |
| Functions region | `sin1` (Singapore) |

Environment variables (Production and Preview). They are compiled into the bundle at **build** time, so redeploy after
any change:

| Key | Value |
|---|---|
| `NEXT_PUBLIC_API_URL` | `<RENDER_URL>`: backend origin only, **no** `/api/v1`, no trailing slash (it is also written into the CSP `connect-src`; a wrong value makes every API call fail) |
| `NEXT_PUBLIC_GOOGLE_CLIENT_ID` | Optional; public value |

Do not set `NEXT_DIST_DIR` or `NEXT_TSCONFIG_PATH` (local verification only).

Google sign-in (optional): in Google Cloud Console → OAuth client → Authorized JavaScript origins, add `<VERCEL_URL>`.

## 5. Brevo SMTP (sign-up OTP, password reset, contact form)

The local `backend/.env` Brevo credentials were verified on 2026-12-01: `smtp-relay.brevo.com:2525`, STARTTLS,
`235 Authentication succeeded`. They are the right kind (SMTP login `...@smtp-brevo.com` + SMTP key `xsmtpsib-...`).
The earlier 535 on Render therefore came from the values as entered on Render or from a Brevo-side restriction, not from
the account. Fixes:

1. In Render, re-enter `SMTP_USERNAME` and `SMTP_PASSWORD` by copying from Brevo → **SMTP & API → SMTP** (login +
   a freshly generated SMTP key). The backend now strips stray spaces, newlines and quotes, but a wrong *kind* of value
   (account email, API key `xkeysib-`, relay host as username) still fails.
2. Brevo → **Security → Authorized IPs**: turn the restriction **off** (Render's outbound IPs are shared and change).
3. Brevo → **Senders**: `SMTP_FROM_EMAIL` must be a verified sender. A `@gmail.com` sender works but may land in spam
   (Gmail's DMARC); a domain you own with Brevo DKIM is better later.
4. After deploying, the Render log shows one line at startup: `SMTP configured: host=smtp-relay.brevo.com port=2525`,
   or `SMTP configuration problem ...` naming the likely cause (no secrets are logged). A failed send logs
   `SMTP authentication failed ... code=535; likely cause: ...`. `/health/ready` reports `"email": "configured"`.

Brevo Free: 300 emails/day.

## 6. Verification after deploying

1. `GET <RENDER_URL>/health` → 200; `GET <RENDER_URL>/health/ready` → `"status":"ready"` with `database: ok`,
   `schema: current`, `mentor_provider: configured`, `mentor_code_execution: disabled`, `email: configured`,
   `document_storage: supabase`.
2. Open `<VERCEL_URL>`: browser console has no CORS or CSP errors.
3. Staff: `<VERCEL_URL>/staff/login` with the super-admin from section 2.
4. Student: register with a test address you own → OTP email arrives → verify → login. Then "Forgot password" → reset
   OTP arrives → new password works.
5. Contact form: submit → message arrives at `CONTACT_TO_EMAIL` and appears in the staff contact list.
6. Google sign-in on `<VERCEL_URL>/login` (needs the Authorized JavaScript origin from section 4).
7. Mentor: ask a question → answer with sources. College learner: upload a small PDF → reload → download works; it is
   listed in Supabase → Storage → `academic-documents`.
8. Optional: restrict `/docs` and `/openapi.json` (they are public by default).

The same external checks can be run from this computer with the production values loaded in the shell:

```powershell
cd E:\Trialshopy-AI-Mentor\backend
..\backend-venv\Scripts\python.exe -m app.commands.check_services --send-to <an inbox you own>
```

## 7. Free-tier cloud AI for the Mentor (24/7, no local PC)

Render Free (512 MB) cannot run Ollama, so production uses `MENTOR_PROVIDER=cloud`: the OpenAI-compatible endpoint of a
provider with a no-card free tier. Only Google AI Studio, Groq and Cloudflare Workers AI hosts are accepted; paid APIs
(OpenAI, Anthropic, OpenRouter, ...) are refused in code. Local development is unchanged (Ollama).

**Why Cloudflare Workers AI, not Gemini (checked 2026-12-01).** Google's Gemini API terms forbid use in a service
"directed towards or is likely to be accessed by individuals under the age of 18", which rules it out for school
students (the code would block every learner who has not confirmed 18+). Cloudflare's Workers AI terms have no age
clause, Cloudflare "does not use any Customer Content to train generative AI tools", and on the Workers Free plan
requests past the daily allocation (10,000 neurons, reset 00:00 UTC = 05:30 IST) "fail with an error" instead of being
billed. Groq may be added as a chat fallback (its agreement puts compliance for under-18 users on us) but has no
embeddings.

1. <https://dash.cloudflare.com> → sign up (no card) → **AI → Workers AI → Use REST API**: copy the **Account ID** and
   **Create a Workers AI API Token**. Do not upgrade to Workers Paid.
2. Optional fallback for chat: <https://console.groq.com/keys> → create a key (free plan, no card).
3. Budget: gemma-4-26b-a4b costs about 9,091 input / 27,273 output neurons per million tokens and bge-m3 about 1,075.
   Measured 2026-12-01 with `MENTOR_THINKING=disabled`: a 767-token prompt + 70-token answer = ~9 neurons; a full Mentor
   turn (larger context, longer answer, possible quality rewrite) is roughly 15-40 neurons, i.e. about 250-600 Mentor
   turns per day for free. With thinking left on, the same short answer used 300+ tokens (8.4 neurons) and returned
   no text. When the allocation is used up the Mentor says "free usage limit reached" until 05:30 IST.
4. Build the production knowledge index **once**, from this computer, with the cloud embedding model (the index is
   tied to the embedding model; the local nomic index cannot be reused):

```powershell
cd E:\Trialshopy-AI-Mentor\backend
$env:DATABASE_URL = "<Supabase session-pooler URL>"
$env:MENTOR_PROVIDER = "cloud"
$env:MENTOR_BASE_URL = "https://api.cloudflare.com/client/v4/accounts/<ACCOUNT_ID>/ai/v1"
$env:MENTOR_API_KEY = "<Cloudflare Workers AI token>"
$env:MENTOR_MODEL = "@cf/google/gemma-4-26b-a4b-it"
$env:MENTOR_EMBEDDING_MODEL = "@cf/baai/bge-m3"
$env:MENTOR_THINKING = "disabled"
..\backend-venv\Scripts\python.exe -m app.commands.check_services --only mentor
..\backend-venv\Scripts\python.exe -m app.commands.sync_mentor_knowledge --dry-run
..\backend-venv\Scripts\python.exe -m app.commands.sync_mentor_knowledge
Remove-Item Env:DATABASE_URL, Env:MENTOR_*
```

Privacy: the Mentor prompt contains the student's question, recent conversation and a summary of their learning
record (never name, email, phone or documents). Cloudflare does not train on it; the Mentor screen names the vendor.

Retrieval thresholds for bge-m3 (measured 2026-12-01 on the 70-document production catalog): correct documents scored
0.47-0.77 (the Hinglish "Data analyst banne ke liye kya seekhna chahiye?" scored 0.473), off-topic questions at most
0.41. With the nomic defaults (0.5 / 0.75) the Hinglish career question retrieved nothing; production uses
`MENTOR_MIN_SIMILARITY=0.45` and `MENTOR_STRONG_SIMILARITY=0.68`, which kept every relevant match and admitted no
off-topic document.

## 8. Persistent student documents (Supabase Storage, free 1 GB)

1. Supabase → **Storage → New bucket** → name `academic-documents`, **Public: off**, file size limit 5 MB, allowed
   MIME types `application/pdf, image/png, image/jpeg`.
2. Supabase → Project Settings → **API Keys** → copy the **secret** key (`sb_secret_...`; or the legacy
   `service_role` key) into Render `SUPABASE_SERVICE_KEY`. Never put it in Vercel or the frontend.
3. Files are only ever served through the API (permission check + SHA-256 integrity check), never by public URL.
   Do not add Storage RLS policies for `anon`/`authenticated`: the backend key bypasses RLS, and nobody else needs access.

## 9. Keeping it awake (24/7 on free plans)

Render Free sleeps after 15 idle minutes and Supabase Free pauses a project after about 7 idle days. A free uptime
monitor (for example UptimeRobot, 5-minute HTTP check) on `<RENDER_URL>/health/ready` keeps both awake. One always-on
service fits inside Render's 750 free instance-hours per month.

## Rehearsal evidence (local, 2026-12-01)

The API ran in production mode (`APP_ENV=production`, Mentor empty, warm-up and execution disabled) against the fresh
rehearsal database. Results: `/health` 200; `/health/ready` = ready / schema current / mentor not_configured /
execution disabled; CORS preflight allowed only the configured origin; unauthenticated Mentor status 401; startup log
showed no Ollama contact. The rehearsal database was dropped afterwards.

`scripts/check_production_config.py` with deployment values: every check passes except `local_ollama`. That failure is
expected, because the checker assumes an Ollama-enabled host and this deployment disables the Mentor on purpose.

## Pre-deployment verification (2026-12-01, current working tree incl. unstaged changes)

| Check | Result |
|---|---|
| Backend `pytest` | 1,149 passed, exit 0 |
| Frontend unit / `tsc` / ESLint / production build | 48 passed / exit 0 / exit 0 / exit 0 |
| Playwright full suite (isolated :3300/:8300) | 32 passed, 3 failed. All 3 were in `campus.spec.cjs`, caused by its hard-coded `http://localhost:3100` QR URL (lines 46, 57) pointing at an older server. Rerun with only that port changed: campus 6/6 passed |
| Playwright live Mentor (real local model) | 4/4 passed |
| Local real-model eval | 34/35. Failing case: Hinglish "explain more simply" repeated the previous answer. Only `localhost` contacted |
| Live eval (`--suite all --repeat 2`) | 56/56; p50 10.9 s, max 27.7 s |
| Academic eval (`--repeat 2`) | 38/38; p50 13.7 s, max 41.5 s |
| `npm audit --omit=dev` | 0 vulnerabilities |
| `pip check` | no broken requirements; fpdf2 2.8.8 installed (fixes the two 2.8.3 advisories) |

Reports: `backend/docs/evaluations/deploy-2026-12-01/` (git-ignored).
