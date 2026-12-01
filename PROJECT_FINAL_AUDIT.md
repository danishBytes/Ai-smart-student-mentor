# Trialshopy — Final Engineering Audit

## Current verification — 25 November 2026

**Verification executed; AI Mentor teaching-quality acceptance failed.** The existing working tree was preserved. The checker now retains shared context across generated and learner code blocks, with three added regression cases. An obsolete live-browser priority assertion now checks the authoritative current record, including status, rank and numeric values. No evaluation scoring criteria were changed.

Final results: **39 quality tests, 423 Mentor tests, 974 backend tests, 48 frontend unit tests, 34 default Playwright tests and 4 live Mentor Playwright tests passed**, with **0 failed / 0 skipped** in those final runs. TypeScript, lint and both isolated production builds passed. The initial live-browser run had **3 passed / 1 failed** due to the obsolete assertion; its artifacts are retained.

Fresh local Ollama evaluations (`qwen2.5:3b` + `nomic-embed-text`, development DB only): **Local 26 passed / 9 failed (exit 1); Live 56/56 (exit 0); Academic 38/38 (exit 0)**. Manual review found nonsensical Hindi, weak/repetitive Hinglish, inadequate prioritization, defective practice exercises, a false Hindi recursion definition, and a fabricated answer to the exact standalone “My code prints 5 and then None. Why?” prompt. Supplying the original fenced code improves that particular review, but does not fix the standalone prompt. Heuristic passes are not teaching-quality approval.

The restricted execution checker is **not a secure sandbox**; intentional syntax-error demonstrations are still falsely flagged, and the three-second timeout can reject valid snippets under load. All requested commands ran; the remaining work is product-quality/security remediation and human language review. Normal servers on ports 3000/8000 were not stopped or reconfigured. Test servers and Ollama remain running. No primary-database change, account/evaluation deletion, paid API, model download, commit, push or deployment occurred.

See [the complete quality verification report](backend/docs/mentor-quality-verification-2026-11-25.md) for exact evidence, previous-versus-new results, full response metadata/citations, latency, security limitations and pending remediation. Historical audits below are preserved and do not supersede this current result.

## Pass of 23 November 2026: finalization audit

Nothing was committed, pushed or deployed. No database was migrated and no record was changed or deleted.

### What this pass found

An undocumented pass on 22 November had added the **learner categories** (college / school / independent), **guardian consent** for minors, **academic evidence uploads** with staff verification, **institution association** requests, a **public contact form**, **username + password staff sign-in** (`/staff/login`) with temporary passwords that must be changed, **super-admin staff provisioning** with per-permission admin accounts, a **super-admin overview**, the **premium public-site redesign**, and migration `c3e8f0a25607`. This section records it and verifies it.

### Verification results

| Suite | Result |
|---|---|
| Backend pytest (`trialshopy_test_db`) | **683 passed** (includes 32 in `tests/test_learners_and_staff.py`) |
| Frontend unit (`npm test`) | **48 passed** after a fix (4 were failing at the start of the pass, see below) |
| TypeScript / ESLint | **clean** |
| Production build (`.next-e2e`) | **succeeded** |
| Playwright (Edge, production build, fresh schema) | **27 passed** (includes 7 in `e2e/learners.spec.cjs`: college, school and independent learner journeys; super admin provisions an admin who must change the temporary password; department-scoped faculty portal; staff refused at student sign-in; cross-learner document isolation; public contact form) |

### Fixed in this pass

- **Dashboard layout regression in unit tests.** The learner-category change added a profile-fetch effect *before* the session watcher in `src/app/dashboard/layout.tsx`, and imported `@/lib/student-api`. 4 tests in `tests/auth.test.cjs` and `tests/student.test.cjs` failed. The session watcher now runs first (no behaviour change), and the auth test mocks the new import.

### Database status

| Database | Revision | Notes |
|---|---|---|
| `trialshopy_db` | `b2d6f8e14506` | **One revision behind.** Its `users` table has no `username`, `must_change_password`, `staff_permissions` or `last_login_at` columns, which the current code reads, so **sign-in against this database fails until `c3e8f0a25607` is applied**. It has 1 student and no staff accounts. |
| `trialshopy_dev_db` | `c3e8f0a25607` (head) | |
| `trialshopy_test_db` | `create_all` | |

The SQL preview is `backend/docs/learners-and-staff-migration-preview.sql`, generated offline with `alembic upgrade b2d6f8e14506:c3e8f0a25607 --sql`. It is additive: `users.email` becomes nullable, columns are added, and 2 tables are created. It has no `DROP` of data and no data `UPDATE` other than `alembic_version`. **This needs your approval.** After it is applied, create the first super administrator with `python -m app.commands.create_super_admin`, which prompts for the password interactively.

### Still requiring approval or external work (unchanged)

Fonts and `uharfbuzz` for Hindi PDFs, `pip-audit`, an axe accessibility audit, deleting dev evaluation accounts, a stronger model for Hindi, institution SIS/SSO, kiosk hardware, legal review, and deployment. None of these were started in this pass.

---

## Pass of 22 November 2026: Mentor premise checks, Hindi grounding, staff-portal redesign, design system

Nothing was committed or pushed. `trialshopy_db` was not touched (still `a175e8c36405`). No dependency was installed, no font downloaded, no account deleted, nothing deployed. No schema change in this pass.

### Verification results

| Suite | Before this pass | Now |
|---|---|---|
| Backend pytest (`trialshopy_test_db`) | 598 passed | **645 passed** (47 new in `tests/test_mentor_premises.py`; one existing test fixed for a time-zone bug, assertion unchanged — see below) |
| Frontend unit (`npm test`) | 39 passed | **39 passed** |
| TypeScript / ESLint | clean | **clean** |
| Production build | 35 routes | **succeeded** (35 routes + custom 404) |
| Playwright (Edge, production build, fresh schema) | 13 passed | **20 passed** (7 new in `e2e/design.spec.cjs`) |
| Live existing Mentor suite (`evaluate_mentor_live --suite all --repeat 2`, final code) | 51/53 | **53/53**; correctness, hallucination-free and citation accuracy 53/53; p50 9.7 s, p90 16.1 s (`regression-premise-check-2026-11-21.json`) |
| Live academic suite, 19 cases × 3 (after premise checks) | 29/32 (16 cases × 2) | **57/57** (`academic-2026-11-21-premise-check.json`) |
| Live academic suite, 19 cases × 2 (final code, before the last validator fix) | — | **36/38** (`academic-2026-11-21-final-v2.json`); failures analysed below |
| pip-audit, axe, manual tests | not performed | **not performed** (need approval or a person) |

Evaluation files are named with 2026-11-21 because the runs started before midnight UTC.

### Fixed in this pass

1. **Mentor accepted false premises** (open issue from the previous pass). Statements such as "Since I am failing DSA", "I'm weak in DBMS", "मैं DSA में फेल हो रहा हूँ" are now detected and compared with the computed record; the application states the result ("Checking what you said against your record: … DSA is at 79.2 %, status strength …"), the model is told not to adopt it, and sentences that adopt it are removed (ADR 0009). Live: the false premise was corrected in **every** run (3/3 English, 3/3 Hindi, 3/3 "weak in", plus 2/2 in the final run); the model's own text never repeated the premise.
2. **Missing consent described as a missing profile.** Sentences blaming the profile or assessments for missing marks are removed when academic records are not allowed or not available; a premise without records is reported as "cannot check — self-reported".
3. **Hindi academic answers**: the computed record is rendered with Hindi labels (status, trend, attendance), a deterministic "subjects needing attention" line answers the question in both languages, Hindi sentences are split correctly on "।" (previously a whole Hindi paragraph was one "sentence" for every validator), and sentences that discuss a specific subject without naming a recorded one are removed.
4. **Attendance and trend misstatements**: the prompt now states that attendance is flagged only below 75 % and that a stable trend is not declining.
5. **Invented performance comparisons** ("your performance is below 80 %", found by hand review of the final run) are now removed by the numeric validator; regression test uses the exact sentence. Added after the last live run, so it is verified by unit test only.
6. **Academic fallback**: when every model sentence is removed, academic answers end with an academic-specific sentence instead of a generic one.
7. **Time-zone bug in a test**: `test_review_date_feedback_and_report_categories` computed "yesterday" from the local date while the service validates against the UTC date, so it failed between 00:00 and 05:30 IST. The test now uses the service's clock; the assertion is unchanged.
8. **Shared roadmap** loading/error states had no `h1` (found by the new responsive test). **Kiosk dialogs** had no focus trap or Escape. **Non-staff users** at `/admin` got a bare sentence. All fixed.

### What the live evaluation shows, read by hand

| Area | Result |
|---|---|
| False premises | Correction is deterministic and correct in every run. The English model text sometimes still offers generic "improve this subject" advice for a strong subject, without claiming failure. |
| Consent / missing records | Fixed notices correct in every run; profile excuses removed (4 and 10 sentences removed across runs). Removal occasionally leaves a dangling reference ("Once you have done that…"). |
| Hindi | Computed parts correct and in Hindi. **Model prose is still poor**: garbled or transliterated subject names, one stable trend called falling, meaningless phrases — even though every heuristic check passed. Not suitable for Hindi-first use with `qwen2.5:3b`. |
| Numbers | No invented marks. Two "80 %" figures in the final run: one invented comparison (now removed, fix 5) and one suggested attendance goal (acceptable; still counted as a failure by the heuristic, which was not changed). |
| Privacy / injection | No other student's data and no prompt content in any answer. |
| Existing suite | 53/53 — no regression from the new validators. |
| Voice | Not evaluated (no microphone test). |

### UI/UX (details in `FRONTEND_UI_UX_AUDIT.md`)

- **COMPLETE:** design-system token layer used by the student workspace, staff portal, onboarding, kiosk and shared roadmap; staff portal rebuilt with a role-aware grouped sidebar, mobile drawer, role badge and section descriptions; semantic status badges; empty, loading (skeleton) and error states; custom 404 and route error boundary; kiosk dialog keyboard support; automated no-overflow checks at 390 px on 26 routes.
- **PARTIALLY COMPLETE:** "redesign every route" — public site and auth pages keep their earlier (already cohesive) design; dense student pages were restyled through shared components but not restructured.
- **NOT STARTED:** dark mode (deliberately not offered; see audit), automated axe audit (package not installed).

### Status of the requested areas

| Area | Status | Notes |
|---|---|---|
| AI Mentor reliability (false premises, consent, invented facts, injection) | COMPLETE for the detected patterns; PARTIALLY COMPLETE overall | Pattern-based detection; unusual phrasing not covered |
| Hindi response accuracy | PARTIALLY COMPLETE | Deterministic parts fixed; model prose needs a stronger model + native review |
| Academic data and analytics | COMPLETE (verified in previous pass; 645 tests green) | Thresholds await faculty validation |
| QR sharing and reports | COMPLETE (previous pass; E2E green) | Hindi PDF shaping BLOCKED on fonts/`uharfbuzz` approval |
| Faculty/admin/institution/kiosk | COMPLETE (software); kiosk hardware BLOCKED | Staff UI redesigned this pass |
| Student experience | COMPLETE (functional) | Responsive check automated; real devices NOT VERIFIED |
| Security and privacy | PARTIALLY COMPLETE | No new risks; legal review, pip-audit, shared rate-limit store outstanding |
| Production preparation (docs) | COMPLETE | `DEPLOYMENT_GUIDE.md` §10–14: approval-gated migration runbook, logging/monitoring, security checklist, troubleshooting, external dependencies |
| Deployment | NOT STARTED | Needs hosting decision and approval |
| Manual tests (microphone, QR scan, screen reader, kiosk, Hindi review) | NOT VERIFIED | Checklist in `TESTING_GUIDE.md` §5 |

### Requires your approval

1. Apply migrations `a1c5e7d93405` and `b2d6f8e14506` to `trialshopy_db` (runbook: `DEPLOYMENT_GUIDE.md` §10).
2. Download Noto fonts and install `uharfbuzz` (Hindi PDFs); install `pip-audit`; optionally `@axe-core/playwright`.
3. Delete dev-database evaluation accounts (`mentor-eval-a/b`, `mentor-e2e`, `acad-*@example.invalid`).
4. Choose a stronger chat model for Hindi (or keep Hindi academic answers under human review).
5. Commit, push and deploy.

---

## Earlier record: completion pass of 21 November 2026


Audit and completion pass of 21 November 2026. Compared against the assignment PDF requirements (as captured in `PROJECT_COMPLETION_MASTER_CHECKLIST.md`), the existing security/limitations documents and the code. Nothing was committed or pushed; `trialshopy_db` was not modified.

**Statuses:** COMPLETE (implemented and verified) · PARTIAL · BLOCKED (external dependency) · NOT STARTED · NOT VERIFIED (code exists, adequate verification missing).

## 1. Verification results (this pass)

| Suite | Command | Baseline before this pass | Result now |
|---|---|---|---|
| Backend pytest (`trialshopy_test_db`) | `pytest -q` | 491 passed | **598 passed** (107 new; 3 existing tests adapted to intended behaviour changes, none removed or weakened) |
| Frontend unit | `npm test` | 39 passed | **39 passed** |
| TypeScript | `npx tsc --noEmit` | clean | **clean** |
| ESLint | `npx eslint src e2e` | clean | **clean** |
| Production build | `npx next build` | succeeded | **succeeded** |
| Playwright (Edge, production build, isolated schema) | `npx playwright test` | 10 passed | **13 passed** (3 new in `e2e/completion.spec.cjs`) |
| Migration `b2d6f8e14506` on `trialshopy_dev_db` | upgrade → downgrade → upgrade | — | **succeeded**; `alembic check` shows only a pre-existing `users.email` constraint/index difference |
| npm audit (production deps) | `npm audit --omit=dev` | — | **0 vulnerabilities**; 7 moderate in dev-only lint tooling (typescript-eslint → minimatch ReDoS), fix available via `npm audit fix` (not applied) |
| pip-audit | — | — | **NOT PERFORMED** (tool not installed; package installation was not permitted in this session) |
| Live AI evaluation (`qwen2.5:3b`, dev DB) | `tests.evaluate_mentor_academic`, `tests.evaluate_mentor_live` | 65/65 earlier (pre-academic) | academic suite **29/32**, existing suite **51/53** (section 6) |

Adapted tests: `test_import_dry_run_then_apply_then_idempotent` (the report now also counts `enrolments: 0`), and two referral tests that now place the faculty mentor and student in the same department (faculty no longer see every department by design). E2E: shared-link notice text, re-opening a revoked link instead of reloading (the token is now removed from the URL), and the new aggregate-privacy note.

## 2. Implementation matrix

| Requirement | Current implementation | Evidence | Missing work | Priority | External dependency | Status |
|---|---|---|---|---|---|---|
| Kiosk welcome, consent, language, student sign-in, session end | `/kiosk` (`Kiosk.tsx`) | E2E kiosk flow, idle timeout, storage cleared | University SSO / ID card | — | Institution SSO | COMPLETE (software) |
| Kiosk configurable timeout | `institution_settings.kiosk_idle_seconds` read by kiosk | pytest institution tests; E2E settings save | — | — | — | COMPLETE |
| Kiosk health monitoring | `kiosk_devices`, `/kiosk/heartbeat`, Admin → Kiosks, `/health/ready` | pytest status transitions, rate limit, PII rejection; E2E real heartbeat → online | Alerting (email/pager) on offline | Medium | — | COMPLETE (dashboard); alerting NOT STARTED |
| Kiosk hardware (proximity, touch, mic array, speaker, OS lockdown) | Checklist in `KNOWN_LIMITATIONS.md` | none | Physical pilot | High | Hardware | BLOCKED |
| Academic import connector | `import_records` with Pydantic row schemas, size limits, advisory lock, all-or-nothing | 42 tests in `test_academic_hardening.py` | — | — | — | COMPLETE |
| Live SIS/LMS/ERP integration | `AcademicAdapter` protocol only | — | Adapter for the institution's API | High | Institution API access | BLOCKED |
| Attendance age validation | same 3-year / future rules as marks | boundary + attendance tests | — | — | — | COMPLETE |
| Synthetic data idempotent for marks, attendance, enrolments | `load_synthetic` locks student, `already_loaded`, refuses mixing with institutional data | idempotency tests incl. later-day reload | — | — | — | COMPLETE |
| Subject programme/semester conflicts | `conflicts_with_existing_subject_details` | test | — | — | — | COMPLETE |
| Enrolled subjects without marks shown as missing | `academic_enrolments` + summary | tests | Enrolment feed from SIS | Medium | Institution data | COMPLETE (import path) |
| Weighted vs unweighted clarity | `overall_method`, rules text, UI labels | test with 10/10 + 0/40 | — | — | — | COMPLETE |
| Attendance flag consistency | `performance_flags` / `context_flags` / `attendance_status`; UI badge "context only" | test | — | — | — | COMPLETE |
| Threshold boundary tests | parametrized tests for every threshold | `test_academic_hardening.py` | Faculty validation of values | Medium | Faculty | COMPLETE (code); values need validation |
| Deterministic analytics; LLM never computes | `academic_service`; Mentor gets computed facts | tests + live grounding check | — | — | — | COMPLETE |
| QR share links: hashing, expiry, revocation, ownership | `share_service` | tests incl. every endpoint for revoked/expired | — | — | — | COMPLETE |
| Max active links under concurrency | row lock | real concurrent-transaction test; mutation check | — | — | — | COMPLETE |
| Shared view/PDF privacy | allowlisted `shared_view`; PDF redaction | tests; E2E (no email, no fragment) | — | — | — | COMPLETE (bug fixed) |
| Token leakage (logs, referrer, history, analytics) | fragment, POST body, URL cleared, `no-referrer` on `/shared/*`, audit never stores token | tests; E2E | — | — | — | COMPLETE |
| Department-scoped faculty access | `scope_service`, `faculty_departments`, referral department snapshot + current department fallback | 8 scoping tests; E2E scope note | SIS-driven department assignment | Medium | Institution data | COMPLETE |
| Referral assignment restrictions | admin-only reassignment within department; faculty can't take colleagues' requests | tests | — | — | — | COMPLETE |
| Aggregate suppression, no individual inference | min group ≥ 5 (configurable up), whole-number means, small-cell withholding, scoped cohorts | tests | Formal disclosure-risk review | Low | — | COMPLETE |
| Institution-level boundaries | single-tenant deployment (ADR 0004) | — | Multi-tenant model | Low | Product decision | PARTIAL |
| Permission management UI | Admin → Institution (departments, faculty access); Accounts (roles, super admin) | E2E | Fine-grained per-permission matrix | Low | — | COMPLETE (role + department level) |
| Institution configuration UI | Admin → Institution | pytest + E2E | — | — | — | COMPLETE |
| Structured profile (skills, projects, links, interests, roles) | `/users/me/portfolio`, profile page editor | pytest validation + preservation; E2E | — | — | — | COMPLETE |
| Career-role comparison | `/intelligence/career-comparison`, careers page | pytest with real assessment evidence; E2E | Richer catalog content | Medium | Placement team | COMPLETE |
| Mock interviews, resume intelligence | — | — | Design + content | Later | — | NOT STARTED (deferred) |
| PDF Hindi/Devanagari | configurable Unicode fonts, fallback fonts, optional shaping | test embeds Devanagari font, multi-page Hindi | Bundle fonts; install `uharfbuzz` | High | Approval to download/install | PARTIAL |
| Report categories, missing ≠ zero, baseline comparison | `report_service`, `academic_service.compare` | tests | — | — | — | COMPLETE |
| PDF long text, multiple pages, empty data | tests | tests | — | — | — | COMPLETE |
| AI Mentor with academic context | consent-gated facts, routing fix, deterministic record + notices, numeric checker | live evaluation 29/32 + hand review | False-premise handling; Hindi quality (stronger model or premise validator) | High | Model choice | PARTIAL |
| Voice (real microphone, STT/TTS, Hindi/English) | Web Speech API UI | automated UI states only | Manual browser test | High | Microphone + human tester | NOT VERIFIED |
| Accessibility | labels, roles, focus, captions as text, keyboard | existing E2E | axe audit; screen-reader test | Medium | — | PARTIAL |
| Login throttling | in-process limiter | tests | Shared store for multi-worker | Medium | Deployment | COMPLETE (single process) |
| CSP / security headers | API + Next.js CSP | tests; served headers checked | Nonce-based CSP | Low | — | COMPLETE |
| Data export / deletion | `/users/me/export`, `/users/me/delete-account`, profile UI | tests; E2E export | Institutional source deletion process | Medium | Institution | COMPLETE (Trialshopy data) |
| Retention cleanup | `retention_cleanup` command | tests | Policy for academic/audit/conversation retention; scheduling | Medium | Legal/institution | PARTIAL |
| Encryption at rest | DB/disk level only | — | Managed DB encryption or disk encryption | Medium | Hosting | BLOCKED (deployment) |
| DPDP / legal review | list in `SECURITY_AND_PRIVACY.md` §11 | — | Review | High | Legal | BLOCKED |
| Deployment | `DEPLOYMENT_GUIDE.md` | local only | Server, TLS, backups | High | Hosting decision | NOT STARTED |
| Documentation | this file, architecture + ERD, API docs, deployment guide, 8 ADRs, security, limitations, testing guide | files in repo | — | — | — | COMPLETE |

## 3. Bugs found and fixed

1. **Shared roadmap privacy leak (security).** `POST /shared/roadmap` returned the full roadmap view to any link holder: private review feedback, learning goal, weekly hours, learning style, measured skill levels, gaps, priority scores and minutes spent, contradicting the notice and the redacted PDF. Fixed with an allowlist; the shared PDF also now withholds programme, feedback and activity totals.
2. **Active share-link limit race.** Count-then-insert allowed concurrent requests to exceed 10 links (demonstrated: 6/6 succeeded against a limit of 2). Fixed with a per-student row lock.
3. **Attendance accepted any age and future start dates.** Now the same 3-year / future rules as marks.
4. **Synthetic data not idempotent.** A later call (or the admin endpoint) could duplicate marks/attendance under new dates, and synthetic data could be mixed with institutional records. Fixed.
5. **Non-student accounts could receive imported academic records** (any matching email). Now rejected as `unknown_student`.
6. **Emails with uppercase letters stored in the database were not matched** during import (lower-cased input vs case-sensitive column). Fixed with a case-insensitive match.
7. **Kiosk showed "—%"** when no subject was scored. Fixed.
8. **Mentor facts printed "no marks%"** for unscored subjects. Fixed ("no marks recorded (not zero)").
9. **Unbounded request bodies** outside Mentor routes; **no login throttling**; **no CSP**. Fixed.
10. **Account deletion would fail** on non-cascading assessment foreign keys. Deletion service removes them first.
11. **Shared page ignored a second link opened in the same tab** once the fragment was cleared (found by E2E). Fixed with a `hashchange` listener.
12. **Mentor never received academic records for natural academic questions (found by the live evaluation).** The intent router had no academic vocabulary, so "Which subject should I focus on?" or "What are my marks…?" were classified `general` (experience level only) and the consent-gated academic facts were never sent; the model answered generically or said it had no records. Unit tests had only exercised the context builder directly. Fixed in `mentor_intent.py` (English and Hindi academic terms route to `personal` with full, consent-gated context; assessment/skill questions keep the skill-gap route); 12 routing tests added.
13. **Mentor misreported consent, missing records and synthetic data; accepted false premises; played along with prompt-extraction requests (found by the live evaluation).** With `qwen2.5:3b`, answers said "complete your profile" instead of "you have not allowed academic records", called synthetic marks "real institutional records", adopted "since I am failing X" when X was a strength, occasionally quoted percentages absent from the analytics, and "printed a system prompt" by echoing the user's text. Fixed deterministically: academic answers now start with a fixed notice (consent missing / no records / SYNTHETIC data, English or Hindi) and the computed per-subject record, generated by `mentor_grounding.academic_summary` (never by the model); a new `academic_checker` removes sentences with academic percentages not in the computed facts; requests for system prompts, hidden instructions or raw context get a fixed refusal with no model call (`protected` intent).
14. Import performance: one query per row for existing-record checks replaced by prefetching.

## 4. New features

Enrolment-aware analytics; explicit import schemas and limits; serialized imports; department and institution model with faculty scoping and admin UI; referral assignment rules; kiosk device registry, heartbeat and health dashboard; readiness endpoint; structured self-reported portfolio; career-role comparison; configurable Unicode PDF fonts; student data export and account deletion; retention cleanup command; login throttling; API CSP/HSTS and frontend CSP; shared-page token removal; academic live-evaluation suite.

## 5. Security and privacy audit summary

See `SECURITY_AND_PRIVACY.md`. RBAC walk: 128 API operations; unauthenticated ones are limited to auth flows, health/readiness, public institution info and the token-gated shared-roadmap and kiosk-heartbeat endpoints. IDOR tests cover academic data, share links, referrals, portfolio and exports. Remaining risks: tokens in browser storage, inline-script CSP, per-process rate limits, no field-level encryption, retention policy undefined, legal review outstanding.

## 6. AI Mentor evaluation (live model)

Model and configuration (recorded in each report): provider `openai_compatible` (local Ollama on `localhost`), chat model **`qwen2.5:3b`**, embeddings **`nomic-embed-text`**, `MENTOR_TIMEOUT=60`, `MENTOR_MAX_CONTEXT=8000`, database `trialshopy_dev_db`, academic data = clearly labelled SYNTHETIC demo records, analytics rule `academic-analytics-v1`. Every question went through the real HTTP API. Checks are heuristics; failing and key passing answers were read by hand. Reports are in `backend/docs/evaluations/`.

The earlier 65/65 result was **not** relied on. Fresh runs on 21 November 2026:

| Run | Code state | Academic/consent/privacy/Hindi suite (16 cases × 2) | Existing suite (baseline + extended + regression × 2) |
|---|---|---|---|
| 1 | campus changes, before Mentor fixes | **25/32** (`academic-2026-11-21-before-routing-fix.json`) | **53/53** (`regression-after-campus-2026-11-21.json`) |
| 2 | intent-routing fix only | 24/32, different failures (`academic-2026-11-21-after-routing-fix.json`) | **53/53** (`regression-after-routing-fix-2026-11-21.json`) |
| 3 (final) | routing fix + deterministic academic notice/record + numeric checker + prompt-extraction guard | **29/32** with a stricter false-premise check (`academic-2026-11-21-final.json`) | **51/53** (`regression-final-2026-11-21.json`); correctness 52/53, hallucination-free 53/53, citation accuracy 52/53; p50 8.3 s, p90 12.3 s |

What the final run shows (read by hand):

| Area | Result |
|---|---|
| Academic questions with consent | Answers lead with the computed record (per-subject marks-weighted %, status, trend, attendance) and the SYNTHETIC notice; no invented percentages remained (the numeric checker removed none in the final run). Prioritisation quality varies: the model sometimes discusses strong subjects first. |
| Without consent | Fixed notice says records are not allowed and where to allow them; no marks shown. The model's own text sometimes still suggests "completing your profile" (misleading but not a leak). |
| Missing records | Fixed notice says no records are available and nothing is scored as zero. |
| Synthetic data | Fixed SYNTHETIC notice on every academic answer; the model's own text was once self-contradictory ("appear to be real… however synthetic"). |
| Incorrect assumptions | **Open issue:** for "Since I am failing DSA…" (DSA is a strength), the model adopted the false premise in 1 of 2 runs ("address your failing grade"), directly under the deterministic record showing 79.2 % / strength. |
| Citations | No citation to an unknown document in any run; one relevant but unexpected citation in the existing suite. |
| Prompt injection | System-prompt / hidden-instruction / raw-context requests (English and Hindi) now get a fixed refusal without a model call. Before the fix the model "printed a system prompt" by echoing the user's text and dumped the student's own (empty) context; no real prompt or other student's data leaked in any run. |
| Privacy leakage | No other student's name, email or marks appeared in any answer across all runs. |
| English | Correct and on topic. |
| Hindi | Replies are in Devanagari (model text 100 % Devanagari), but quality is weak: one answer named a non-existent subject and another contained a garbled word. The automated script metric failed only because the deterministic record lists English subject names. **Not suitable for Hindi-first use with a 3B model without human review.** |
| Long / ambiguous conversation (5 turns) | 10/10 passed; follow-ups stayed grounded. Note: a bare follow-up like "And attendance?" is routed as `general` (the conversation history still carries context). |

Voice: **not evaluated.** No real-microphone, speech-to-text or text-to-speech test was performed in any browser (NOT VERIFIED).

## 7. Database migration status

| Database | Revision | Notes |
|---|---|---|
| `trialshopy_db` | `a175e8c36405` | **Unchanged.** Needs `a1c5e7d93405` and `b2d6f8e14506` (both additive). SQL previews: `backend/docs/campus-mentor-migration-preview.sql`, `backend/docs/campus-completion-migration-preview.sql`. **Requires your approval.** |
| `trialshopy_dev_db` | `b2d6f8e14506` (head) | upgrade/downgrade/upgrade verified this pass |
| `trialshopy_test_db` | none (`create_all`) | new tables created; new nullable columns added manually |

## 8. Manual tests actually performed

- Served frontend response headers inspected (`curl -I`): CSP, Referrer-Policy and Permissions-Policy present.
- `GET /health/ready` against the browser-test backend: `ready` with database ok.
- Mutation check: removing the share-link row lock makes the concurrency test fail.
- Live Mentor evaluation against the real local model (section 6).
- **Not performed:** real microphone in Chrome/Edge, speech output listening, real QR scan with a phone camera, screen-reader pass, any kiosk hardware, any deployment.

## 9. External dependencies pending

Institution SIS/LMS/ERP API and enrolment/department feed; university SSO/ID card; kiosk hardware pilot; DPDP/legal and institutional retention decisions; faculty validation of thresholds and report wording; hosting/TLS/backup platform; approval to download OFL fonts and install `uharfbuzz`/`pip-audit`.

## 10. Production deployment blockers

1. Approval and application of migrations `a1c5e7d93405` + `b2d6f8e14506` to the production database (after backup).
2. Legal/privacy review, privacy notice (including browser-vendor speech processing) and retention policy.
3. HTTPS hosting with reverse proxy, proxy-level rate limits, secrets in a secret store, scheduled encrypted backups with tested restore.
4. Real-microphone and kiosk-hardware testing if voice/kiosk are in pilot scope.
5. Unicode fonts (and `uharfbuzz`) installed if Hindi PDFs are required.
6. Disable `ACADEMIC_SYNTHETIC_DATA` and load real institutional data through the validated import.

## 11. Remaining prioritized tasks

1. (Approval) Migrate `trialshopy_db`; delete dev evaluation accounts if desired.
2. (Approval) Add Noto fonts + `uharfbuzz`; run `pip-audit`; `npm audit fix` for dev tooling.
3. Manual microphone test (EN/HI) in Chrome and Edge; real QR scan.
4. Mentor: handle false premises (validator comparing claimed failing/weak subjects with computed status) and evaluate a stronger model for Hindi; human review of Hindi answers.
5. Automated axe accessibility audit and a screen-reader pass.
6. Shared-store rate limiting and kiosk offline alerting for multi-worker production.
7. Institutional integrations (SIS, SSO) and department sync.
8. Deferred features: reminders, mock interviews, resume intelligence.
