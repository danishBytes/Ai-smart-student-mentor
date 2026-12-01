# Deployment Guide

How to set up, configure, migrate, run, back up and operate Trialshopy. **Nothing has been deployed to a server yet**; every step below has been run locally on Windows unless marked otherwise. Production specifics (host, TLS, proxy, backups) must be decided by the operator.

## 1. Requirements

| Component | Version used and tested |
|---|---|
| Python | 3.12.10 (virtualenv `backend-venv`) |
| Node.js | 22.17.0 |
| PostgreSQL | 17 |
| Browser for E2E | Microsoft Edge (Playwright channel `msedge`) |
| LLM (free, local) | Ollama 0.40.x with `qwen2.5:3b` and `nomic-embed-text` on the same machine. No paid API; hosted endpoints are refused |

## 2. Install

```powershell
python -m venv backend-venv
backend-venv\Scripts\python.exe -m pip install -r backend\requirements.txt
# Optional, for correct Devanagari shaping in PDFs (not installed in this environment):
backend-venv\Scripts\python.exe -m pip install uharfbuzz
cd frontend; npm ci
```

## 3. Configuration

Copy `backend/.env.example` to `backend/.env` and `frontend/.env.example` to `frontend/.env.local`. Never commit them.

### Backend (`backend/.env`)

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://user:password@host:5432/dbname`. A process-level `DATABASE_URL` overrides `.env`. |
| `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS` | Token signing and lifetimes. Use a long random secret per environment; rotating it signs everyone out. |
| `FRONTEND_ORIGINS` | Comma-separated CORS origins (exact scheme + host + port). |
| `FRONTEND_PUBLIC_URL` | Base URL embedded in QR share links (must be reachable from students' phones). |
| `GOOGLE_CLIENT_ID` | Google sign-in (optional). |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `CONTACT_TO_EMAIL` | OTP, password reset and contact mail. |
| `MENTOR_PROVIDER` (`ollama`, or empty), `MENTOR_BASE_URL` (localhost only), `MENTOR_MODEL`, `MENTOR_EMBEDDING_MODEL`, `MENTOR_TIMEOUT`, `MENTOR_NUM_CTX`, `MENTOR_KEEP_ALIVE`, `MENTOR_MAX_CONTEXT`, `MENTOR_REQUESTS_PER_MINUTE`, … | AI Mentor on local Ollama (see `backend/docs/ollama-mentor-setup.md`). No API key. Empty provider disables the Mentor safely. |
| `MENTOR_WARMUP` | `enabled` (default) loads both local models in the background at startup and when the status page sees a cold model. `disabled` turns it off. It never raises `MENTOR_TIMEOUT`. |
| `APP_ENV`, `MULTI_TENANT`, `MENTOR_CODE_EXECUTION`, `MENTOR_CODE_MAX_CONCURRENT` | The restricted subprocess is **not a security sandbox**. Execution is always disabled for production, unset/unrecognized environments, or `MULTI_TENANT=true`. An acknowledgement string cannot enable it. Only explicit development/test environments may use restricted execution; `MENTOR_CODE_EXECUTION=disabled` disables it there too. The concurrency cap is per process (default 2). |
| `ACADEMIC_SYNTHETIC_DATA` | `enabled` allows clearly labelled synthetic demo records. Keep **disabled** in production. |
| `REPORT_FONT_DIR` | Folder with `NotoSans-Regular.ttf`, `NotoSans-Bold.ttf`, `NotoSans-Italic.ttf`, `NotoSansDevanagari-Regular.ttf`, `NotoSansDevanagari-Bold.ttf` (SIL Open Font License, from Google Fonts / notofonts). Without it PDFs are Latin-only. |
| `ENABLE_HSTS` | `true` only when the API is reachable exclusively over HTTPS. |

### Frontend (`frontend/.env.local`, read at **build** time)

`NEXT_PUBLIC_API_URL` (backend origin without `/api/v1`, also written into the CSP `connect-src`), `NEXT_PUBLIC_GOOGLE_CLIENT_ID`.

### Secrets management

Local development uses `.env` files (git-ignored). For a server, inject secrets from the platform's secret store as environment variables; restrict file permissions; never log them. The readiness endpoint and admin Mentor status deliberately never echo configuration values.

## 4. Database and migrations

```powershell
cd backend
..\backend-venv\Scripts\python.exe scripts\db_identity.py        # read-only: which DB is at which revision
..\backend-venv\Scripts\python.exe -m alembic upgrade head        # applies to the DB in DATABASE_URL
```

Rules used in this project:
1. Back up first (section 7).
2. Rehearse on a copy: `upgrade head` → `downgrade -1` → `upgrade head` (done on `trialshopy_dev_db` for `a1c5e7d93405` and `b2d6f8e14506`).
3. Review the offline SQL: `alembic upgrade <from>:<to> --sql` (previews in `backend/docs/*-migration-preview.sql`).
4. Apply to the primary database only with explicit approval. **`trialshopy_db` is at `a175e8c36405`; `a1c5e7d93405` and `b2d6f8e14506` are pending approval.**

`trialshopy_test_db` is managed by `Base.metadata.create_all` in `tests/conftest.py` and has no Alembic version table. `create_all` adds new tables but not new columns on existing tables; after model changes either recreate the test database or add the columns (as was done for the portfolio/department columns in this pass).

## 5. Run

Development:
```powershell
cd backend;  ..\backend-venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
cd frontend; npx next dev                     # http://localhost:3000
```

Production-like (not yet run on a server):
```powershell
cd frontend; npx next build; npx next start --port 3000
cd backend;  ..\backend-venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2 --proxy-headers
```
Put both behind a TLS-terminating reverse proxy (nginx, Caddy, IIS/ARR or a cloud load balancer):
- Serve only HTTPS; redirect HTTP; set `ENABLE_HSTS=true` once HTTPS is permanent.
- Add a proxy-level rate limit for `/api/v1/auth/*`, `/api/v1/shared/*` and `/api/v1/kiosk/heartbeat`. The built-in limiter counts per process (ADR 0005); behind several workers it is not a global limit.
- The backend reads the client IP from the connection; enable proxy headers only for a trusted proxy.
- Restrict `/docs` and `/openapi.json` at the proxy if the API schema should not be public.

## 6. Kiosk setup

1. Admin → Kiosks → Register kiosk; copy the one-time token.
2. On the kiosk browser open `https://<frontend>/kiosk#device=<token>` once (stored in that browser's localStorage, removed from the URL).
3. Lock the device into kiosk mode (Edge kiosk mode / Windows Assigned Access / Chrome kiosk), disable password saving and form autofill, allow the microphone for the site only if voice is enabled.
4. Verify the kiosk shows **online** in Admin → Kiosks within a minute.
5. Set the idle timeout under Admin → Institution (30–600 s; default 90 s, plus a 20 s warning).

Hardware checklist: see `KNOWN_LIMITATIONS.md` → "Physical kiosk test checklist" (none of it has been performed).

## 7. Backup and recovery

Backups taken in this project used `pg_dump -Fc` (custom format) into `db-backups/` (git-ignored):
```powershell
& "C:\Program Files\PostgreSQL\17\bin\pg_dump.exe" -Fc -h localhost -U <user> -d trialshopy_db -f db-backups\trialshopy_db-YYYYMMDD-HHMM.dump
```
Restore into a **new** database and verify before switching:
```powershell
& "C:\Program Files\PostgreSQL\17\bin\createdb.exe" -h localhost -U <user> trialshopy_restore_check
& "C:\Program Files\PostgreSQL\17\bin\pg_restore.exe" -h localhost -U <user> -d trialshopy_restore_check db-backups\<file>.dump
```
`backend/tests/rehearse_restored_database.py` contains the restore rehearsal used earlier. Production must add scheduled backups, off-site encrypted copies, retention of backups per institutional policy and a periodically tested restore.

Encryption: in transit via HTTPS/TLS (and `sslmode=require` in `DATABASE_URL` for a remote database); at rest relies on the database host's disk or managed-database encryption. No application-level field encryption is implemented.

## 8. Operations

| Task | How |
|---|---|
| Liveness | `GET /health` |
| Readiness | `GET /health/ready` → 200 `ready` / 503 `not_ready` with checks `database`, `schema` (`current`/`outdated`/`unknown`), `mentor_provider`, `mentor_code_execution` (`restricted`/`disabled`) |
| Kiosk health | Admin → Kiosks (online / degraded / stale / offline / never seen) |
| Mentor readiness | Admin → Mentor documents → "AI Mentor readiness"; CLI `python -m app.commands.check_mentor` |
| Knowledge sync | Admin → Mentor documents → Sync, or `python -m app.commands.sync_mentor_knowledge` |
| Retention cleanup | `python -m app.commands.retention_cleanup` (dry run), `--apply` to delete expired share links (>30 days), expired credentials (>7 days) and the Mentor rate ledger (>1 day). Refuses `trialshopy_db` without `--allow-primary`. Schedule daily once approved. |
| Audit review | Admin → Audit log (filter by action prefix) |
| Super administrator | `python -m app.commands.create_super_admin` |

## 9. Verification commands

See `TESTING_GUIDE.md`. Summary: `pytest -q` (backend, test DB), `npm test`, `npx tsc --noEmit`, `npx eslint src e2e`, `npx next build`, `npx playwright test` (with `tests/browser_server.py` and `next start --port 3100`).


## 10. Production migration runbook for `trialshopy_db` (requires explicit approval — not executed)

`trialshopy_db` is at `a175e8c36405`. Two additive revisions are pending: `a1c5e7d93405` (academic records, consent, audit events, share links, referrals, faculty role) and `b2d6f8e14506` (enrolments, institution settings, departments, faculty departments, kiosk devices, portfolio columns, referral department). Both were rehearsed upgrade → downgrade → upgrade on `trialshopy_dev_db`. No revision in this pass changed the schema.

1. **Freeze writes.** Stop the backend (or put the proxy in maintenance mode) so no request writes during the migration.
2. **Back up** (section 7) and record the file name and size. Restore the dump into `trialshopy_restore_check` and run `scripts/db_identity.py` against it to prove the backup is usable.
3. **Preview** the exact SQL and read it:
   ```powershell
   cd backend
   ..\backend-venv\Scripts\python.exe -m alembic upgrade a175e8c36405:b2d6f8e14506 --sql > ..\db-backups\preview-YYYYMMDD.sql
   ```
   Compare it with `backend/docs/campus-mentor-migration-preview.sql` and `backend/docs/campus-completion-migration-preview.sql`. Expect only `CREATE TABLE`, `CREATE INDEX`, `ALTER TABLE … ADD COLUMN` (nullable or with defaults), role inserts and the version update — no `DROP` and no data rewrite.
4. **Apply** (only after approval): `..\backend-venv\Scripts\python.exe -m alembic upgrade head` with `DATABASE_URL` pointing at `trialshopy_db`.
5. **Verify:**
   - `scripts/db_identity.py` shows `b2d6f8e14506` for `trialshopy_db`.
   - `GET /health/ready` returns `ready` with `schema: current`.
   - Sign in as a student, open Academic overview (expect the consent prompt), Roadmap and Human support; sign in as an administrator and open Audit log, Institution and Kiosks.
   - Row counts of pre-existing tables (`users`, `student_profiles`, assessments, roadmaps) are unchanged.
6. **Roll back** if verification fails: `alembic downgrade a175e8c36405` (drops only the new tables/columns, which hold no pre-existing data), or restore the step-2 backup into a new database and switch `DATABASE_URL` to it.

## 11. Logging and monitoring

- **Logs.** The backend logs through Python `logging` under uvicorn (stdout/stderr). Mentor answers log intent, source counts, removed citations/sentences and timings — never the question, the answer, tokens or academic values. Run the service under a supervisor (systemd, NSSM, a container runtime) that ships stdout to central storage with a retention period agreed with the institution.
- **Do not enable request-body logging** at the proxy: login, academic import and Mentor requests contain personal data, and share-link tokens arrive in POST bodies.
- **Probes.** Liveness `GET /health` (also answers `HEAD`); readiness `GET /health/ready` (503 when the database is unreachable or the schema is not at head). Point the load balancer at readiness and alert after two consecutive failures.
- **What to alert on:** readiness failures; 5xx rate above 1 % over 5 minutes; Mentor 502/504 rate (model engine down or too slow) and 503 `model_loading` rate (cold starts — the warm-up is not keeping the model resident; check `MENTOR_KEEP_ALIVE` and GPU memory); kiosks in `stale`/`offline` (Admin → Kiosks; there is no automatic alert yet); disk usage of the database host; failed scheduled backups.
- **Audit log** (Admin → Audit log) is the record of access to student data; review it periodically and export it before any retention cleanup once a policy exists.

## 12. Production security checklist

| # | Check |
|---|---|
| 1 | `APP_ENV=production`, `DEBUG=False`, a long random `JWT_SECRET_KEY` from a secret store (never in the repository) |
| 2 | HTTPS only at the proxy; HTTP redirected; `ENABLE_HSTS=true` once HTTPS is permanent; `sslmode=require` for a remote database |
| 3 | `FRONTEND_ORIGINS` and `FRONTEND_PUBLIC_URL` set to the real HTTPS origin only |
| 4 | `ACADEMIC_SYNTHETIC_DATA=disabled` |
| 5 | Proxy-level rate limits on `/api/v1/auth/*`, `/api/v1/shared/*`, `/api/v1/kiosk/heartbeat` (built-in limits are per process) |
| 6 | `/docs` and `/openapi.json` restricted if the schema should not be public |
| 7 | Database user for the app has rights on its own database only; no superuser |
| 8 | Scheduled, encrypted, off-site backups with a tested restore (section 7) |
| 9 | `pip-audit -r backend/requirements.txt` and `npm audit --omit=dev` clean or risks accepted in writing |
| 10 | Mentor provider keys only in server environment; the frontend bundle contains no secrets (`NEXT_PUBLIC_*` values are public) |
| 11 | Kiosk browsers locked down (section 6) and registered with a device token |
| 12 | Privacy notice, consent wording and retention policy approved by the institution (`SECURITY_AND_PRIVACY.md` §11) |
| 13 | `/health/ready` shows `mentor_code_execution: disabled` unless the deployment is trusted single-tenant and the operator has set the acknowledgement on purpose |

## 13. Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `/health/ready` reports `schema: outdated` | Code is newer than the database. Follow section 10 (with approval) or deploy the matching code version. |
| Mentor returns 503 "not configured" | `MENTOR_PROVIDER` unset or incomplete; run `python -m app.commands.check_mentor`. |
| Mentor returns 503 "still loading (cold start)" with `Retry-After: 60` | The chat model was not resident when the turn began (cold load on a 4 GB GPU takes 40 s–2 min). The backend is already loading it in the background; retry after a minute. If it recurs, keep `MENTOR_WARMUP=enabled`, raise `MENTOR_KEEP_ALIVE`, and check GPU memory. Do not raise `MENTOR_TIMEOUT` to hide it, and do not switch to a paid/hosted provider (₹0 budget). |
| Mentor returns 504 on a warm model | Generation itself exceeded `MENTOR_TIMEOUT` (60 s). Ask a smaller question; review `MENTOR_MAX_TOKENS` / hardware. This is a real latency failure. |
| Mentor answers never cite sources | No indexed documents: Admin → Mentor documents → Sync catalog; check "AI Mentor readiness". |
| QR links open the wrong host | `FRONTEND_PUBLIC_URL` is not the public HTTPS origin. Existing links cannot be fixed; students create new ones. |
| Shared link says "invalid, expired or revoked" | Expected after expiry/revocation. Only the student can create a new link. |
| Hindi text in PDFs shows boxes or `?` | `REPORT_FONT_DIR` unset or missing Noto fonts; install `uharfbuzz` for correct shaping (section 14). |
| Kiosk shows `never seen` | The device token was not opened on that browser, or the heartbeat is blocked by a proxy/firewall. |
| CORS errors in the browser console | The frontend origin is missing from `FRONTEND_ORIGINS`. |
| Students locked out after many attempts | Login throttling (per process); wait for the window to pass. Behind several workers the limit applies per worker. |
| Faculty member sees an empty queue | No department assigned: Admin → Institution → faculty access. |

## 14. External dependencies that need approval or hardware

| Item | Steps | Status here |
|---|---|---|
| Noto fonts for Hindi PDFs | Download Noto Sans and Noto Sans Devanagari (SIL Open Font License) from the official Google Fonts / Noto release; put `NotoSans-Regular.ttf`, `NotoSans-Bold.ttf`, `NotoSans-Italic.ttf`, `NotoSansDevanagari-Regular.ttf`, `NotoSansDevanagari-Bold.ttf` in one folder; set `REPORT_FONT_DIR` to it. Verify by downloading a progress report containing Hindi text and checking conjuncts (e.g. "क्ष", "त्र") render joined. | NOT DONE (download needs approval) |
| `uharfbuzz` | `..\backend-venv\Scripts\python.exe -m pip install uharfbuzz` and add it to `requirements.txt`; fpdf2 uses it automatically for text shaping. | NOT DONE (install needs approval) |
| `pip-audit` | `pip install pip-audit`; `pip-audit -r backend/requirements.txt`; record the result in `SECURITY_AND_PRIVACY.md` §12. | NOT DONE (install needs approval) |
| Real microphone (EN/HI) | See `TESTING_GUIDE.md` §5. | NOT PERFORMED |
| Real phone QR scan | See `TESTING_GUIDE.md` §5. | NOT PERFORMED |
| Kiosk hardware | `KNOWN_LIMITATIONS.md` → physical kiosk checklist. | NOT PERFORMED |
| Screen reader / keyboard pass | See `TESTING_GUIDE.md` §5. | NOT PERFORMED |
| SIS/LMS/ERP, SSO / ID card | Implement an `AcademicAdapter` for the institution's API (see `academic_service`), map students by institutional email, schedule imports; SSO via the institution's OIDC/SAML provider in front of `/auth`. Needs institutional API access and a data-sharing agreement. | BLOCKED (external) |
| Hosting, HTTPS, backups, monitoring | Sections 5, 7, 11, 12. | NOT STARTED (no hosting decision) |
