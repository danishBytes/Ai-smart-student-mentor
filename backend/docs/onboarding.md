Update (2026-11-20): Weekly learning hours are optional at completion. Unknown
hours remain null; supplied values must be integers from 1 through 168.
Clearing hours preserves completed status. This supersedes the historical
required-hours rule below; the other four required fields are unchanged.

# Student onboarding backend (Phase 2)

Uses the existing StudentProfile model and student_profiles table. Authentication
and frontend code are unchanged. All endpoints use the authenticated user's ID.

## Fields and validation

All fields may be omitted or null in drafts. Completion requires:

| Field | Requirement | Reason |
| --- | --- | --- |
| education_level | Nonblank, at most 50 characters | Establishes educational starting point for learning recommendations. |
| experience_level | Nonblank, at most 50 characters | Establishes practical experience and suitable starting difficulty. |
| target_role | Nonblank, at most 150 characters | Gives career guidance a destination. |
| learning_goal | Nonblank, at most 2000 characters | Identifies the concrete outcome the student wants. |
| weekly_learning_hours | Integer from 1 to 168 | Enables a feasible learning schedule with a positive time allocation. |

Optional fields: qualification (100 characters), institution (255), field_of_study
(150), current_year (30), preferred_learning_style (50), bio (2000).
Qualifications, institutions, study fields and years do not apply equally to all
learners. Learning style and biography enrich personalization but are not needed
to establish a starting point, objective and schedule.

Strings are trimmed; empty/whitespace-only values are rejected. Use null to clear
a value. Database VARCHAR limits are preserved; the two TEXT fields gain an API
limit of 2000 characters to bound input. Weekly hours accept integers 0–168 in
drafts for compatibility; zero cannot complete onboarding. Booleans, fractional
numbers and numeric strings are rejected. Unknown request fields, including
user_id, onboarding_status and profile_completed_at, return 422 rather than
being silently ignored.

Existing schemas and migrations have no option enums. Education, experience,
year and learning style remain bounded free text; no new controlled vocabulary
is imposed. Example values below are illustrative, not an allowed-values list.

## Endpoints

All requests require `Authorization: Bearer <access_token>`.

| Method and path | Behavior |
| --- | --- |
| GET /api/v1/users/me | Existing authenticated user response, unchanged. |
| GET /api/v1/users/me/profile | Own profile, 200; absent profile, 404. |
| POST /api/v1/users/me/profile | Create only, 201 and not_started; duplicate, 409. |
| PUT /api/v1/users/me/profile | Replace all editable fields, 200; omitted fields become null; absent profile, 404. |
| PATCH /api/v1/users/me/profile | Update supplied fields only, 200; absent profile, 404; empty object is a no-op. |
| DELETE /api/v1/users/me/profile | Delete own profile, 204; absent profile, 404. |
| PUT /api/v1/users/me/profile/draft | Create (201) or partially update (200) own draft; omitted fields are preserved. |
| POST /api/v1/users/me/profile/complete | Validate stored profile and complete, 200; absent profile, 404; invalid/incomplete, 422. No request body needed. |

Unauthenticated requests return 401. Validation errors return 422. Completion
accepts no editable fields: save data first, then request completion.

### Draft example

`PUT /api/v1/users/me/profile/draft`

```json
{
  "education_level": "Graduate",
  "experience_level": "Fresher",
  "target_role": "Backend developer",
  "learning_goal": "Build and deploy an API",
  "weekly_learning_hours": 8
}
```

Response (201 on first save, 200 subsequently):

```json
{
  "id": "13f3f177-b445-4222-af49-739e329bb747",
  "user_id": "1582eedd-df31-42df-a1e5-a315b8d4947f701",
  "education_level": "Graduate",
  "qualification": null,
  "institution": null,
  "field_of_study": null,
  "current_year": null,
  "experience_level": "Fresher",
  "target_role": "Backend developer",
  "learning_goal": "Build and deploy an API",
  "preferred_learning_style": null,
  "weekly_learning_hours": 8,
  "bio": null,
  "onboarding_status": "in_progress",
  "profile_completed_at": null
}
```

`POST /api/v1/users/me/profile/complete` with no body returns the same profile
with `onboarding_status: "completed"` and a UTC timestamp, for example
`profile_completed_at: "2026-11-18T09:30:00Z"` (200).

If weekly hours are zero, completion returns (422):

```json
{
  "detail": [
    {
      "loc": ["body", "weekly_learning_hours"],
      "msg": "Input should be greater than or equal to 1",
      "type": "greater_than_equal"
    }
  ]
}
```

All invalid fields are returned together. Error details omit submitted values
and database information. Existing stored data is revalidated on completion.

## Lifecycle and transactions

- Ordinary POST creation retains not_started even with populated fields, to
  preserve the existing contract. The database default is unchanged.
- Explicit draft saves (including an empty draft) set in_progress. Draft creation
  constructs a new profile and saves its draft in one transaction, so its first
  visible state is in_progress. Nonempty PATCH and PUT also save draft progress.
- Only the completion endpoint sets completed and profile_completed_at. Merely
  supplying all required fields never completes onboarding.
- Repeated completion validates again and preserves the original timestamp.
- A completed profile remains completed with the same timestamp after a valid
  edit. Clearing a required value or setting hours to zero changes it to
  in_progress and clears the timestamp. Re-filling it requires explicit
  completion again. Invalid request payloads return 422 without changing data.
- Deletion removes the lifecycle record; a later ordinary creation starts over.

All profile mutations acquire a PostgreSQL FOR UPDATE lock on the authenticated
user row, including when the profile does not yet exist. This serializes draft
creation, completion, edits and deletion through these APIs. They use the session
transaction already opened during authentication, commit once and roll back on
failure. Completion validates and writes status/timestamp under the same lock.
The existing unique user_id index prevents duplicate profiles; PostgreSQL unique
violations are rolled back and returned as generic 409 conflicts.

## Database and limitations

No model or migration changes are needed. Existing migration b64b151be195 already
provides nullable onboarding fields, status with a not_started default, a timezone
aware completion timestamp, and a unique user_id index. Existing migrations were
not rewritten. The normal migration chain must already be applied in deployment.

Validation and lifecycle enforcement are API-level: direct database writers can
bypass them and must coordinate with these rules/locks. There is no background
repair of legacy rows. Completion detects invalid legacy values. Option values
remain free text pending a separately agreed product vocabulary. No frontend or
onboarding UI is included.

## Verification

Run from backend using the existing environment:

```powershell
& ../backend-venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider
```

Tests use PostgreSQL trialshopy_test_db and the repository's rollback/savepoint
fixtures. Coverage includes existing CRUD/auth tests plus draft upserts, field
validation, required fields, timestamps, idempotence, completed edits, ownership,
protected fields, unique constraints, simulated uniqueness-conflict handling,
and rollback after completion is flushed but commit fails. Simultaneous requests
using independent database connections are not exercised by this suite.

Executed on 2026-11-18: full backend suite passed, 120 tests in 5.61 seconds (73 existing tests and 47 new onboarding cases).
