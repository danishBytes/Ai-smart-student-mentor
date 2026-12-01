# Trialshopy — Project Completion Master Checklist

Compared against the assignment PDF (*AI Smart Student Mentor Display*, Trialshopy) and the master execution prompt.
Last verified: 21 November 2026.

> **Superseded for current status by `PROJECT_FINAL_AUDIT.md` (completion pass, 21 November 2026).** That pass added department-scoped faculty access, kiosk health monitoring, institution configuration, structured portfolio and career comparison, enrolment-aware analytics, Unicode PDF fonts, data export/deletion, login throttling and CSP, fixed a shared-roadmap privacy leak and a Mentor academic-routing bug, and moved the test baseline to 598 backend / 39 unit / 13 browser tests. The tables below are kept as the earlier record.

**Status key:** COMPLETE AND VERIFIED · IMPLEMENTED BUT NOT VERIFIED · PARTIALLY IMPLEMENTED · NOT IMPLEMENTED · BLOCKED BY EXTERNAL DEPENDENCY · DEFERRED TO FUTURE PHASE

"Verified" means frontend, backend, database and permissions were exercised together by automated tests that passed in this session (see the evidence at the end).

## Verification evidence (this session)

| Suite | Command | Result |
|---|---|---|
| Backend (pytest, `trialshopy_test_db`) | `..\backend-venv\Scripts\python.exe -m pytest -q` | **491 passed** (468 earlier + 23 new in `tests/test_campus.py`) |
| Frontend unit (node:test) | `npm test` | **39 passed** |
| Browser E2E (Playwright, Edge, production build, isolated schema) | `npx playwright test` | **10 passed** (5 earlier + 5 new in `e2e/campus.spec.cjs`) |
| TypeScript / ESLint | `npx tsc --noEmit`, `npx eslint src e2e` | clean |
| Production build | `npx next build` | succeeded (35 routes) |
| Migration `a1c5e7d93405` on `trialshopy_dev_db` | `alembic upgrade head` → `downgrade` → `upgrade` | succeeded |
| Migration on `trialshopy_db` | **not applied**; SQL preview in `backend/docs/campus-mentor-migration-preview.sql` | awaiting your approval |

## MVP scope from the PDF (section 16)

| # | Requirement | Status | Frontend | Backend | Tests / evidence | Remaining work | Priority |
|---|---|---|---|---|---|---|---|
| M1 | Kiosk welcome + student authentication; start and end a session | COMPLETE AND VERIFIED | `/kiosk` | `/auth/login`, `/users/me/consents/kiosk_session` | E2E: kiosk flow, non-student refused, end session clears storage, idle auto-logout (clock-controlled) | University ID card / SSO login (needs institution) | — |
| M2 | Academic data import / API integration | PARTIALLY IMPLEMENTED | Admin → Academic data | `academic_service.import_records`, `POST /admin/academic/import`, `SyntheticDemoAdapter` | pytest: every validation rule, dry-run, all-or-nothing, idempotent re-import, conflicts, audit | Real SIS/LMS/ERP adapter is **BLOCKED BY EXTERNAL DEPENDENCY** (no institutional API access). Validated import + labelled synthetic data work today | High (external) |
| M3 | Subject-wise analysis that explains its evidence | COMPLETE AND VERIFIED | `/dashboard/academics`, kiosk summary | `academic_service.summary` (rule set `academic-analytics-v1`) | pytest: formulas, trend, thresholds, missing ≠ zero, attendance context, isolation; E2E | Thresholds should be validated by faculty | — |
| M4 | AI Mentor conversation by text **and voice**, Hindi/English | PARTIALLY IMPLEMENTED | `/dashboard/ai-tutor`, kiosk Mentor tab | `POST /mentor/conversations/{id}/messages` (+`language`) | Text + RAG verified earlier with the real model; Hindi prompt instruction unit-tested; voice UI states E2E-tested in Hindi | **Real microphone speech-to-text was not tested** (headless browser has no microphone) and Hindi answer quality from `qwen2.5:3b` is not evaluated | High |
| M5 | Personalized roadmap with topics, tasks, resources, deadline, review date | COMPLETE AND VERIFIED | `/dashboard/roadmap` | roadmap engine + `PUT /learning-progress/roadmaps/active/review` | pytest + E2E (review date within 1 year, feedback saved, carried to new versions) | Daily schedule granularity (plan is weekly) | Medium |
| M6 | QR/PDF access through a time-limited secure link | COMPLETE AND VERIFIED | Roadmap "Open your roadmap on your phone", `/shared/roadmap` | `share_service`, `/learning-progress/share-links`, `/shared/roadmap(/pdf)`, `/reports/me/progress.pdf` | pytest: hashed tokens, expiry, revocation, ownership, redaction; E2E: phone context opens link, revoked link refused, PDF downloads | — | — |
| M7 | Progress report comparing baseline and review evidence without mixing self-report and verified marks | COMPLETE AND VERIFIED | `/dashboard/report` | `report_service.build` / `pdf`, `academic_service.compare` | pytest: categories separate, comparable-type rule, PDF valid; E2E | Faculty review of report wording | — |
| S1 | Faculty/admin dashboard with approved aggregate or student-level info | COMPLETE AND VERIFIED | `/admin` (role-aware) | `/staff/referrals`, `/staff/insights/academic`, `/admin/students/{id}/overview`, `/admin/audit-events` | pytest + E2E (faculty portal, shared report only with consent, audit log) | Department scoping of faculty (all faculty currently see the whole queue) | Medium |
| L1 | Advanced career matching and mock interviews | DEFERRED TO FUTURE PHASE | — | Existing career recommendations remain | — | Needs placement-team validated content | Later |
| L2 | Palmistry entertainment | DEFERRED TO FUTURE PHASE (intentionally excluded, as the PDF recommends) | — | — | — | — | — |

## User journey (PDF section 5)

| Step | Status | Notes |
|---|---|---|
| 1 Approach and welcome | PARTIALLY IMPLEMENTED | Welcome screen + language selection + "Camera off — not used" indicator done. Proximity sensor wake is hardware (**BLOCKED** until hardware). |
| 2 Consent and authentication | COMPLETE AND VERIFIED | Privacy notice, explicit continue, kiosk consent recorded, student-only login, non-persistent session. No face recognition. |
| 3 Academic profile retrieval (permitted fields only) | PARTIALLY IMPLEMENTED | Consent-gated; only subjects/marks/attendance. Source is validated import or synthetic data, not a live connector. |
| 4 Academic diagnosis with explanation | COMPLETE AND VERIFIED | Every flag lists its evidence; rules shown to the student. |
| 5 Mentor conversation | PARTIALLY IMPLEMENTED | See M4. |
| 6 Roadmap generation | COMPLETE AND VERIFIED | |
| 7 Student access by QR | COMPLETE AND VERIFIED | |
| 8 Review and progress | COMPLETE AND VERIFIED | Review date, before/after comparison, self-report separated. Reminders are not implemented (opt-in reminders: DEFERRED). |
| 9 Report and escalation | COMPLETE AND VERIFIED | PDF report + "Human support" referral with crisis notice for wellbeing requests. |

## Functional modules (PDF section 6)

| Module | Status | Notes |
|---|---|---|
| A Smart kiosk interface | COMPLETE AND VERIFIED (software) | Touch-sized controls, timeout (90 s + 20 s warning), language, full-screen button. Browser lock-down (kiosk OS mode) is a deployment step. |
| B Student authentication | PARTIALLY IMPLEMENTED | Email/password, OTP verification, Google OAuth, refresh rotation, RBAC (existing, tested). University SSO/ID card: BLOCKED BY EXTERNAL DEPENDENCY. |
| C Academic data connector | PARTIALLY IMPLEMENTED | Adapter interface, validated import, synthetic adapter. Live connector blocked. |
| D Academic intelligence | COMPLETE AND VERIFIED | Deterministic Python, never the LLM. |
| E Voice AI mentor | PARTIALLY IMPLEMENTED | Browser Web Speech STT/TTS, mic status, Hindi/English; not tested with a real microphone. |
| F Roadmap engine | COMPLETE AND VERIFIED | Reminders not implemented. |
| G Career and placement | PARTIALLY IMPLEMENTED | Existing career catalog, skill gaps, recommendations (verified earlier). Resume review, aptitude practice, mock interviews: DEFERRED. |
| H Progress and reporting | COMPLETE AND VERIFIED | |
| I Admin dashboard | PARTIALLY IMPLEMENTED | Catalogs, accounts, faculty role, intervention queue, insights, audit log done. Kiosk health monitoring: NOT IMPLEMENTED (only `/health`). |

## Master-prompt parts

| Part | Area | Status | Notes |
|---|---|---|---|
| 3 | Public website (11 pages) | IMPLEMENTED BUT NOT VERIFIED (this session) | Pages exist and build; not re-audited for content accuracy in this pass. |
| 4 | Auth & onboarding | COMPLETE AND VERIFIED | Existing tests (`test_auth_workflows`, `test_onboarding`, `auth.spec.cjs`). Faculty now routed to `/admin`. |
| 5 | Student profile | PARTIALLY IMPLEMENTED | Missing structured fields: technical skills list, projects/portfolio links. |
| 6 | Academic data & provenance | PARTIALLY IMPLEMENTED | See M2. Provenance, sync timestamps, staleness warning, synthetic labelling done. |
| 7 | Academic analytics | COMPLETE AND VERIFIED | |
| 8 | Assessments & skill evidence | COMPLETE AND VERIFIED | Existing (answer keys hidden, ownership, drafts). |
| 9 | Career guidance | PARTIALLY IMPLEMENTED | Role catalog depends on seeded data; role comparison view not separate. |
| 10 | Learning resources | COMPLETE AND VERIFIED | Existing. Link health checks are not automated. |
| 11 | AI Mentor + RAG | COMPLETE AND VERIFIED (earlier phases) | Now also receives consent-gated academic facts — **not yet re-evaluated with the live model**. |
| 12 | Voice | PARTIALLY IMPLEMENTED | See M4. |
| 13 | Roadmap | COMPLETE AND VERIFIED | |
| 14 | QR + PDF | COMPLETE AND VERIFIED | PDF uses core fonts: non-Latin text (e.g. Hindi names) is replaced with `?`. |
| 15 | Progress & achievements | PARTIALLY IMPLEMENTED | Progress done; achievements/badges intentionally not added (no meaningful evidence-based design yet). |
| 16 | Admin / faculty / super-admin | PARTIALLY IMPLEMENTED | Faculty role, queue, consent-based report access, audit log done. Per-permission management UI and institution configuration: NOT IMPLEMENTED. |
| 17 | Kiosk | COMPLETE AND VERIFIED (software) | Hardware integration: BLOCKED until hardware testing. |
| 18 | Security & privacy | PARTIALLY IMPLEMENTED | See `SECURITY_AND_PRIVACY.md`. No legal/DPDP review performed. |
| 19 | Accessibility | PARTIALLY IMPLEMENTED | Skip-link/sidebar bug fixed (root cause: leaked `auth.css`), focus states, labels, reduced motion. No automated axe audit yet. |
| 20 | Deployment | NOT IMPLEMENTED | No deployment performed; guide not yet written. |
| 21 | Testing | PARTIALLY IMPLEMENTED | Full student journey is covered across specs, but the live-model Mentor E2E was not re-run this session. |
| 25 | Deliverable documents | PARTIALLY IMPLEMENTED | Written: this checklist, `SECURITY_AND_PRIVACY.md`, `KNOWN_LIMITATIONS.md`, `TESTING_GUIDE.md`, migration SQL preview. Still to write: `PROJECT_FINAL_AUDIT.md`, `PROJECT_ARCHITECTURE.md`, ERD, `API_DOCUMENTATION.md` (interactive docs exist at `/docs`), `DEPLOYMENT_GUIDE.md`, ADRs. |

## Prioritized remaining work

1. **Your approval needed:** apply migration `a1c5e7d93405` to `trialshopy_db` (preview: `backend/docs/campus-mentor-migration-preview.sql`; additive only).
2. Live-model checks: Mentor answers using academic facts, Hindi answers, and a manual microphone test in Chrome/Edge.
3. Profile fields for technical skills and projects/portfolio.
4. Remaining deliverable documents and a deployment guide.
5. Faculty department scoping; kiosk health monitoring; opt-in reminders.
6. External: institution SIS/LMS API + SSO, kiosk hardware pilot, DPDP/legal review.
