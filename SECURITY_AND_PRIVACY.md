# Security and Privacy

This describes the controls that exist in the code today (21 November 2026). It is **not a legal opinion**: no DPDP (Digital Personal Data Protection Act, 2023) or institutional privacy review has been carried out, and one is required before any live deployment. Section 11 lists what needs institutional or legal decisions.

## 1. Data the system holds

| Data | Where | Who can see it |
|---|---|---|
| Account (name, email, role, password hash, Google subject) | `users` | The student; admins (account list, operational overview) |
| Profile (education, goals, hours) and department | `student_profiles` | The student; Mentor prompt; admins set the department |
| Portfolio: declared skills, projects, links, interests, extra target roles (self-reported) | `student_profiles` JSON columns | The student (and their data export) |
| Academic records (subjects, marks, attendance, enrolments) with source, reference and sync time | `academic_*` | The student **only after consent**; staff see suppressed aggregates; staff see a student's report only if the student attached it to a support request |
| Assessment attempts and skill evidence | `assessment_*`, `student_skill_evidence` | The student |
| Roadmaps and self-reported progress | `learning_*`, `student_resource_progress` | The student; holders of a valid share link (allowlisted plan view only) |
| Mentor conversations | `mentor_conversations`, `mentor_messages` | **The student only.** No staff endpoint returns them |
| Consent decisions | `consent_records` (append-only) | The student; granted/not granted in the admin overview |
| Support requests | `mentor_referrals` | The student; faculty of the student's department; assigned faculty; admins |
| Access audit | `audit_events` (identifiers and action names, no content) | Admins; the student sees their own access log in the data export |
| Kiosk devices | `kiosk_devices` (token hash, operational status only) | Admins |

## 2. Authentication and sessions

- Argon2 password hashing; email OTP verification; Google sign-in; short-lived JWT access tokens; refresh tokens stored only as hashes, **rotated on every refresh** and revoked on logout, deactivation or role change (existing tests in `test_auth_workflows.py`).
- **Login throttling (new):** after 10 failed attempts per email+IP, or 50 per IP, within 15 minutes, login returns 429 with `Retry-After`; a successful login clears the per-account counter. Counted per process (see section 9).
- Browser storage: tokens are kept in web storage (tab-scoped `sessionStorage` on the kiosk), not httpOnly cookies, so a successful XSS could read them. Mitigations: React escaping, no user HTML rendering except the server-generated QR SVG, and a Content-Security-Policy restricting script, frame and connection origins (section 6). Moving to httpOnly same-site cookies needs a CSRF design and is not done.

## 3. Access control (RBAC and IDOR)

- Roles: `student`, `faculty`, `admin`, `super_admin`, enforced in the backend on every route. An automated walk over all 128 API operations (`API_DOCUMENTATION.md`) shows the only unauthenticated routes are the auth flows, health/readiness, public institution information and the two token-gated surfaces (shared roadmap, kiosk heartbeat).
- Every student-owned query filters by the authenticated user id; tests cover academic data, share links, referrals, portfolio and exports across two students.
- **Department scoping (new):** faculty see only referrals and aggregates of the departments an administrator assigned them, plus requests assigned to them; others return 404. Faculty cannot reassign requests or take one already assigned to a colleague. Administrators are deployment-wide; one deployment serves one institution (ADR 0004).
- Role changes are restricted to super administrators and revoke the account's sessions.

## 4. Consent

Purposes: `academic_records`, `kiosk_session`, `share_with_mentor`. Each decision is a new row with the notice version (`2026-11-v1`) and channel; the latest wins, so withdrawal is immediate and history is kept. Without `academic_records`, the academic summary, the progress report and the Mentor prompt contain no academic data (verified again in the live evaluation, section 10). Withdrawing `share_with_mentor` blocks staff access to attached reports.

## 5. QR / share links

- 256-bit random token; only its SHA-256 is stored; shown once.
- Token in the URL **fragment**, sent in a POST body (not in server logs or `Referer`); the shared page now **removes it from the address bar and history** after reading, and `/shared/*` is served with `Referrer-Policy: no-referrer`.
- Expiry 5 minutes – 7 days, revocation, at most 10 active links per student **enforced under a row lock** (verified with real concurrent transactions; without the lock 6 of 6 concurrent requests succeeded against a limit of 2).
- **Fixed in this pass:** the shared JSON view previously returned the full roadmap, including the student's private review feedback, learning goal, weekly hours, learning style, measured skill levels, gaps and minutes spent. It now returns an allowlist (ADR 0002). The shared PDF also withholds programme, feedback and activity totals in addition to marks and skill levels.
- Identical 404 for unknown/expired/revoked tokens; 30 requests per minute per IP; creation, revocation, access and PDF download are audited (token never stored in audit details).

## 6. Transport, headers and request validation

- API: `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` (not on `/docs`), `Cache-Control: no-store` for `/api/`, HSTS when `ENABLE_HSTS=true`.
- Frontend (`next.config.ts`): CSP limiting scripts to self + Google Identity, connections to self + the configured API + Google Identity, frames to Google Identity, `object-src 'none'`, `frame-ancestors 'none'`, `form-action 'self'`; `Permissions-Policy: camera=(), geolocation=(), microphone=(self)`. Inline scripts remain allowed (no nonces, because pages are statically rendered).
- Pydantic validation with `extra='forbid'` everywhere; academic import rows have explicit schemas with length and count limits; body size limits 650 kB (Mentor), 5 MB (import), 1 MB (all other API routes).
- Encryption in transit requires HTTPS at the deployment proxy (not yet deployed). Encryption at rest relies on the database host; no field-level encryption.

Added 22 November 2026: the frontend's route error boundary (`app/error.tsx`) never displays error messages or stack traces (they can contain personal data); the Mentor's `premise_check` metadata stores only the statement kind, verdict and subject code, never marks or the student's wording.

## 7. Voice and camera

- The kiosk never turns on the camera and says so on screen. No face recognition or emotion inference exists.
- Speech uses the browser Web Speech API. Trialshopy never receives or stores audio; it stores only the final text the student sends. **In Chrome and Edge, recognition audio is processed by the browser vendor's cloud service (Google / Microsoft)**, so voice input **may not work offline** (the browser reports a `network` error, which the UI turns into "Voice input may not work offline. Please type your question."). This must also be in the institution's privacy notice, or replaced by on-premise speech recognition before a pilot. Answers are read aloud only when the student enables it; read-aloud uses the browser's `speechSynthesis` voices, and some browser voices (for example Edge "Online" voices) are themselves vendor cloud services.
- **In-product disclosure (updated 24 November 2026):** the Mentor chat (English and Hindi) shows, under the message box, that voice input uses the browser's speech-to-text, that browsers such as Chrome and Edge send speech to the browser maker's online service, that it may not work offline, that Trialshopy never receives audio, that some read-aloud voices are online, and that the student can type instead. The kiosk consent screen (English and Hindi) states the same before sign-in. The previous kiosk wording ("Nothing you say is recorded") was removed because it did not mention the vendor service. Wording lives in `frontend/src/components/student/MentorChat.tsx` (`privacy`) and `frontend/src/app/kiosk/Kiosk.tsx` (`privacy`).
- A real-microphone test has **not** been performed (section 10).

## 8. Kiosk session safety

Tab-scoped session, students only, previous session signed out on open, inactivity timeout configurable per institution (30–600 s, default 90 s) with a 20 s warning, end-session confirmation, server logout, storage cleared, speech cancelled, state reset. Kiosk heartbeats carry operational fields only; the schema rejects anything else.

## 9. Rate limits

Login failures, shared-link resolution, kiosk heartbeats, data export and account deletion attempts use an in-process limiter; Mentor messages use a database-backed per-student quota; OTP endpoints have their own limits. With multiple workers the in-process limits are per worker: production needs a proxy-level or shared-store limit (ADR 0005).

## 10. Audit, data rights and retention

- Audited: `consent.granted/withdrawn`, `academic.imported/synthetic_loaded`, `share_link.created/revoked/accessed/pdf_downloaded`, `report.downloaded/viewed_by_staff`, `referral.created/updated/queue_viewed`, `student.overview_viewed`, `student.department_set`, `institution.updated`, `department.created/updated`, `faculty.scope_updated`, `kiosk.registered/updated/token_rotated`, `data.exported`, `account.deleted`, `retention.cleanup`.
- **Data export (new):** `GET /users/me/export` returns all stored categories as JSON (secret hashes excluded), including the student's access log.
- **Account deletion (new):** `POST /users/me/delete-account` (typed confirmation + password for password accounts) deletes the student and all their records, including assessment rows that do not cascade; the audit trail keeps the action with the user reference removed.
- **Retention (new):** `app.commands.retention_cleanup` deletes expired share links, credentials and the Mentor rate ledger (dry run by default; refuses `trialshopy_db` without `--allow-primary`). Academic records, conversations, referrals and audit events are **not** subject to automatic deletion because their retention periods are an institutional decision.

## 11. Requires institutional / legal review (not done)

1. DPDP Act 2023: lawful basis and notice text for each purpose, notice language(s), consent manager and withdrawal procedure, children's data if any students are under 18, grievance officer contact (configurable as "privacy contact"), breach notification procedure.
2. Retention periods for academic records, Mentor conversations, support requests, audit events and backups; who may extend them.
3. Whether staff may see a student's email/programme in the support queue, and the safeguarding procedure for wellbeing requests (the queue is not monitored 24/7; the UI shows 112 and Tele-MANAS 14416).
4. Data processing terms with the LLM provider if a hosted model replaces local Ollama, and with browser speech vendors.
5. Data residency and hosting location; encryption-at-rest and key management requirements.
6. Faculty validation of analytics thresholds and report wording.
7. Whether data export/deletion must also reach institutional source systems (Trialshopy deletes only its own copy).

## 12. Dependency vulnerabilities

`npm audit` and `pip-audit` results are recorded in `PROJECT_FINAL_AUDIT.md`. Fix-forward upgrades were not applied in this pass unless listed there.
