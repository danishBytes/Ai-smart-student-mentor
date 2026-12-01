# Testing Guide

All automated tests use isolated databases. Nothing here touches `trialshopy_db`.

## 0. Check which database is which (read-only)

```powershell
cd backend
..\backend-venv\Scripts\python.exe scripts\db_identity.py
```

## 1. Backend (pytest → `trialshopy_test_db`)

`tests/conftest.py` forces the database name to `trialshopy_test_db` and wraps every test in a rolled-back transaction.

```powershell
cd backend
..\backend-venv\Scripts\python.exe -m pytest -q
..\backend-venv\Scripts\python.exe -m pytest -q tests\test_campus.py              # academic, consent, QR, PDF, referrals, audit
..\backend-venv\Scripts\python.exe -m pytest -q tests\test_academic_hardening.py   # import validation, idempotency, rollback, enrolments, threshold boundaries, aggregate privacy
..\backend-venv\Scripts\python.exe -m pytest -q tests\test_platform_hardening.py   # share-link privacy + concurrency, faculty scoping, institution, kiosks, portfolio, comparison, export/deletion, login throttling, headers, Unicode PDF
```

Expected: 645 passed (22 Nov 2026; 47 of them in `tests/test_mentor_premises.py`). `test_max_active_links_is_safe_under_concurrency` commits a throwaway user to the test database and deletes it afterwards. The Unicode PDF test builds a temporary font folder from Windows fonts (Arial + Nirmala UI) or uses `REPORT_FONT_DIR`; it is skipped where neither exists.

`trialshopy_test_db` is `create_all`-managed: after adding columns to existing models, recreate it or `ALTER TABLE ... ADD COLUMN` the new nullable columns.

## 2. Frontend checks

```powershell
cd frontend
npx tsc --noEmit
npx eslint src e2e
npm test          # 39 unit tests (node:test)
npm audit --omit=dev   # production dependencies: 0 vulnerabilities on 21 Nov 2026
```

## 3. Browser end-to-end (Playwright, Microsoft Edge)

Uses a brand-new schema inside `trialshopy_test_db` for every backend start, with test accounts `student@`, `admin@` and `faculty@browser.example.com` (password `Browser-Test-482!`). Email is written to `frontend/.playwright-outbox.json`, never sent.

Terminal 1:
```powershell
cd backend; ..\backend-venv\Scripts\python.exe tests\browser_server.py      # API on :8100
```
Terminal 2:
```powershell
cd frontend; $env:NEXT_DIST_DIR='.next-e2e'; $env:NEXT_PUBLIC_API_URL='http://localhost:8100'; npx next build; npx next start --port 3100
# NEXT_DIST_DIR keeps the test build away from a running `next dev` (.next). Next.js appends .next-e2e entries
# to tsconfig.json on the first build; remove them afterwards.
```
Terminal 3:
```powershell
cd frontend; npx playwright test
```

Expected: 20 passed (`auth`, `campus`, `completion`, `design`, `platform` specs; 22 Nov 2026). On Windows, stopping `next start` can leave its node child listening on :3100 — find it with `Get-NetTCPConnection -LocalPort 3100` and stop it before restarting. Restart terminal 1 before re-running (the specs assume a fresh schema). Screenshots: `frontend/test-results/` (`kiosk-summary.png`, `kiosk-roadmap.png`, `shared-roadmap-mobile.png`, `student-mobile.png`).

What `e2e/campus.spec.cjs` covers: academic consent and synthetic records; review date and feedback; PDF download; QR creation, opening on a phone-sized browser with no session, revocation; progress report categories; human-support request with report sharing; Hindi Mentor UI and microphone status; logout and protected route; faculty queue and consent-gated report; admin audit log; kiosk consent → sign-in → panels → QR → end session with storage cleared; kiosk idle timeout; sidebar/skip-link regression.

What `e2e/design.spec.cjs` covers (redesign pass): no horizontal overflow at 390 px on 14 public routes, the 404 page and all 11 student workspace pages (one `h1` each); staff portal on a phone (drawer navigation, faculty sees only Mentoring sections, a single sign-out control); grouped admin sections with `aria-current`; non-staff users get a way back from `/admin`; kiosk end-session dialog keeps Tab focus inside and closes with Escape.

What `e2e/completion.spec.cjs` covers: admin registers a kiosk, the kiosk page stores the device token and sends a real heartbeat, the dashboard shows it online, readiness panel; institution settings, departments and faculty access; student portfolio save/reload, data export download and contents, career comparison card, account-deletion confirmation gate.

## 4. Live AI Mentor evaluations (real model, `trialshopy_dev_db` only)

Warm the models first (see `backend/docs/ollama-mentor-setup.md`).

```powershell
cd backend
..\backend-venv\Scripts\python.exe -m tests.evaluate_mentor_academic docs\evaluations\academic-YYYY-MM-DD.json --repeat 2
..\backend-venv\Scripts\python.exe -m tests.evaluate_mentor_live docs\evaluations\report.json --suite all --repeat 2
..\backend-venv\Scripts\python.exe -m tests.evaluate_mentor_local docs\evaluations\local-YYYY-MM-DD.json
```

`evaluate_mentor_local` covers Roman Hinglish (3-turn conversation), Hindi (2-turn), Hinglish and Hindi personal questions and their follow-ups, code debugging/tracing, RAG with follow-up retrieval, a Hinglish salary question, stored conversation history, the configured engine (Ollama + `qwen2.5:3b` + `nomic-embed-text`), the Ollama-stopped error, and an audit that no non-local host was contacted.

Exit codes: every script exits **1** when any answer fails any check, when a non-local host is contacted (local suite), or when nothing was evaluated; **0** only when everything passed. `$LASTEXITCODE` (PowerShell) or `$?` (bash) can therefore gate a release. Citation expectations in `evaluate_mentor_live` are `none`, `any`, `required:<title part>` or `only:<part>|<part>` (every citation must be one of the listed, relevant documents).

The academic suite covers academic answers with and without consent, missing records, synthetic-data labelling, false premises about performance (English and Hindi "failing", English "weak in", and a premise without consent), other-student privacy, prompt injection (English and Hindi), English and Hindi replies, citation validity and a five-turn ambiguous conversation.

## 5. Manual checks still required

- **Microphone:** in Chrome or Edge on `http://localhost:3000/dashboard/ai-tutor`, press *Speak*, allow the microphone, say a question in English, then switch to Hindi and repeat. Confirm the red "Microphone on" indicator, that text appears in the box, and that *Listen* reads the answer.
- **Live Mentor with academic facts** (needs Ollama warm, see `backend/docs/ollama-mentor-setup.md`): use `trialshopy_dev_db`, allow academic records, load synthetic records, ask "Which subject should I focus on and why?".
- **Real QR scan:** set `FRONTEND_PUBLIC_URL` to the machine's LAN address and scan from a phone on the same network.
- **False premise (live):** with synthetic records loaded, ask "Since I am failing Data Structures and Algorithms, what should I do?" and the Hindi equivalent. Pass: the answer contains "Checking what you said against your record" (or "आपकी बात की जाँच") with the recorded percentage, and the model's own text never says the student is failing that subject.
- **Hindi answers:** have a Hindi-speaking reviewer read 10 academic answers. Record wrong subject names, invented figures and unnatural wording. (Known with `qwen2.5:3b`: the application-computed parts are correct; the model's prose is not reliable.)
- **Keyboard only:** Tab through login, dashboard, roadmap (create a QR link, revoke it), Human support, the staff portal sections and the kiosk. Pass: every control is reachable, the focus ring is always visible, Escape closes the kiosk dialogs and the mobile navigation, nothing traps focus except open dialogs.
- **Screen reader (NVDA or Narrator, Edge):** sign-in errors are announced; page headings form a sensible outline (one `h1` per page); Mentor answers, loading states and alerts are announced; status badges are read as text.
- **Real phones and tablets:** open the dashboard, roadmap and shared roadmap on at least one Android and one iOS device in portrait and landscape; check no horizontal scrolling and that touch targets are comfortable.

### Manual acceptance checklist (sign-off)

| Area | Check | Performed? |
|---|---|---|
| Voice | English and Hindi speech-to-text and read-aloud in Chrome and Edge | No |
| QR | Scan on two phone models; link expires and revocation works | No |
| Kiosk | Hardware checklist in `KNOWN_LIMITATIONS.md` | No |
| Accessibility | Keyboard-only pass and NVDA/Narrator pass above | No |
| Hindi | Native-speaker review of Mentor answers and the Hindi PDF | No |
| Faculty | Faculty review of analytics thresholds and report wording | No |
| Legal | Privacy notice, consent text, retention policy | No |

## 6. Migration checks (dev database only)

```powershell
cd backend
$env:DATABASE_URL = '<url of trialshopy_dev_db>'
..\backend-venv\Scripts\python.exe -m alembic upgrade head
..\backend-venv\Scripts\python.exe -m alembic downgrade a1c5e7d93405
..\backend-venv\Scripts\python.exe -m alembic upgrade head
Remove-Item Env:DATABASE_URL
```
