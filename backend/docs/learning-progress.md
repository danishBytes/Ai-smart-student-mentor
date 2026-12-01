# Phase 9: Learning progress and adaptive roadmaps

## Inspection and integration

The existing backend uses FastAPI, SQLAlchemy, PostgreSQL and Alembic. Inspection found:

- `StudentProfile` already holds `target_role`, `learning_goal`, `preferred_learning_style` and `weekly_learning_hours`. No profile or onboarding changes are needed.
- The intelligence catalog owns skills, careers and weighted career requirements. Assessment attempts, responses and `StudentSkillEvidence` provide measured evidence.
- `skill_gap_service.analyze` resolves the explicit target career and validates latest evidence, provenance, minimum question count and the 180-day freshness policy. Missing/stale/insufficient evidence remains null, never zero.
- The career recommendation service already ranks career candidates. A roadmap uses the student's explicit mapped target, rather than silently choosing a recommended career.
- `learning_resource_service.recommend` already ranks active, validated resources using skill gaps, requirement importance, measured proficiency, difficulty, duration, weekly budget and explicit format preference. `ResourceSkill` is the existing mapping.
- The mentor service consumes those deterministic services and has no completion events. No duplicate mentor, assessment, skill-gap, career or resource recommendation service was added.
- No resource interaction, completion, roadmap or learning-progress tables existed. These are the only new domain models.
- Existing `require_student` authorization and `get_db` dependencies are reused unchanged. Alembic already imports all registered models.

## Files

Created:

- `app/models/learning_progress.py`: roadmap versions, milestone plans, student resource reports.
- `app/schemas/learning_progress.py`: validated API inputs and responses.
- `app/services/learning_progress_service.py`: plan assembly, adaptation, progress and summaries.
- `app/api/v1/learning_progress.py`: eight student-only endpoints.
- `alembic/versions/f064d7b25304_learning_progress.py`: three tables and constraints/indexes.
- `tests/test_learning_progress.py`: 24 Phase 9 tests, including parametrized cases.
- `docs/learning-progress.md`: this document.
- `docs/learning-progress-migration.sql`: offline-generated PostgreSQL upgrade SQL for review.

Updated only `app/models/__init__.py` and `app/main.py` to register the new models and router. Existing uncommitted changes were preserved. Authentication, onboarding, frontend and Phase 1–8 service implementations were not edited.

## Persistence and migration

Revision `f064d7b25304` follows `e953c6a14203`.

| Table | Purpose and constraints |
| --- | --- |
| `learning_roadmaps` | Owner, increasing version, active flag, input fingerprint, context snapshot and archived response. Unique `(user_id, version)` and partial unique index allowing only one active roadmap per student. |
| `learning_milestones` | Ordered plan snapshots, resource/skill recommendation snapshots and explicit start time. Unique `(roadmap_id, position)`. Ownership is inherited through the roadmap foreign key. |
| `student_resource_progress` | One cumulative report per `(user_id, resource_id)`, percent, reported minutes, completion timestamp and source. Resource foreign key reuses the catalog. Checks enforce percent/time bounds and explicit completion metadata. |

Plan JSON contains historical catalog/evidence references, not additional mutable catalog entities. It preserves the original explanation and metadata when catalogs change. Resource reports reference the actual catalog ID, preventing unrelated resources from becoming progress records.

No migrations were applied during implementation. The existing pytest harness creates ORM tables **only in `trialshopy_test_db`** and rolls back test data. This is distinct from running Alembic against the application database.

Review the migration and take the normal deployment backup before an operator applies it from `backend`:

```powershell
# Manual deployment step; NOT executed during implementation.
..\backend-venv\Scripts\python.exe -m alembic upgrade f064d7b25304

# Offline review only; performed during implementation.
..\backend-venv\Scripts\python.exe -m alembic upgrade e953c6a14203:f064d7b25304 --sql
```

Downgrading to `e953c6a14203` drops these three tables and their recorded progress; it is destructive. No seed data, fabricated progress, schema extension or external provider is required.

## Roadmap rules

Rule version: `learning-progress-v1.0.0`.

1. Call the existing resource recommendation service, retaining its skill-gap report and evidence policy.
2. Order measured positive gaps by `gap * importance_weight`, descending, then skill slug and UUID. Unknown skills have null priority, proficiency and gap.
3. For each measured gap, select its highest-ranked eligible recommendation from the existing service. That ranking includes difficulty, duration, budget and format preference. A selected resource covering multiple skills appears only once; its milestone lists all covered gaps.
4. Where no eligible recommendation exists, retain an `unresourced` milestone with an explanation and unknown effort. Never invent a resource or duration.
5. Add a `reassessment` milestone for each unknown skill, in deterministic slug/UUID order. Do not infer an entry difficulty for unknown proficiency. Skills already meeting requirements do not need new learning milestones.
6. Preserve the student's free-text learning goal as context; do not interpret arbitrary goal text as skill evidence or an additional scoring rule.

Each milestone contains title, position, kind, status, associated skills, resource snapshots, estimated and remaining effort, priority score and explanations. Roadmaps include title, mapped career, original target text, weekly budget, preference, generation time and status.

For recognized preferences the existing formats are `video`, `reading`, `hands-on` and `course`; other values have a neutral preference factor. Missing targets, unmapped careers, empty catalogs, no matching resources and missing evidence return explicit diagnostic statuses. A zero weekly budget returns `no_available_time` and schedules no resources. Unknown/invalid budgets produce no week estimate.

## Progress and scheduling

- A milestone can be explicitly started. A resource report also starts its active milestone.
- Resource progress is cumulative integer percent (0–99) and cumulative integer `minutes_spent` (0–525600). Sending the same values again is idempotent; values cannot decrease.
- Only the dedicated completion endpoint records 100%, the server timestamp and `completion_source: student_report`. It requires an explicit reported duration, including zero if the student chooses to report zero. Estimated catalog duration is never converted to claimed learning hours.
- Completion retries with the same reported duration are idempotent. Completed reports are immutable; resetting/correcting/repeating a completed resource is not supported in this phase.
- A learning milestone becomes `completed` when all its associated resources are explicitly completed. A milestone completion request validates this prerequisite; it cannot implicitly complete resources. Reassessment and unresourced milestones cannot be manually completed.
- Completed learning remains distinct from proficiency: its milestone has `reassessment_required: true`. Only new supported assessment evidence can establish a changed skill level. No progress endpoint writes skill evidence or assessment results.
- The roadmap can be `needs_reassessment` while learning milestones are completed. Its diagnostic recommendation status remains separately available. An empty plan is never reported as 100% completed or as proof of career readiness.

Calculations:

```text
remaining resource minutes = ceil(catalog duration * (100 - reported percent) / 100)
weekly budget minutes = weekly_learning_hours * 60
start week = floor(sum of preceding remaining minutes / weekly budget minutes) + 1
end week = ceil(sum through this resource / weekly budget minutes)
total reported learning hours = sum(unique-resource reported minutes) / 60
total completed learning hours = sum(reported minutes for completed unique resources) / 60
active completion percent = completed milestone count / all active milestone count * 100
```

Zero milestones yield 0% completion. Unknown/unresourced milestones remain in the denominator. Completed milestones have zero remaining effort and null scheduled weeks. Week numbers are relative to the current remaining workload, not dated commitments. Resources may span weeks and share a week without each receiving a separate full budget. Assessment and unresourced effort are unknown and excluded from scheduled effort; therefore the schedule is not an estimate of total career preparation time.

## Adaptation and history

`POST /roadmaps`, `GET /roadmaps/active` and `GET /summary` compare a SHA-256 fingerprint of the deterministic recommendation report, learning goal, weekly availability, preference and rule version. Relevant new assessments, changed evidence validity/freshness, changed requirements/gaps, target changes, preference changes, availability changes and catalog recommendations trigger a new version. Identical inputs reuse the existing version.

Adaptation is lazy, on these API calls. The two GET endpoints can persist an adapted version. There is no background scheduler or assessment/profile write hook; existing assessment and onboarding flows remain unchanged. History and specific-ID reads do not trigger adaptation. Before initial generation, active reads return JSON null and summary reads return zero recorded activity.

When adapting, the old plan and its full progress response are frozen, then a replacement active plan is inserted in the same transaction. Started timestamps carry over for resources retained in the next version. Shared resource progress survives across all versions and target careers; completed hours are never double-counted. Completed milestones removed from the current recommendation remain in archived history. History is newest-first with bounded pagination.

Archived milestone status edits are rejected. Students may still report/finish a resource through an owned archived milestone, so changing goals does not prevent finishing previous work. Such later reports affect the lifetime summary and any active plan containing the resource; they do **not** rewrite the frozen historical snapshot. Archived views represent progress at replacement time, not a live projection.

Per-student database row locking serializes Phase 9 generation/progress mutations; the unique active-roadmap index adds database enforcement. The archive, replacement and its milestones commit atomically. Other services do not share this lock, so evidence/profile changes racing with generation are detected on the next active read. Multi-process contention/load testing was not performed.

## API

All paths are under `/api/v1/learning-progress`. Supply the existing student bearer token. User IDs are never accepted as mutation input; ownership is derived from authentication. Cross-owner and unknown personal IDs return 404. Admin/super-admin tokens return 403 and unauthenticated calls return 401.

| Method | Path | Behavior |
| --- | --- | --- |
| POST | `/roadmaps` | Generate or adapt; reuse unchanged active version. |
| GET | `/roadmaps/active` | Retrieve/adapt active plan, or null before initial generation. |
| GET | `/roadmaps/history?limit=20&offset=0` | Frozen archived versions; maximum limit 100. |
| GET | `/roadmaps/{roadmap_id}` | Owner-only specific version. |
| PATCH | `/milestones/{milestone_id}` | Explicit start or completion validation. |
| PUT | `/milestones/{milestone_id}/resources/{resource_id}` | Cumulative student progress report. |
| POST | `/milestones/{milestone_id}/resources/{resource_id}/complete` | Explicit student completion. |
| GET | `/summary` | Active roadmap plus lifetime hours/resources and active milestone counts. |

Example requests, using IDs returned by roadmap generation:

```http
POST /api/v1/learning-progress/roadmaps
Authorization: Bearer <student-token>

PATCH /api/v1/learning-progress/milestones/<milestone-id>
Authorization: Bearer <student-token>
Content-Type: application/json

{"status":"in_progress"}
```

```http
PUT /api/v1/learning-progress/milestones/<milestone-id>/resources/<resource-id>
Authorization: Bearer <student-token>
Content-Type: application/json

{"percent":50,"minutes_spent":35}
```

```http
POST /api/v1/learning-progress/milestones/<milestone-id>/resources/<resource-id>/complete
Authorization: Bearer <student-token>
Content-Type: application/json

{"minutes_spent":90}
```

After every resource is completed, `PATCH` with `{"status":"completed"}` succeeds; this step is optional because completion is already derived from explicit resource reports. Retrieve `/summary` for totals: the above single completed report contributes **1.5 reported completed hours**, regardless of the catalog's estimated duration.

Malformed UUIDs, unknown input fields, out-of-range values and 100% on the non-completion endpoint return 422. An existing but unrelated resource ID returns 404. Decreasing cumulative progress/time, modifying a completed report, editing an archived milestone, or completing an ineligible milestone returns 409.

## Validation results (2026-11-18)

Executed from `backend` with the existing project virtual environment:

```powershell
..\backend-venv\Scripts\python.exe -m pytest tests -q -p no:cacheprovider --tb=short
```

**310 passed in 14.88 seconds**, including **24 Phase 9 tests** and the existing **286 Phase 1–8 backend regression cases**. No tests were skipped. Test data is synthetic and transactionally rolled back by the existing test harness.

Phase 9 coverage includes generation/determinism, weighted-gap ordering, combined weekly budget, shared resource deduplication, resource associations, start/progress/completion, idempotent reports, actual reported hours, unchanged evidence, assessment-driven adaptation, evidence expiry, target/preferences/availability changes, catalog changes, resolved gaps, archived completion preservation, later reporting against archived resources, all endpoint role checks, cross-student ownership, invalid IDs/states, empty catalogs, missing evidence/profile, zero/unknown time and no matching resources.

Offline Alembic upgrade SQL generation succeeded and its tables, constraints and indexes were inspected. No online upgrade/downgrade or deployment-schema drift validation was run, in accordance with the instruction not to apply migrations. The SQL review artifact is not evidence of a live migration test.

## Limitations and deferred functionality

- No verified external completion provider exists; all recorded completion is explicitly labelled student-reported.
- No automatic mastery inference, repeated-course sessions, progress correction/reset endpoint, daily calendar scheduling, reminders or assessment booking.
- Adaptation occurs on request; no background event consumer. Large catalogs/history may require query optimization and a smaller evidence fingerprint.
- There is no prerequisite graph in the current catalog. Milestones are ordered by gap priority, not inferred prerequisites. One selected resource per gap is an initial plan, not a guarantee of sufficient instruction.
- Unknown assessment/unresourced effort and student-reported percent make remaining-time estimates approximate.
- Historical plans and evidence snapshots are retained, but each intermediate percent/time update is not an append-only audit event.
- Existing mentor responses are unchanged; they continue to use the established evidence and recommendation services. Phase 9 does not inject a second progress context into the RAG provider.
- No frontend changes, external provider calls or live migration application were performed.
