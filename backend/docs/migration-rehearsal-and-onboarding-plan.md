# Migration rehearsal and onboarding plan

19 November 2026, Asia/Calcutta. Production migration is awaiting explicit approval. No application or authentication code was changed; onboarding remains a plan.

## 1. Backup and restore

The repository contained Phase 7/8 schema-validation logs and the Phase 11 report, but no discoverable backup archive or verified restore report. The older Phase 8 rehearsal ended at e953c6a14203 and did not restore application data.

A new PostgreSQL custom-format backup was taken using pg_dump 17 and an exported, read-only repeatable-read snapshot. Row fingerprints were computed from that same snapshot, avoiding comparison races with live writes. Credentials were passed through child process environment variables, not command arguments or reports.

Verified archive:

`E:\Trialshopy-AI-Mentor\backend-venv\migration-backups\mentor_rehearsal_42364146b64146c9\application.dump`

- Size: 16,475 bytes.
- SHA-256: `691648bd914ecf62875d4c6ba20d23277efdae0205391806063f683467673224`.
- Directory ACL: executing user and SYSTEM; inherited access removed. Stored under an already Git-ignored directory. This is a sensitive local operational artifact, not a source file.
- Archive catalog read successfully; full restore completed with `pg_restore --exit-on-error --single-transaction` into newly created database `mentor_rehearsal_42364146b64146c9`.
- Restored row counts and SHA-256 fingerprints matched every source public table, including Alembic revision. Column definitions, defaults, indexes and constraints matched the source before migration.

| Existing table | Restored rows | Preserved after migration and tests |
| --- | ---: | --- |
| users | 3 | Yes, full-row fingerprints |
| roles | 3 | Yes, full-row fingerprints |
| student_profiles | 1 | Yes, full-row fingerprints |
| refresh_sessions | 12 | Yes, full-row fingerprints |
| email_verifications | 0 | Yes |
| password_resets | 0 | Yes |

This verifies logical recovery on the current PostgreSQL cluster, not recovery onto a new server with missing cluster roles, tablespaces or infrastructure. Cluster globals and point-in-time recovery were not rehearsed. The archive is local and not an off-host disaster-recovery copy; preserve it outside the virtualenv lifecycle before removing/rebuilding that environment.

## 2. Migration rehearsal

All four upgrades completed on the restored database:

`b64b151be195 -> c731a4e92001 -> d842b5f03102 -> e953c6a14203 -> f064d7b25304`.

Verification passed:

- 24 application tables plus alembic_version; all 18 previously missing feature tables present.
- 190 columns, 98 constraints and 73 indexes across public tables, including migration metadata.
- No ORM schema drift with column types and server defaults included. Foreign keys, unique constraints and indexes were compared by Alembic; server-normalized CHECK definitions were additionally compared against a separate ORM-created reference schema. All catalog constraints were validated and all indexes valid/ready.
- Original table schema definitions and all original application records remained identical. Source revision remained `b64b151be195` after the run.
- **311 tests passed, 1 deselected, 1 warning, in 13.25 seconds**. Coverage includes auth, onboarding, assessment execution, intelligence, resources, Mentor, learning progress and the Phase 11 chained workflow.

Tests ran inside a separate freshly Alembic-migrated schema within the restored database. Restored public records were not used as test fixtures. The runner disabled the fixture's ORM create_all behavior so tests could not silently repair missing migrated tables. The only ORM-created schema was the separate reference schema used to compare CHECK definitions.

The concurrency test was explicitly excluded: it hardcodes trialshopy_test_db and uses ORM table creation in its own schema. It was not redirected to that existing database or counted as a migrated-schema pass. The warning is pytest's already-imported anyio assertion-rewrite warning.

Harness corrections during rehearsal:

1. Accept zero drift as well as the older report's redundant users_email_key constraint; the restored source has zero drift.
2. Bind both pytest conftest module import paths to the isolated engine.
3. Reuse the baseline migration's seeded roles when existing test fixtures attempt to create them. No seeded or restored records were deleted. This matters because the existing suite assumes ORM-created, initially empty tables.

Four UUID-named rehearsal databases and private backup directories were retained, including three diagnostic attempts. No database reset, downgrade, cleanup or application-record deletion was performed. The final passing database is the one named above. Logs and results.json are beside its archive. The repeatable runner is `backend/tests/rehearse_restored_database.py`; it creates a new isolated database on every invocation and never migrates its configured source.

## 3. Production command — NOT EXECUTED

Explicit user approval is required before the upgrade below. This pause is required by the task, not by a skill or automatic approval rejection.

Preflight, from PowerShell:

```powershell
Set-Location 'E:\Trialshopy-AI-Mentor\backend'
& '..\backend-venv\Scripts\python.exe' -c "from app.core.database import engine; print('Target:', engine.url.host, engine.url.port, engine.url.database)"
& '..\backend-venv\Scripts\python.exe' -m alembic current
& '..\backend-venv\Scripts\python.exe' -m alembic heads
```

Confirm the intended production target privately, current revision b64b151be195, and sole head f064d7b25304. Shell DATABASE_URL overrides .env; do not assume the working directory proves the target. If migrations or schema changed since rehearsal, stop and reassess. Take a fresh verified backup if application writes have occurred since this snapshot. Use a maintenance window or quiesce writes for meaningful before/after data comparisons and allow for DDL locks.

Exact pinned upgrade, only after approval:

```powershell
Set-Location 'E:\Trialshopy-AI-Mentor\backend'
& '..\backend-venv\Scripts\python.exe' -m alembic upgrade f064d7b25304
if ($LASTEXITCODE -ne 0) { throw 'Migration failed; stop and inspect before continuing.' }
& '..\backend-venv\Scripts\python.exe' -m alembic current
& '..\backend-venv\Scripts\python.exe' tests/audit_phase11.py
& '..\backend-venv\Scripts\python.exe' -m alembic check
```

Post-upgrade acceptance:

1. Require f064d7b25304, no missing tables/columns/FK targets/index names in the audit, and no unexplained Alembic drift. Note that the audit and alembic check alone do not inspect every CHECK expression; use the rehearsal's catalog checks for equivalent comprehensive verification.
2. Compare all pre-existing table counts and full-row fingerprints against the immediate pre-upgrade snapshot while writes remain quiesced. Preserve users, roles, profiles and sessions exactly.
3. Verify all expected FK/unique/CHECK constraints and the partial unique uq_roadmap_active index; no invalid indexes or unvalidated constraints. Expected public catalog totals for this exact schema are recorded above.
4. Using an authorized existing student session, perform read-only requests to assessments, own assessment attempts, learning-progress summary and profile. Missing profile remains a legitimate 404; schema-backed requests should no longer return missing-relation 500s. Do not create production test accounts or seed invented content.
5. Resume traffic only after verification. If migration fails, inspect transaction/revision state. Do not run destructive downgrade or restore over production automatically; recovery requires a separately reviewed target and plan. No downgrade was needed for this additive rehearsal.

## 4. Existing routes and implementation plan

### Existing frontend

- `/register`: email registration routes to `/verify-email`; Google registration saves the existing session and routes to `/`.
- `/verify-email`: successful OTP verification routes to `/login?verified=true`.
- `/login`: password and Google login save sessions and route to `/`.
- `/dashboard` and nested `/skills`, `/assessments`, `/assessments/[id]`, `/assessments/attempts/[id]`, `/assessments/attempts/[id]/result`, `/resources`, `/roadmap`, `/ai-tutor` are implemented.
- No `/onboarding` route or profile form exists.
- `src/app/dashboard/layout.tsx`: DashboardShell waits for watchSession before rendering children, redirects absent sessions to login, and keys children by session identity. It does not check profile completion or student role.
- `src/lib/auth.ts`: getSession/saveSession/validateSession/watchSession/refreshSession/logout provide storage, refresh rotation and lifecycle handling. Reuse these unchanged.
- `src/lib/api.ts` and `http.ts`: authenticated API transport, coordinated refresh/retry, ApiError including original response data. Reuse them.
- `src/lib/student-api.ts`: profile GET maps only HTTP 404 to null; other failures propagate. No profile save/completion helpers exist.
- `src/lib/student-types.ts`: Profile is currently only a display subset of the backend response.
- `src/components/student/ui.tsx`: Card, Loading, Failure, input/button styling and query helpers; `reports.tsx` supplies dashboard report rendering. GoogleAuthProvider and existing Google handlers remain in use.

### Existing backend contract

All paths are under `/api/v1/users` in `app/api/v1/users.py`.

| Method/path | Existing behavior | Proposed usage |
| --- | --- | --- |
| GET /me | Authenticated user; response currently omits role | Existing identity validation |
| GET /me/profile | Own profile or 404 | Authoritative onboarding status |
| PUT /me/profile/draft | Upserts own draft; 201 on creation, otherwise 200; partial fields supported | Save and resume |
| POST /me/profile/complete | No request body; validates persisted profile; 404 absent, 422 incomplete; idempotent completion | Finish onboarding |
| POST /me/profile | Create, 409 if already exists | Not needed by proposed UI |
| PUT /me/profile | Full replacement of editable fields | Not needed by proposed UI |
| PATCH /me/profile | Partial update | Not needed by proposed UI |
| DELETE /me/profile | Delete own profile | Not needed by proposed UI |

Draft upsert eliminates any need for an extra create call. Backend serializes writes per user, enforces one profile per user and protects server-owned fields. A valid edit to a completed profile preserves completion; invalidating a required field returns it to in_progress.

### Precise proposed changes, not implemented

1. Add a reusable student access gate, shared by dashboard layout and the new `/onboarding` route. Wait for watchSession, then authenticated identity/profile reads. Render only a loading/error screen until resolved; do not mount dashboard children or fire their requests early. Discard stale responses on account changes/unmount; clear state on logout. Avoid relying on local profile flags.
2. Keep registration and OTP transitions intact. Change only the successful password/Google post-session destination to `/dashboard`, including the Google registration handler. The shared gate then sends missing/incomplete students to `/onboarding`. Do not alter Google credential handling, saveSession, remember-me behavior, refresh or OTP logic.
3. Gate rules: profile 404/null or not_started/in_progress means onboarding; completed means dashboard. Onboarding redirects completed students to dashboard without saving a blank draft. Unknown/malformed status is an error, not presumed completion. Session 401 follows existing refresh/login behavior. A 403 shows forbidden, without a redirect loop. Network/5xx errors show Retry and never imply a missing profile.
4. Extend Profile with user_id, qualification, current_year, experience_level, preferred_learning_style, bio and profile_completed_at; type statuses explicitly. Add typed draft and completion helpers to studentApi using exactly the methods above. No new backend endpoint.
5. Build an accessible profile form using existing components. Required to complete: education_level (max 50), experience_level (50), target_role (150), learning_goal (2000), weekly_learning_hours (integer 1–168). Drafts permit missing fields and 0–168 hours. Optional fields: qualification (100), institution (255), field_of_study (150), current_year (30), preferred_learning_style (50), bio (2000). Trim strings; send null to clear optional fields; omit untouched fields; never send empty strings, server status, owner IDs or timestamps. Do not invent enum restrictions for free-text backend fields. Exact active career name/slug improves target-role matching.
6. Provide explicit Save draft and Complete actions. Serialize mutations and disable duplicate submissions. Complete must await successful PUT draft, then POST complete with no body. Redirect only after the returned profile is completed; invalidate any gate cache. If completion's response is lost, GET profile to reconcile before retrying; completion is idempotent. Do not overwrite a returned completed state with stale draft responses.
7. Populate saved drafts on entry; preserve unsaved form input after validation/network errors. Parse ApiError.data.detail 422 locations into field errors, include an accessible summary and focus the first invalid field. Show saving/saved/completing state and recoverable retry messaging. Never automatically treat a failed save as successful completion.
8. Future tests: absent/draft/completed profile gates; direct dashboard and onboarding entry; no protected content while unauthenticated/checking; password and both Google entry paths; reload/resume; 201/200 draft handling; all validation bounds; failed/lost completion response; 401 refresh, 403, 404, 422 and network errors; logout/account switching; completed users never loop. Run existing auth/frontend suites unchanged, TypeScript/build and browser desktop/mobile acceptance after implementation. Read frontend/AGENTS.md and the installed Next.js guides before writing frontend code.

### Student-role authorization recommendation

Every current profile handler uses get_current_user, which checks token and active user but does not require student role. Thus active admins can currently operate their own student profiles. Existing require_student in app/core/permissions.py already expresses the intended policy used by other student APIs.

Recommend applying require_student to GET/POST/PUT/PATCH/DELETE profile plus draft and complete, with explicit 403 tests for admin/super_admin and no-role users. Keep GET /users/me generally authenticated. This is a proposed, narrowly scoped authorization change, not an authentication rewrite, and has not been applied.

Password/Google login responses include role, but GET /users/me's UserResponse does not. Session role can help avoid sending known admins to onboarding; it is not authoritative authorization. Once profile endpoints enforce student role, their 403 is the server authority. Optionally expose the existing role additively on /me for current role-aware navigation; that requires an explicit response-schema change and should not be assumed by the frontend plan. Unknown roles must not be treated as student by default. No unimplemented admin frontend destination should be invented.

## 5. Dashboard integration gaps

- Schema failures remain on the source until the approved migration executes.
- Missing/incomplete profile only displays a dashboard notice today; there is no onboarding action or guard.
- Login and Google success currently return to the public home page.
- Dashboard data is integrated through individual user/profile, progress, gaps, careers, resources, attempts and assessment requests; no new dashboard endpoint is required.
- Migration creates schema only: skills/careers/assessments/resources still need approved curated content for meaningful recommendations. Resource administration API is absent.
- Live browser verification remains pending, including CORS, refresh timing, responsive layout, accessibility, logout/account switching and the production build workflow. This rehearsal used API tests, not a browser.
- Live SMTP, Google provider and Mentor provider were not exercised. The Phase 11 report records missing Mentor configuration; configuration was not changed or newly certified in this task.
- Phase 11 records two existing hooks lint errors in login/reset-password and loss of unsaved assessment answers on reload. These were not changed or rerun here. Prior frontend test/build results are historical, not new results from this rehearsal.

## 6. Remaining risks and scope

Production upgrade approval, onboarding implementation, role enforcement decision and browser acceptance remain outstanding. A successful migration rehearsal is not full production readiness. Concurrency behavior on the migrated schema remains unverified by this run. Restore proof covers the current cluster; off-host retention and cluster-level recovery remain separate operational work. Retained isolated databases contain copied user/session data and should have a deliberate retention/cleanup lifecycle; none were deleted here.

Only two source artifacts were added: this report and the rehearsal runner. Existing tracked and untracked application work was preserved. git diff --check passed with existing LF/CRLF notices. No frontend implementation, authentication rewrite, production migration, reset or record deletion was performed.
