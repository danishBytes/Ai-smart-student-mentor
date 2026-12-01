# Phase 3: intelligence foundation

This phase adds a PostgreSQL/SQLAlchemy reference catalog and storage for future
assessment results. It does not run assessments, infer proficiency, train a model,
or derive measured skills from onboarding, profile completion, or experience.
No seed data is inserted. Synthetic fixtures exist only inside rolled-back tests.
Authentication, registration, verification, login, onboarding, and frontend code
are unchanged by this phase.

## Files

Created:
- app/models/intelligence.py: eight mapped entities.
- app/schemas/intelligence.py: bounded inputs and explicit privacy-safe outputs.
- app/api/v1/intelligence.py: catalog, administration, and owned read routes.
- alembic/versions/c731a4e92001_intelligence_foundation.py: additive migration.
- tests/test_intelligence.py: PostgreSQL model and HTTP tests.
- tests/validate_intelligence_migrations.py: isolated Alembic round-trip validation.
- docs/intelligence.md: this contract and validation notes.

Modified: app/models/__init__.py to register models and app/main.py to register
one router. Existing uncommitted changes in other files were preserved.

## Database

All eight tables have UUID primary keys, created_at, and updated_at. Timestamps
are timezone aware; updated_at is maintained by SQLAlchemy on writes. Raw SQL
writers must maintain updated_at themselves. Foreign keys are indexed, and
catalog activity/category fields have indexes. Unique slug constraints supply
indexes for slug lookup.

| Table | Relationships and constraints |
| --- | --- |
| skills | Unique canonical slug; category and active flag. |
| career_roles | Unique canonical slug; one-to-many requirements. |
| career_skill_requirements | Career and skill FKs; unique career/skill pair; level and weight checks. Career deletion cascades to requirements. |
| assessments | One-to-many questions and attempts; controlled difficulty. |
| assessment_questions | Assessment and skill FKs; JSONB options and answer; positive integer points; supported type/answer checks. |
| assessment_attempts | User and assessment FKs; nonnegative integer scores, score <= max_score; lifecycle and timestamp checks. |
| assessment_responses | Attempt and question relationships; unique attempt/question pair; nonnegative points; incorrect answers must award zero. |
| student_skill_evidence | User, skill, and attempt relationships; unique attempt/skill pair; bounded measured level and assessment-only source. |

Responses include an additional assessment_id: composite foreign keys to both
attempt and question enforce that they belong to the same assessment, including
for direct database writes. Evidence has a composite attempt/user foreign key
that prevents attributing another user's attempt to a student. Referenced
assessment history is protected by restrictive foreign keys. No user model or
onboarding relationship needed modification.

## Validation contract

Slugs are lowercased, trimmed, and runs of spaces/underscores/hyphens normalize to
one hyphen. Only ASCII letters, digits, and internal hyphens are accepted. Database
checks also reject noncanonical slugs. Duplicate normalized slugs return 409.

Proficiency uses an integer 0–5 scale: 0 = no demonstrated proficiency,
1 = foundational, 2 = basic applied, 3 = independent, 4 = advanced, 5 = expert.
This is a storage/reference scale, not a validated measurement rubric. Missing
evidence means unknown, never level zero. Requirement levels and measured levels
share this scale. API requirement inputs reject booleans and fractional levels.

Importance weights are exact decimals in (0, 1], with at most five decimal places.
They represent relative importance; they need not sum to one. API and database
use the same bounds. Nonfinite weights are rejected.

Difficulty is beginner/intermediate/advanced. Supported question types are
single_choice (2–20 distinct nonblank string options, answer exactly one option)
and true_false (boolean answer, no options). Points are positive integers, with
an API maximum of 10,000. Question text, descriptions, names, and options are
bounded at the API. Unknown request fields are rejected.

Attempt status is in_progress/completed/abandoned. In-progress attempts have no
completed_at; terminal attempts require completed_at >= started_at. There is no
attempt creation, answer submission, grading, or evidence-write API in this phase.
No score-to-level mapping is invented.

## HTTP API

All paths below start with /api/v1 and require existing bearer authentication.
Lists use offset >= 0 and limit 1–100 (default 50), with deterministic ordering.
Public catalog reads return only active entries; inactive/missing detail returns
404. Requirement entries retain links to their skills even if a skill is retired.

| Method | Path | Behavior |
| --- | --- | --- |
| GET | /skills | Active skills. |
| GET | /careers | Active careers. |
| GET | /careers/{career_id} | Career with requirements. |
| GET | /assessments | Active assessment metadata. |
| GET | /assessments/{assessment_id} | Metadata and questions, without correct_answer or explanation. |
| GET | /users/me/assessment-attempts | Authenticated student's own attempts. |
| GET | /users/me/assessment-attempts/{attempt_id} | Own attempt and responses; no answer key. |
| GET | /users/me/skill-evidence | Own evidence. |
| GET | /users/me/skill-evidence/{evidence_id} | Own evidence detail. |
| GET, POST | /admin/skills | List including inactive / create. |
| PUT | /admin/skills/{record_id} | Full replacement of editable fields. |
| GET, POST | /admin/careers | List including inactive / create. |
| PUT | /admin/careers/{record_id} | Full replacement of editable fields. |
| GET | /admin/careers/{career_id} | Career and requirements, including inactive careers. |
| POST | /admin/careers/{career_id}/requirements | Create requirement. |
| PUT, DELETE | /admin/careers/{career_id}/requirements/{requirement_id} | Replace / remove requirement. |
| GET, POST | /admin/assessments | List including inactive / create. |
| PUT | /admin/assessments/{record_id} | Full replacement of editable metadata. |
| GET, POST | /admin/assessments/{assessment_id}/questions | Read answer keys / create question. |
| PUT, DELETE | /admin/assessments/{assessment_id}/questions/{question_id} | Replace / remove question before any attempt exists. |

Creation returns 201; replacement 200; deletion 204. Catalog retirement uses
is_active=false via PUT, preserving references rather than hard deleting them.
PUT requires a complete input, with omitted optional fields reset to defaults.
Question edits acquire an assessment row lock and return 409 after the first
attempt, preserving historical question content. Future attempt writers must use
the same lock. Assessment metadata remains editable.

Existing require_admin allows admin and super_admin. Existing require_student
limits personal record endpoints to students. Ownership always uses the token's
user ID; another student's ID yields 404 and list queries never include their
records. Admins have no personal-record bypass. Unauthenticated requests return
401, forbidden roles 403, validation failures 422, and database relationship or
uniqueness conflicts 409. Error responses do not expose database internals.

## Migration and verification

Revision c731a4e92001 follows b64b151be195. Upgrade only creates the eight new
tables and their indexes/constraints. It changes no existing tables or data.
Normal deployment uses `alembic upgrade head`; this work validates migrations in
an isolated test schema rather than upgrading the configured application database.

From backend, using the existing virtual environment:

```powershell
& ../backend-venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider
& ../backend-venv/Scripts/python.exe tests/validate_intelligence_migrations.py
```

The suite uses PostgreSQL trialshopy_test_db and existing savepoint fixtures.
The migration script runs the project's Alembic environment against a uniquely
named disposable schema in that same test database, upgrades the entire chain,
checks drift, downgrades Phase 3, upgrades again, checks drift, and downgrades to
base. It removes only its own schema afterward.

Raw `alembic check` reports one pre-existing difference: initial revision
84dde5c86487 creates users_email_key in addition to the unique email index, while
the existing User model declares the index only. The validator explicitly verifies
that this is the sole difference and fails on anything else. It does not suppress
or repair this mismatch in application migrations. Phase 3 has no detected drift.

## Remaining limits

This is a storage/read foundation. A future trusted scoring service must validate
answer correctness, cap awarded points by question points, reconcile attempt
scores with responses, and create evidence only for assessed skills on completed
attempts using a validated rubric. These cross-row scoring/evidence semantics
are not enforced here; no API currently writes these records. Database credentials
remain a trusted boundary. No row-level PostgreSQL security policy is added.
Concurrent grading/attempt creation and calibrated proficiency are outside scope.
No starter catalog, question bank, performance data, or ML artifact is shipped.

Executed 2026-11-18: complete backend suite **166 passed in 6.02 seconds** (120 existing and 46 new cases). Alembic full and Phase 3 round-trips passed; raw drift checks reported only the existing users_email_key mismatch described above.
