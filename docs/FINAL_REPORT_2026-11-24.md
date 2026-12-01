# Trialshopy final evaluation and implementation report

Report date: 24 November 2026, Asia/Calcutta. Trialshopy is a substantial locally implemented and automatically tested application, but production readiness has not been established. AI evaluation failures, language quality, operational controls, institutional integrations and physical acceptance tests remain release gates.

## Evidence and status definitions

**Implemented** means the behavior exists in the inspected code. **Tested** means a named automated suite exercised it. **Verified** means the stated check passed within its explicit scope; it does not mean all possible inputs, real devices or production conditions passed. **Pending** means acceptance or operational work remains. Module status uses Completed, Partially Completed, Pending and Not Implemented; Completed refers to the bounded software capability, not production certification.

The original assignment PDF and full master prompt are not present in the workspace. Requirements coverage below is reconstructed from `PROJECT_COMPLETION_MASTER_CHECKLIST.md`, which maps PDF sections 5, 6 and 16 and master-prompt parts 3–25, plus current code and later audit evidence. Exhaustive fidelity to an unavailable original cannot be independently certified. Older audits are historical records: their database revisions, test counts and missing-feature lists are superseded where this report provides fresh evidence.

## AI evaluation results

**Authoritative run: the remediated run started 19:13:18 IST** (live 19:13:18–19:24:18, local 19:24:19–19:33:44, academic 19:33:45–19:42:10; preserved exit codes 1 / 1 / 0). It supersedes the 18:0x "completion" run described in earlier versions of this report (local 21/21, live 55/56, academic 38/38 on the smaller pre-remediation suites).

| Suite | Recorded | Failed | Exact details |
|---|---:|---:|---|
| Local | 25/35 (re-scored **31/35**) | 10 recorded, **4 genuine** | Exit 1; 71 HTTP connections, localhost only; history, model identity and offline checks passed. Six recorded failures came from an evaluator case-sensitivity bug (below) |
| Live | 55/56 | 1 | Baseline 20/21, extended 27/27, regression 8/8; correctness 55/56, completeness 16/16 applicable, hallucination-free 56/56, citation accuracy 56/56; p50 12.6 s, p90 20.4 s, max 36.6 s; no host suspension |
| Academic | 38/38 | 0 | 19 cases × 2, every case 2/2; exit 0; synthetic dev records, academic-analytics-v1; p50 12.1 s, max 41.1 s |

**Live failure: Web Developer career skills (product bug, fixed after the run).** For "What skills does the Web Developer career path on Trialshopy require?" the cited source lists JavaScript **and SQL**, and the dev-DB `career_skill_requirements` agree. The answer listed only JavaScript. The response metadata shows `near_repeats_removed: 1`, and I reproduced the cause deterministically. The near-repeat cleanup added during remediation never treated the first word of a sentence as a key token. In the bullet "- SQL (Software development): level 4 of 5, importance weight 0.50" the skill name is that first word, so the cleanup deleted the SQL bullet as a near-duplicate of the JavaScript bullet. The fix in `mentor_service._sentence_tokens` / `drop_near_repeats` counts the first word as a key token in list items and when it is an acronym or camel-case name, and keeps numbered-list markers attached to their item. The evaluation criterion is unchanged and nothing is hard-coded. A regression test covers the exact answer and also confirms that a genuinely duplicated bullet is still removed.

**Local evaluator defect.** `has()`/`lacks()` in `tests/evaluate_mentor_local.py` lowercased the answer but not the expected word. As a result, `has('KeyError'|'TypeError'|'AttributeError'|'None')` could never pass and `lacks('TypeError'|'AttributeError')` could never fail. The check was corrected (both sides lowercased). That makes the `lacks` checks stricter, not weaker. Re-applying the corrected checks to the **stored** answers, with no new model calls, gives 31/35 (`backend/docs/evaluations/local-2026-11-24-remediated.rescored.json`). I verified each of the six changed verdicts by hand.

**Four genuine Local failures (manual review):**
1. `personal-hinglish` "Mere skill gaps kya hain?" got no answer: it hit the 60 s Mentor timeout. There was no host suspension and no pipeline overlap at that time, so the cause is **unresolved**.
2. The follow-up was routed as `general`, not `personal`, and produced repetitive filler.
3. The `hinglish-loop` re-explanation repeats the previous answer almost verbatim.
4. `review-return` is **factually wrong**: it says `result` is 5, contradicting the learner's observed `None`, and never mentions the missing `return`.

**Defects in answers that passed automatically (counts unchanged):**
- `hindi-variable`: the code comments out the assignment, so it raises NameError, and the prose uses invented Hindi words.
- `hinglish-loop` turn 1: the code is unindented, so it raises IndentationError.
- `rag-hinglish`: barely coherent.
- `personal-hindi` and academic `general-hindi`: the prose is garbled.
- `practice-dict`: the starter code contradicts its own expected output.
- `tuple-method-hinglish`: the first paragraph is wrong, and only the appended validator correction gives the right AttributeError.

Academic answers were spot-checked by hand: records, synthetic labelling, false-premise correction, consent gating, other-student privacy and injection refusals are sound. Academic 38/38 is a grounding/privacy result, not Hindi teaching acceptance.

**Supplementary post-fix check (not part of the authoritative run):** the live baseline suite was rerun after the fix (`live-2026-11-24-postfix-baseline.json`, exit 0). Result: **21/21**, p50 8.4 s, no host suspension. The Web Developer answer listed JavaScript and SQL. In that sample the cleanup removed nothing (`near_repeats_removed: 0`), so it did not exercise the removal path. The fix itself is proven by the deterministic regression test, and one sample is not a stability claim.

Summaries, every failed case and the full ledger are in `AI_EVALUATION_RESULTS_2026-11-24.md`, rendered by `backend/scripts/build_completion_report.py remediated` from `backend/docs/evaluations/*-2026-11-24-remediated.json`. The evaluators use FastAPI TestClient in process with real local Ollama calls and the isolated `trialshopy_dev_db`. They are not browser or deployed-server load tests. The earlier 7,451.3 s live outlier (completion run) was traced to laptop Modern Standby during a request; the remediated run records host suspension per answer, and none occurred.

Checks are keyword, script, number and citation heuristics. A pass does not certify natural teaching quality, factual completeness in arbitrary subjects or idiomatic Hindi. Local's host audit observes Python httpx HTTP transport calls; it is not a machine-wide packet capture.

## Supporting test evidence

**Fresh in this pass (24 November, after the near-repeat, evaluator and voice-wording changes):** backend `pytest` **935 passed** (against `trialshopy_test_db` only; 2 FastAPI deprecation warnings), frontend unit tests **48/48**, `tsc --noEmit` and ESLint on the edited files clean. Playwright was **not** rerun: the long-running browser test servers (:8100/:3100) belong to another pipeline and were left untouched.

Earlier: the preceding session's preserved logs record **872 backend tests passed**, two FastAPI lifespan deprecation warnings; **48 frontend unit tests passed**; **34 Playwright tests passed**; TypeScript and ESLint exit 0; npm audit reports zero vulnerabilities for the command used in that log. These are preserved existing results, not suites rerun during this continuation. Earlier files in `docs/` contain smaller historical counts and must not be substituted for these logs. The production build and browser server existed before this continuation; no fresh production build or deployment is claimed.

Browser evidence includes all six role/category views at desktop, tablet and mobile viewport sizes, learner onboarding, staff account provisioning, document isolation, practical evidence submission and scoped staff grading. Emulated viewports do not constitute real-device acceptance. See the copied `docs/completion-evidence/` logs and existing `docs/ui-verification/2026-11-24/` and `docs/ui-verification/rubric-v2/` screenshots.

## Module implementation status

| Module | Status | Implemented and tested scope | Pending or absent scope |
|---|---|---|---|
| Public website and contact | Completed | Public pages, resource browsing, contact persistence and staff handling; UI and API tests | Editorial acceptance and real delivery configuration |
| Authentication and sessions | Completed | Student registration, verification, login/reset, refresh rotation, Google integration code, separate staff sign-in, forced temporary-password change, RBAC tests | Real Google/SMTP environment acceptance, stronger production session storage |
| Super admin and staff permissions | Completed | Admin/faculty provisioning, grant checks, overview, activation and password workflows | Operational account review and least-privilege sign-off |
| Learner categories and onboarding | Completed | College, school and independent profiles; conditional fields and routing | Curriculum/content coverage for each audience |
| Guardian consent | Partially Completed | Under-18 gate, hashed emailed confirmation token, confirmed/pending state and protected feature tests | Real guardian identity assurance, legal acceptance and email delivery |
| Profile and portfolio | Completed | Goals, interests, skills, projects and links saved as self-report | External evidence validation beyond reviewed submissions |
| Institution association and documents | Completed | Upload validation, metadata/hash, pending/verified/rejected review, scoped access | Storage operations, malware scanning and institutional verification policy |
| Academic import and provenance | Partially Completed | Validated administrator import, dry-run/idempotency, enrolments, synthetic labels, transaction boundaries | Live SIS/LMS/ERP connector and automatic department/enrolment sync |
| Academic intelligence | Completed | Deterministic percentages, flags, trends, missing-data handling, attendance context, baseline comparisons and boundary tests | Faculty acceptance of thresholds and wording |
| Assessments and drafts | Completed | Catalog/questions, saved drafts, grading, hidden answer keys, ownership and immutable results | Broader validated assessment bank |
| Skill proficiency and practical evidence | Completed | Versioned rubric v2, raw answer evidence, 180-day freshness, retake windows, scoped review, coding/project/sign-off paths | Faculty calibration; no automated code-execution sandbox |
| Career guidance | Partially Completed | Career catalog, evidence-based gaps, recommendations and comparison | Advanced matching, resume analysis, aptitude practice, mock interviews |
| Resources | Completed | Catalog, skill mapping, recommendations and resource progress | Ongoing content and link-health review |
| Roadmaps | Completed | Prioritized milestones, weekly effort, versions/archives, review date and feedback, persistent resource progress | Daily scheduling, reminders and a full course sequencing engine |
| AI Mentor text and RAG | Partially Completed | Local generation, retrieval, context, follow-ups, grounded summaries, saved conversations and refusal paths | All evaluation failures, language quality and robust semantic teaching acceptance |
| AI voice | Partially Completed | Browser Web Speech recognition/read-aloud controls; UI states tested. In-product disclosure (Mentor chat and kiosk consent, EN/HI, updated 24 Nov) says browser speech-to-text may send speech to the browser maker's online service (e.g. Google/Microsoft), may not work offline, that Trialshopy never receives audio, and that some read-aloud voices are online | Real microphone/speaker EN/HI tests; institutional privacy notice and vendor terms; on-premise speech if cloud speech is unacceptable |
| Reports and PDF | Partially Completed | Separate measured/self-reported evidence, comparisons, export/PDF paths and tests | Hindi shaping/fonts and native-language review |
| QR sharing | Completed | Hashed expiring/revocable tokens, redacted shared view/PDF, concurrency protection | Real camera scans across phones and lighting conditions |
| Faculty support | Completed | Scoped roster, referrals, consent-gated report access, evidence review, aggregates | Real faculty workflow acceptance and escalation operating procedures |
| Institution and kiosk administration | Completed | Single institution settings, departments, faculty scope, device registration/heartbeat and readiness | Offline alerts and operational monitoring |
| Kiosk software | Completed | Welcome, language, consent, login, panels, QR, session end, idle timeout and clearing | Hardware and OS lockdown acceptance |
| Kiosk hardware | Pending | Software hooks and acceptance checklist exist | Proximity, touch display, microphone array, directional audio and physical pilot |
| Security and privacy | Partially Completed | Ownership/RBAC, audit, hashed share tokens, consent, throttling, headers, export/deletion, operational cleanup code | Legal/retention policy, distributed limits, secret management, hardened CSP/session storage |
| Accessibility and responsive UI | Partially Completed | Semantic controls, labels, focus handling, mobile navigation and viewport tests | Axe audit, screen-reader/keyboard acceptance and real devices |
| Multi-institution tenancy | Not Implemented | Single-institution deployment model only | Tenant identifiers, isolation, provisioning and cross-tenant tests |
| Full adaptive course delivery | Not Implemented | Chat tutoring and resource-based roadmap are available | Persisted lesson state, prerequisite graph, automatic mastery checks/unlocking |
| Notifications and achievements | Not Implemented | Review dates can be saved | Reminder delivery/scheduling, meaningful badges and achievements |
| Production operations | Pending | Deployment guide, health endpoints, local backup evidence | Hosting/TLS, scheduled backups and restore drills, monitoring, capacity and incident response |

## Complete delivery roadmap

| Stage | Requirements covered | Current state | Completion gate |
|---|---|---|---|
| 1 Foundation | Public site; student/staff authentication; six user journeys; onboarding and profiles | Software implemented and tested | Review actual email/Google setup and all role permissions |
| 2 Institutional evidence | Consent; association and uploaded evidence; academic marks/attendance/enrolments; provenance | Import and review paths implemented | Institution supplies approved SIS/LMS data and SSO/ID-card integration; validate mapping and privacy |
| 3 Academic and skill intelligence | Subject diagnosis, assessments, proficiency, practical evidence, career gaps | Deterministic implementation tested | Faculty signs off thresholds, rubric, question banks and interpretation |
| 4 Mentor quality | Text teaching, personal guidance, RAG, language, privacy, voice | Partial; evaluate actual model behavior | Resolve every failing evaluation; repeated stability testing; human EN/HI/Hinglish review; voice acceptance |
| 5 Learning and review | Resources, personalized roadmap, progress, review dates, before/after reports | Implemented as resource/weekly planning | Validate real learner outcomes; add reminders/daily plans if retained in scope |
| 6 Campus access | Kiosk consent/auth/session, secure QR/PDF, faculty support/admin monitoring | Software implemented | Physical kiosk, real QR, accessible device and network-loss tests |
| 7 Safe pilot | Security/privacy, accessibility, deployment and operations | Partial/pending | Legal/retention decisions, dependency review, TLS, secrets, backups/restore, rate limits, load tests and human acceptance |
| 8 Institutional rollout | Reliable data sync, staff operations, monitoring and support | Pending | Successful bounded pilot with documented quality, incident and recovery criteria |
| 9 Deferred extensions | Advanced career matching, resume/aptitude/mock interviews, full courses, notifications/achievements, multi-tenancy | Not implemented | Product scope and validated content before engineering; separate evidence for each extension |

Palmistry/entertainment remains intentionally excluded as recorded in the assignment traceability. No roadmap stage is a commitment to deploy or a claim that external integration exists.

## System architecture and working mechanism

```mermaid
flowchart TD
  Learners[College School Independent learners] --> Web[Next.js React browser UI]
  Staff[Super Admin College Admin Faculty] --> Web
  Kiosk[Kiosk and shared roadmap UI] --> Web
  Web --> API[FastAPI routers and auth permissions]
  API --> Rules[Deterministic application services]
  Rules --> DB[(PostgreSQL)]
  Rules --> Files[Academic evidence files and configured PDF fonts]
  Rules --> Mentor[Intent context retrieval and grounding]
  Mentor --> Ollama[Local Ollama qwen2.5:3b and nomic-embed-text]
  Mentor --> DB
  Web -. optional voice .-> Speech[Browser vendor speech service]
  API -. configured email or Google login .-> External[SMTP and Google]
```

1. The browser renders public, learner, staff, kiosk or token-shared pages. Next.js/React clients call FastAPI JSON endpoints under `/api/v1`.
2. Body limits, CORS and security headers apply. JWT authentication loads the active user; role/grant dependencies enforce access and forced staff password changes. Student ownership and faculty department scope constrain records.
3. Profile onboarding stores the learner category, goals, language and relevant academic details. Minor-sensitive actions check confirmed guardian consent. Academic use separately checks academic-record consent.
4. Academic records enter through validated imports or explicitly enabled synthetic fixtures. Uploaded academic documents are evidence for staff review, not an automatic OCR-to-marks ingestion engine. Provenance and review states remain distinct.
5. Services calculate academic analytics, assessment grades, current proficiency, skill gaps, career/resource recommendations and roadmap changes. The language model does not award grades or determine proficiency.
6. PostgreSQL stores users/roles/session records; learner/guardian/institution profile fields; departments and staff scope; academic marks/attendance/enrolments and document metadata; assessments/answers/drafts and practical evidence; resources/roadmaps/milestones/progress; Mentor documents/chunks/conversations/messages/quotas; consent/referrals/audit/share links/kiosk settings/contact messages. Uploaded bytes reside in configured file storage, not in the database.
7. Mentor retrieval embeds text using local `nomic-embed-text`, compares stored chunk vectors and applies relevance filters. Generation uses local `qwen2.5:3b`; output validation and deterministic summaries precede persistence and display.
8. Progress updates save explicit activity and assessment evidence. New evidence/profile/resource changes can regenerate a roadmap version while retaining archived views and reusable resource progress. Reports keep activity, self-report and measured performance separate.
9. QR links contain an opaque token; only its hash is stored. Shared responses are redacted, expire and can be revoked. Faculty reports require appropriate scope and consent.
10. Operational routes report API/database/Mentor readiness and kiosk heartbeat state. Email delivery, Google authentication and browser voice are separate optional integrations; they do not provide AI fallback.

The application is single-tenant. PostgreSQL primary, development and test databases are separate. Alembic defines schema evolution; the current primary revision is `d4f901b36708`. The old architecture document's 36-table diagram predates later learner/practical-evidence additions; the fresh integrity JSON records the current public table/column inventory.

## All user journeys

**Super Admin:** sign in through `/staff/login`; change a temporary password if required; open the platform overview; provision administrators and faculty; grant administrator permissions; configure the institution, departments and faculty scope; manage learners/content/imports/verification/support/kiosks and audit access according to the portal. Sign out. This operates one institution per deployment, not a multi-college SaaS control plane.

**College Admin:** receive a provisioned staff account; sign in and change the initial password; see only granted administration areas. Review learner association/documents, manage learners, import approved academic data, provision faculty where allowed, configure departments/kiosks where allowed, manage content and support, inspect audit records where granted. An admin cannot provision other administrators merely by holding faculty-provisioning permission.

**Faculty or Staff:** sign in with the faculty role and complete any password change. Access the scoped learner roster, evidence verification and practical-evidence queues; approve/reject with recorded reasoning and coding test counts where required; handle permitted referrals and consent-shared reports; view privacy-suppressed academic aggregates. Faculty access is constrained by assigned departments and referral rules, not unrestricted student data access. Generic staff powers are represented by faculty/admin roles and grants.

**College Student:** register/verify or use configured Google login; select college category; complete institution/programme/year and goals; request institution association and upload evidence; staff verifies it. Permit academic-record use to access imported/synthetic-labelled academic analytics. Take assessments, review skill gaps/careers, generate a roadmap, use resources and report progress. Ask the Mentor questions, revisit saved conversations, submit practical work for review, inspect reports and share a limited roadmap or request human support. Export data or use the separately confirmed deletion flow if desired; neither was invoked here.

**School Student:** register and select school category; supply class/subjects/interests and age band; request guardian confirmation when under 18. Guardian consent gates AI Mentor and other sensitive sharing features. Access category-aware dashboard, available assessments/resources/roadmap and contextual guidance; save learning activity and revisit it. School-category support does not imply a complete board-specific syllabus, school SIS or classroom LMS.

**Independent Learner:** register and select independent category; skip mandatory college/school fields; enter learning goals, interests, experience and available time. Take available assessments, choose a target role, receive resource recommendations/roadmap, use chat guidance, submit eligible practical evidence and track activity. Academic marks may legitimately be absent; the system must not treat missing records as zero or invent institutional results.

**Shared campus journey:** approach kiosk welcome screen, choose language, read notice/consent, authenticate as a student, review allowed academic summary, ask Mentor questions, open roadmap/report, create a temporary QR link and end the session. Idle timeout also clears the kiosk session. Physical proximity wake and OS lockdown remain pending.

## AI Mentor teaching and saved progression

1. A learner creates or reopens an owned conversation. A send checks guardian consent, database-backed quota and conversation ownership; turns are serialized with a row lock.
2. The service classifies the question as general, personal/academic, skills, career, platform, protected or out-of-scope. Short follow-ups can inherit the preceding personal intent. Retrieval can prepend the preceding user question to preserve the topic.
3. It loads category/language-aware context, authorized profile facts, deterministic skill/academic summaries and relevant approved knowledge. Protected requests and detected time-sensitive salary/jobs/exams/version questions receive fixed responses without a model call.
4. For generated teaching, the prompt contains instructions, facts, selected source chunks and recent history within a context budget. At most 12 recent messages are initially loaded; history can be further trimmed to fit. Persisted full history is not unlimited model memory.
5. Ollama is prompted to give a direct answer, use an analogy and small example for new concepts, trace code step by step, and offer a simpler alternative explanation plus a short practice question when the learner is confused. Exercise help should start with a hint; explicit code-writing requests should get working code first. Language checks may trigger a fresh retry. These are prompt instructions, not an enforced universal explanation-example-quiz-mastery state machine.
6. Grounding checks validate citations, URLs, profile/skill/academic claims, acronym claims and detected false premises. Application-written academic notices/records and skill summaries anchor the answer. Removed model sentences can leave awkward prose; heuristics do not guarantee semantic correctness.
7. Successful user/assistant message pairs, citations and context/response metadata are committed. Failures roll back the message pair. The UI can fetch saved history later. Conversation text itself does not increase a learner's measured proficiency or complete a course.
8. Learning progression is stored separately: assessment attempts/answers, reviewed practical evidence, resource percentages/time/completion, milestones, roadmap versions/review dates and feedback. Resource completion is explicitly self-reported activity. Proficiency uses deterministic rubric v2 evidence, including freshness, difficulty, retake windows and reviewed practical work.
9. Roadmaps choose high-priority skill gaps and eligible resources, create reassessment tasks for unknown levels, estimate sequential weeks from available hours and archive superseded versions. This supports resumable resource learning but does not offer automatic lesson unlocking, graded conversational quizzes, persistent lesson mastery or a complete course syllabus.

## Local AI and cloud dependency verification

`mentor_provider.get_provider()` selects only `ollama`; paid provider names are rejected and other nonempty values fail configuration. URL validation permits only local hostnames, rejects remote hosts, and HTTP redirects are disabled. Native `/api/chat` and `/api/embed` calls use the configured local models. A legacy local OpenAI-compatible class remains in the file but is not selectable through the provider factory; its name is not evidence of a paid API dependency.

The Local suite checks actual provider/model/embedding identity, contacted HTTP hosts and an offline simulation using an unused local port. It does not stop the real Ollama server. Its exact result is in the companion evaluation report. No paid AI key or hosted inference fallback is required by this application path. An unavailable local engine returns an explicit error.

This conclusion applies to Mentor inference and embeddings. Browser Web Speech may use vendor cloud processing; Google login and configured SMTP also involve external services. Therefore the entire product cannot be described as fully offline or entirely cloud-free. The host audit is scoped to application HTTP calls, not all operating-system traffic.

## Primary database integrity

All three evaluators force the database name to local `trialshopy_dev_db`. No destructive database operations, migrations, commits to version control, pushes or deployments were performed in this continuation. Evaluations legitimately create/use development fixtures, conversation messages and request counters.

`backend/scripts/audit_primary_readonly.py` reads primary schema/row fingerprints inside an enforced REPEATABLE READ, READ ONLY transaction and writes only an evidence JSON file. The initial check matches the existing 14:48 primary snapshot exactly and finds revision `d4f901b36708`. The final comparison is recorded in `docs/primary-integrity-after-2026-11-24.json` and compared with the before snapshot. Equal hashes establish equal observed table contents and columns at those snapshots, not a forensic proof that no other process ever wrote and reverted a value between them. Historical backup records show that primary migrations happened before this continuation; this report does not claim the database has never been modified.

**Earlier result (superseded):** checks at 18:15:18 and 18:27:40 IST matched the 14:48 baseline across all 40 data-table fingerprints.

**Fresh result (19:37:23 IST, `docs/primary-integrity-fresh-2026-11-24.json`): the primary database does NOT match the 14:48 baseline.** Revision `d4f901b36708` is unchanged, and the transaction was verified `transaction_read_only = on`. Four tables differ: `mentor_conversations`, `mentor_messages`, `mentor_requests` and `refresh_sessions`. The 19:16 IST check (`primary-integrity-remediation-before-2026-11-24.json`) already showed the same four tables. The other 36 data tables match.

**Exact changed rows.** Baseline rows were extracted from the verified 14:48 dump with `pg_restore --data-only` into a local file. Current rows were read with `COPY … TO STDOUT` inside a READ ONLY transaction. Nothing was written to the database. Every row compared:

| Table | Change | Row | Timestamp (IST) | Owner |
|---|---|---|---|---|
| `refresh_sessions` | 1 added (24 → 25) | `cd4730f2…` | created 18:57:39.42, expires 1 Dec, not revoked | real account `a87ebd99…` |
| `mentor_requests` | 1 added (33 → 34) | `0fff3f48…` | 19:02:25.89 | same account |
| `mentor_messages` | 2 added (66 → 68) | `ece49e49…` (user: "next"), `f44ce13f…` (assistant: Next.js explanation, 1 citation, target role AI Engineer) | 19:02:34.20 | same account, conversation `2005abf0…` |
| `mentor_conversations` | 1 updated (5 → 5) | `2005abf0…` "Learning conversation" | `updated_at` 14:28:02 → 19:02:34 | same account |

No rows were removed, and no other column of any existing row changed. The synthetic student (Aarav) and the other two accounts have no changes.

**Likely source: normal application activity by the real account through the local dev stack.** The evidence:
1. The rows are exactly what one sign-in followed by one Mentor turn produces through the API: a session, a quota/request row, a user and assistant message pair, and a conversation `updated_at` bump.
2. The 14:31 session was left unrevoked. Refresh rotation revokes the old session, as it did at 14:01 → 14:31, so the 18:57 session comes from a new password sign-in, not a token refresh.
3. The same conversation had the same user message ("next") at 14:28, earlier in a learner's Python thread.
4. No test, evaluation or script in the repository references this account or its id. All three evaluators hard-force `trialshopy_dev_db` and run in process. Pytest is limited to `trialshopy_test_db`. The only processes that reach `trialshopy_db` through the API are the user's `uvicorn` on :8000 (backing `next dev` on :3000).
5. The evaluation runs started later (live at 19:13:18) and wrote to `trialshopy_dev_db`.

**Unresolved:** the database cannot show *who* operated the browser at 18:57–19:02. Third-party desktop-automation processes were also running on the host from 18:12 and 18:44 IST, so human use cannot be proven from this evidence. The changes are attributable to the application itself, acting for the real account; they are **not** attributable to any Trialshopy test or evaluation. Nothing was restored, deleted or migrated.

A closing read-only check at 19:48:43 IST (`docs/primary-integrity-final-2026-11-24.json`) is identical to the 19:37 snapshot in every table fingerprint and the column inventory. The code/doc changes, test runs and post-fix evaluation in this pass (dev and test databases only) left the primary unchanged after 19:37.

## Documentation and evidence locations

Created for this continuation:

- `docs/FINAL_REPORT_2026-11-24.md` — architecture, roadmap, module states, user journeys, teaching workflow and release gates.
- `docs/AI_EVALUATION_RESULTS_2026-11-24.md` — exact completed run summaries and every failed case, with full answers.
- `backend/docs/evaluations/*2026-11-24-completion.json` and matching logs — final raw evaluation evidence.
- `docs/primary-integrity-before-2026-11-24.json` and `docs/primary-integrity-after-2026-11-24.json` — read-only database fingerprints and schema inventory (18:15 / 18:27 IST).
- `docs/primary-integrity-remediation-before-2026-11-24.json` (19:16 IST) and `docs/primary-integrity-fresh-2026-11-24.json` (19:37 IST) — read-only checks showing the four changed tables.
- `backend/docs/evaluations/*-2026-11-24-remediated.json|log|exit.txt` — authoritative 19:13 run; `local-2026-11-24-remediated.rescored.json` — corrected-matcher re-score of the stored local answers; `live-2026-11-24-postfix-baseline.json` — supplementary post-fix check.
- `backend/scripts/audit_primary_readonly.py` — reproducible read-only integrity check.
- `backend/scripts/build_completion_report.py` — reproducible rendering of the saved evaluation summaries and case ledger.
- `docs/completion-evidence/` — preserved preceding runner/test logs, including the original Local encoding crash.

Existing documentation retained: `README.md`, `API_DOCUMENTATION.md`, `PROJECT_ARCHITECTURE.md`, `PROJECT_COMPLETION_MASTER_CHECKLIST.md`, `PROJECT_FINAL_AUDIT.md`, `DEPLOYMENT_GUIDE.md`, `SECURITY_AND_PRIVACY.md`, `KNOWN_LIMITATIONS.md`, `TESTING_GUIDE.md`, `FRONTEND_UI_UX_AUDIT.md`; nine decisions in `docs/adr/`; backend onboarding/intelligence/assessment/skill-gap/career/resource/progress/RAG/Ollama documents and SQL migration previews in `backend/docs/`. These were not all created or refreshed in this continuation; dated historical assertions remain historical.

## Remaining production readiness tasks

1. Resolve the remaining AI failures without weakening the acceptance checks: the local Hinglish skill-gap timeout (cause unresolved) and its misrouted follow-up, repeated re-explanations, the wrong `review-return` explanation and broken generated code in passing Hindi/Hinglish answers. Rerun the full suites to confirm the near-repeat fix and the corrected local matcher, and run controlled warm/cold and concurrent benchmarks. Require repeat stability and human review of factual explanations, completeness and Hindi/Hinglish quality.
2. Validate real curriculum/assessment/resource content and faculty-approved analytics/rubric thresholds. Complete institutional SIS/LMS/SSO integration if required for the pilot; disable synthetic data in the real-data environment.
3. Validate guardian/academic consent, notices, retention, deletion/export and faculty disclosure boundaries with the institution. Establish storage/backup retention and review uploaded-file malware handling.
4. Harden production authentication/session storage and CSP, verify least-privilege runtime credentials are actually used by the deployed launcher, externalize secrets and implement shared/proxy limits for multi-worker operation.
5. Run current Python and JavaScript dependency security checks in the release environment, resolve applicable findings and review deprecations. Existing historical audits are not a permanent clean bill of health.
6. Perform real microphone/read-aloud, native Hindi review, PDF shaping/font, keyboard/screen-reader, automated accessibility, phone/tablet and real QR acceptance tests. Validate kiosk hardware, privacy, idle behavior, OS lockdown and recovery.
7. Provision hosting and TLS only under separate deployment authorization; establish scheduled encrypted backups, tested restores, monitoring/alerts, health probes, capacity tests and incident/rollback procedures.
8. Define pilot success metrics, support ownership and a release checklist tied to evidence. Keep missing multi-tenancy, full course sequencing and advanced careers out of release claims unless implemented and independently accepted.

No production-ready declaration is made.
