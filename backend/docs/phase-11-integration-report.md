# Phase 11 integration and system verification

Date: 19 November 2026 (Asia/Calcutta). Project: `E:\Trialshopy-AI-Mentor`.

## Outcome and verification boundaries

**Verification is incomplete; this is not a production-readiness sign-off.**

- Automated PostgreSQL backend suite: **312 passed in 16.38 seconds**, including two new Phase 11 tests. Initial unchanged suite: 310 passed in 17.04 seconds.
- Frontend: **21 tests passed**, TypeScript passed, production build passed (26 generated pages). These are simulated HTTP/hook tests, not browser E2E tests.
- Live application database: read-only connection verified; current revision is `b64b151be195`, four revisions behind head. Eighteen model tables are absent. No application migrations or application test data were applied.
- Live AI provider: unavailable. `MENTOR_PROVIDER`, `MENTOR_API_KEY`, `MENTOR_MODEL`, and `MENTOR_EMBEDDING_MODEL` are absent in the loaded backend configuration. No live LLM calls were made.
- Manual browser verification: **not performed**. No claim is made that a browser completed the workflow against a running HTTP backend.
- Full lint fails on two pre-existing auth-page errors; working-tree changed-file lint fails on the pre-existing login error.
- Missing capabilities: no student onboarding UI and no learning-resource administration API.

## Preservation and changes

The repository already contained extensive tracked modifications and untracked Phase 1–10 implementation, tests and documentation. All were retained. No reset, checkout, clean, frontend redesign, auth rewrite, dependency update, security relaxation, or migration edit was performed.

Files added by this phase:

- `tests/audit_phase11.py`: read-only database revision, table, column-name, FK-target and index-name audit; configuration presence checks without printing secrets.
- `tests/test_phase11_workflow.py`: chained student workflow and admin catalog/authorization checks, using the existing PostgreSQL rollback fixtures.
- This report.

No verified application-code integration defect was reproduced that required a code change. The missing schema/configuration and absent UI/admin capability are reported as blockers rather than silently repaired. Two errors in the new test harness were corrected: timestamps are compared as typed datetime values (UTC and +05:30 represent the same instant), and the registered-operation inventory uses OpenAPI rather than assuming flat FastAPI route objects.

## A. Database and migration audit

One linear chain, one head, no missing revision dependencies:

| Revision | Change | Application status |
| --- | --- | --- |
| `84dde5c86487` | Roles and users baseline | Applied |
| `f85bbddf0cbb` | Email verification | Applied |
| `083e512f19ae` | Refresh sessions | Applied |
| `9b670994e1f8` | Password reset | Applied |
| `f50b3e7a013e` | Google subject | Applied |
| `b64b151be195` | Student profiles | Current |
| `c731a4e92001` | Intelligence, assessments, evidence | **Pending** |
| `d842b5f03102` | Resources and skill associations | **Pending** |
| `e953c6a14203` | Mentor documents, chunks, conversations, messages, quotas | **Pending** |
| `f064d7b25304` | Roadmaps, milestones, resource progress (Phase 9) | **Pending/head** |

All migration upgrade/downgrade implementations were inspected. Creation order respects referenced tables, and downgrade drops dependent tables before their parents. Indexes attached to dropped tables are removed by PostgreSQL. Downgrade is destructive to the affected feature data; source inspection is not a rollback rehearsal with real data.

The read-only audit found no missing model column names, mismatched FK column/target mappings, or missing model index names in the six existing application tables: `roles`, `users`, `email_verifications`, `refresh_sessions`, `password_resets`, `student_profiles`. This check does not certify all column types, defaults, check expressions or index predicates.

Absent tables: `skills`, `career_roles`, `career_skill_requirements`, `assessments`, `assessment_questions`, `assessment_attempts`, `assessment_responses`, `student_skill_evidence`, `learning_resources`, `resource_skills`, `mentor_documents`, `mentor_chunks`, `mentor_conversations`, `mentor_messages`, `mentor_requests`, `learning_roadmaps`, `learning_milestones`, `student_resource_progress`.

Source checks cover composite assessment/question FKs preventing cross-assessment responses, attempt/user evidence provenance, unique attempt/question and attempt/skill records, indexed ownership FKs, unique profile ownership, unique resource/skill links, roadmap version uniqueness and the partial unique active-roadmap index, milestone ordering, and bounded/consistent progress fields. Existing PostgreSQL tests exercise constraints and ownership, including concurrent assessment submission. These tests use `Base.metadata.create_all` and therefore **do not prove migrations produce the same schema**.

The existing migration validator recognizes baseline drift: the baseline creates both `users_email_key` and a unique email index, while ORM metadata retains the index. That redundancy is visible in source and was left unchanged; previous phase logs are not counted as a new validation run.

**Runtime upgrade/downgrade and fresh migrated-schema drift verification remain pending explicit approval.** Approval was requested for `tests/validate_intelligence_migrations.py`, which creates a UUID-named schema only in `trialshopy_test_db`, upgrades to head, compares metadata, downgrades to the profile revision, re-upgrades, downgrades to base, and removes its schema in `finally`. It was not executed in this phase. Application migration approval remains separate.

## B–E. Automated API and workflow verification

The suite uses real PostgreSQL `trialshopy_test_db`, a FastAPI TestClient dependency override, and outer transactions with savepoints/rollback. The existing concurrency test uses its own disposable schema. No production accounts or synthetic production content were created. Existing tests create test schema tables through ORM metadata, not Alembic.

Existing suites cover authentication/registration, email verification paths, login, refresh rotation/revocation, logout, reset-password paths, mocked Google authentication, onboarding validation/completion, catalog management, assessment lifecycle/grading and concurrency, evidence provenance, skill gaps, career ranking, resource recommendations, Mentor retrieval/limits/provider failures, and roadmap adaptation/history/progress. Student-only and admin permissions, expired/tampered tokens, inactive users, and cross-user ownership are exercised.

The new `test_student_end_to_end` executes these steps in one rollback transaction:

| Requested step | Verified result |
| --- | --- |
| 1. Register/authenticate | Real registration, generated/stored/verified OTP, password login and refresh rotation; email delivery mocked |
| 2. Complete onboarding | Draft PUT followed by completion POST; completed status asserted |
| 3. Retrieve dashboard | All seven API inputs retrieved: user/profile, summary, gaps, careers, resources, attempts/catalog; no dedicated dashboard API exists |
| 4–6. Assessment/results/evidence | Start, submit seven answers, retrieve result, assert 10/10 and two evidence records |
| 7. Skill gaps | Expected remaining target-career gap asserted |
| 8–9. Careers/resources | Nonempty recommendations asserted |
| 10. Roadmap | Generation returns a learning milestone |
| 11. Progress | Start milestone, report 50% and 30 cumulative minutes |
| 12. Completion | Explicit resource completion at 60 minutes, milestone completion, summary count |
| 13–14. Mentor/citations | Admin document ingestion, conversation creation, message, matching source origin and two-message history; fake embeddings/LLM |
| 15. Isolation | Another student gets 404 for private attempt/result/evidence/chat and milestone/resource mutations; own attempt/chat lists remain empty |

Catalog and learning-resource fixtures are intentionally seeded **only inside the test transaction**. The workflow also logs out with the rotated refresh token. This is an API integration test, not a browser test or live SMTP/Google/LLM verification.

Admin verification:

- Skills/careers: new test creates, lists, updates and deactivates through the API, and confirms inactive items disappear from student catalogs. Existing tests cover requirements and validation.
- Assessments/questions: existing tests exercise creation/update/delete, answer validation and immutable questions after the first attempt.
- Knowledge documents: existing tests exercise ingestion, update/versioning, deactivation, retrieval exclusion, failed-reprocessing atomicity and citations with an injected provider.
- The new admin test enumerates every OpenAPI `/admin/` and `/super-admin/` operation, submits it as an ordinary student, and requires 403, including Mentor document mutations.
- **Learning-resource management is absent:** `learning_resources.py` exposes only the student recommendation GET. No registered resource CRUD/skill-association administration API exists. ORM write/validation tests do not constitute admin workflow verification. This needs a separately scoped implementation; no new endpoint was invented here.

## C/F. Frontend integration and quality

Inspected all Phase 10 routes and their shared services/components. Endpoint methods and payloads match the implemented APIs:

| UI | API mapping under `/api/v1` |
| --- | --- |
| Dashboard | `GET /users/me`, `/users/me/profile`, `/learning-progress/summary`, intelligence reports, attempts and assessments |
| Skills | `GET /intelligence/skill-gaps`, `/intelligence/career-recommendations` |
| Assessments/detail | `GET /assessments`, `GET /assessments/{id}`, `POST /assessments/{id}/attempts` |
| Attempt/result | `GET /users/me/assessment-attempts/{id}`, `POST .../{id}/submit`, `GET .../{id}/result` |
| Resources | `GET /intelligence/learning-resources` |
| Roadmap | Summary/history GET, roadmap POST, milestone PATCH, resource progress PUT, explicit resource-completion POST |
| Mentor | Conversation GET/POST and message GET/POST |

The frontend preserves string/boolean answers (including false), nullable measured levels, decimal string/number values, backend scores/rankings, cumulative minutes, and citation fields. Read lists request all server pages. Dashboard statistics and recommendations come from APIs; no hardcoded fake dashboard performance data was found.

The shared session client attaches bearer credentials, coordinates concurrent refresh, retries once after 401, and clears an invalid session. Existing tests cover account changes during refresh, logout during rotation, storage choice, expiry, and avoiding refresh on 403/public-login failures. DashboardShell gates child rendering, redirects missing sessions, and keys children by session identity. Authorization remains enforced by the backend.

Loading/retry/error/empty states are present. Only profile 404 becomes an absent profile; other failures remain errors. Mutation errors are visible. Assessment submission reconciles after a lost response; chat refreshes history after a failed send. Archived roadmap versions are read-only. External citation/resource links allow HTTP(S) only. Browser rendering, accessibility, responsive layout, real network/CORS behavior and actual session refresh timing remain manually unverified.

Quality results:

- `npm.cmd test`: 21/21 passed.
- `npx.cmd tsc --noEmit`: passed (also passed inside production build).
- `npm.cmd run build`: passed.
- `npx.cmd eslint src/app/dashboard src/components/student src/lib/student-api.ts src/lib/student-types.ts tests`: passed.
- ESLint on current tracked/untracked changed frontend JS/TS files: failed on pre-existing `src/app/login/page.tsx:26`, `react-hooks/set-state-in-effect`.
- `npm.cmd run lint`: same login failure plus pre-existing `src/app/reset-password/page.tsx:23`, same rule. Both were documented before Phase 11 and were not changed.
- `git diff --check`: passed, with Git LF/CRLF normalization warnings.

## Commands executed

Commands below used PowerShell. Backend Python required approved execution outside the sandbox because the sandbox could not access the venv's base interpreter (initial attempt reported `No Python`). No environment-file contents or credentials were printed.

From project root: `Get-Location`; `git status --short` (initially rejected by Git ownership check); `git -c safe.directory=E:/Trialshopy-AI-Mentor status --short`; `rg --files` with configuration/test/document filters; `Get-ChildItem`; targeted `Get-Content` and `rg` inspections of migrations, models, routes, schemas, services, tests, frontend pages, and `frontend/AGENTS.md`; `git -c safe.directory=E:/Trialshopy-AI-Mentor diff --check`. Per-command safe-directory configuration was used; global Git configuration was not changed.

From `backend`:

```powershell
../backend-venv/Scripts/python.exe -m alembic current
../backend-venv/Scripts/python.exe -m alembic heads
../backend-venv/Scripts/python.exe tests/audit_phase11.py
../backend-venv/Scripts/python.exe -m pytest -q -p no:cacheprovider --tb=short
../backend-venv/Scripts/python.exe -m pytest tests/test_phase11_workflow.py -q -p no:cacheprovider --tb=short
```

The full suite ran before additions (310 passed) and after new-test corrections (312 passed). Targeted runs exposed the two test-harness assumptions described above; these were not application failures.

From `frontend`:

```powershell
npm.cmd test
npx.cmd tsc --noEmit
npm.cmd run lint
npm.cmd run build
npx.cmd eslint src/app/dashboard src/components/student src/lib/student-api.ts src/lib/student-types.ts tests
```

Changed-file lint used `git diff --name-only` plus `git ls-files --others --exclude-standard`, selected frontend `.ts/.tsx/.js/.cjs/.mjs` paths, removed the `frontend/` prefix and passed the resulting array to `npx.cmd eslint`. No frontend source files were modified in Phase 11.

## Exact remaining manual acceptance procedure

1. Use an isolated local/staging database and test mail inbox, never production test data. Obtain explicit approval before applying any pending migrations. First run the disposable migration validator, if approved, from `backend`: `../backend-venv/Scripts/python.exe tests/validate_intelligence_migrations.py`. Review its drift output. Separately approve application/staging migration execution before running `../backend-venv/Scripts/python.exe -m alembic upgrade head` against that approved target. Recheck `alembic current` and the audit script. Do not downgrade the application database for testing.
2. Privately configure the backend database, JWT, SMTP/Google settings and approved frontend origin. Set frontend `NEXT_PUBLIC_API_URL=http://localhost:8000` (the origin, without `/api/v1`) and backend `FRONTEND_ORIGINS=http://localhost:3000` for local acceptance. Set Mentor provider/key/model/embedding-model only on the backend for live provider tests. Do not paste keys or session tokens into reports.
3. Start backend from `backend`: `../backend-venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`. Start frontend from `frontend`: `npm.cmd run dev`. Open `http://localhost:3000` and `http://localhost:8000/docs`. Confirm `/health` returns 200, but do not treat health as a schema/provider readiness check.
4. In `/register`, create isolated student A with a test inbox, receive the real email, verify in `/verify-email`, and sign in at `/login`. Registration mail and Google sign-in must be recorded separately from mocked tests. Navigate explicitly to `/dashboard` (login currently redirects to `/`).
5. **Onboarding UI is absent.** In backend Swagger authorize with A's email/password using the existing OAuth token endpoint. Call `PUT /api/v1/users/me/profile/draft` with `{"education_level":"Graduate","experience_level":"Fresher","target_role":"Software Engineer","learning_goal":"Build an API","weekly_learning_hours":8}`, then `POST /api/v1/users/me/profile/complete`. Use the exact name/slug of a curated active career instead if different. Expect completed status. Refresh the dashboard and verify this profile and its empty/evidence states.
6. As an isolated admin in a separate API client/session, create an approved skill at `POST /api/v1/admin/skills`, career at `/admin/careers`, and requirement at `/admin/careers/{id}/requirements`. Create an assessment at `/admin/assessments` and at least three questions for the same skill at `/admin/assessments/{id}/questions`. Use beginner difficulty and a required skill level above the assessment's achievable measured level so a gap remains. Confirm ordinary students receive 403 for each operation. Use Swagger's schemas for required fields and retain IDs privately.
7. Learning-resource setup cannot currently be completed through an admin API. Stop and record this blocker unless the isolated environment already has approved curated resources associated with the skill. Do not compensate by inserting invented production content. The automated test already supplies isolated resource fixtures for the API workflow.
8. In `/dashboard/assessments`, open the assessment, start it, answer single-choice and true/false questions, and submit once. Verify the result score/evidence and `/dashboard/skills` match backend responses. Reopening a completed attempt must show a result link; another submission must return 409. Reloading an unsubmitted attempt currently loses local answer selections; record this known limitation.
9. Check `/dashboard/skills` career explanations and `/dashboard/resources` titles, URLs, difficulty, duration and access information against API responses. Check empty/no-profile/no-evidence states with a separate fresh account; unknown proficiency must stay unknown.
10. In `/dashboard/roadmap`, generate the roadmap, start a learning milestone, report 50% and 30 minutes, refresh, then explicitly mark its resource complete with 60 cumulative minutes. Confirm completion and summary hours; confirm milestone completion. Skill evidence must not increase merely from reporting resource completion. Verify archived versions are read-only after profile/evidence-driven adaptation.
11. With live Mentor configuration present, admin POST `/api/v1/mentor/admin/documents` using an approved test document (`title`, `origin`, `content`, `is_active`). Verify update increments version and DELETE deactivates. Never upload private user material as a test source.
12. In `/dashboard/ai-tutor`, create a conversation, ask a question supported by the approved source, and inspect citation title/origin/version/text. Refresh history and verify it persists. Repeat after document deactivation and verify excluded sources are not newly retrieved. Record live provider model/result separately; fake-provider success does not satisfy this step.
13. Register/verify/login student B in a separate browser profile. Request A's attempt/result/evidence/chat IDs and mutate A's milestone/resource via B's authorized API client: expect 404, while B's own history excludes A's data. Try all admin operations as B: expect 403. Do not share browser storage between profiles.
14. Exercise loading with network throttling, offline errors/retry, validation 422, forbidden 403, missing record 404, expired session refresh, failed refresh redirect, logout, and account switching. Check the same navigation at desktop and mobile widths. Verify no private UI remains after logout and no unexpected CORS/network errors appear. Do not export unredacted network traces.
15. Run the production frontend with `npm.cmd run build` then `npm.cmd start` and repeat the smoke workflow. Record browser/version, environment, timestamp, observed status codes and redacted evidence. Remove only the explicitly created isolated acceptance environment/data according to its approved lifecycle.

## Remaining blockers

Pending migration approvals/runtime round-trip; application schema behind head; missing live Mentor configuration; missing onboarding UI; missing admin resource management; two existing lint failures; live SMTP/Google/LLM and browser/network/CORS verification not performed. Automated checks do not establish deployment security, capacity, backup/restore readiness, or production readiness.
