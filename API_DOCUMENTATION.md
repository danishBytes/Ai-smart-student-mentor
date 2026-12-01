# API Documentation

Generated from the running code on 21 November 2026 (FastAPI OpenAPI schema plus each route's role dependency). Interactive documentation with request/response schemas is served by the backend at `/docs` (Swagger UI) and `/redoc`; the machine-readable schema is `/openapi.json`. With `APP_ENV=production` all three return 404 unless `ENABLE_API_DOCS=true`.

## Conventions

- Base path: `/api/v1`. JSON in and out unless noted (PDF and JSON-file downloads set `Content-Disposition: attachment`).
- Authentication: `Authorization: Bearer <access token>` from `POST /auth/login`, `/auth/token` or `/auth/google`. Access tokens are short-lived; renew with `POST /auth/refresh` (the refresh token rotates on every use and is revoked on logout or role/status change).
- Roles: `student`, `faculty`, `admin`, `super_admin`. "staff" in the table below means `faculty/admin/super_admin`. Faculty access is further limited to their assigned departments (see "Department scoping").
- Validation: request bodies use Pydantic with `extra='forbid'`; unknown fields return **422**.
- Body size: 650 kB for `/mentor/*`, 5 MB for `/admin/academic/import`, 1 MB for every other API route (**413** when exceeded).
- Rate limits (per process; see DEPLOYMENT_GUIDE.md): login failures 10 per email+IP and 50 per IP per 15 min; shared roadmap 30 per IP per minute; kiosk heartbeat 6 per device per minute; data export 5 per student per hour; Mentor messages `MENTOR_REQUESTS_PER_MINUTE` per student; OTP endpoints have their own limits. Exceeding a limit returns **429** with `Retry-After`.
- Errors: `{"detail": "..."}` (or a list of validation errors for 422). Share-link failures always return the same 404 message whether a token is unknown, expired or revoked.
- Response headers: `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, `Content-Security-Policy: default-src 'none'` (except `/docs`), `Cache-Control: no-store` on `/api/*`; `Strict-Transport-Security` when `ENABLE_HSTS=true`.

## Token-gated public endpoints

| Endpoint | Credential | Notes |
|---|---|---|
| `POST /shared/roadmap`, `POST /shared/roadmap/pdf` | `{"token": "..."}` in the body (never in the URL) | 256-bit token; only its SHA-256 is stored. Returns an allowlisted plan view: first name, plan reference, milestones, skill names, resources and reported progress percentages. Never ids, email, academic marks, skill levels, private feedback, learning goal, weekly hours or minutes spent. Every access is audited. |
| `POST /kiosk/heartbeat` | `X-Kiosk-Token` header issued by `POST /admin/kiosks` | Body is operational status only (`app_version`, `session_active`, `language`, speech support flags, `screen`, error counters). Unknown fields are rejected so personal data cannot be sent. |

## Department scoping (faculty)

- `GET /staff/referrals`, `PATCH /staff/referrals/{id}`, `GET /staff/referrals/{id}/report`: faculty see requests whose department snapshot is one of their departments, requests without a snapshot whose student is currently in one of their departments, and requests assigned to them. Anything else returns 404.
- Faculty may take an unassigned request or update their own; they cannot reassign (`assign_to` is administrators only, and the assignee must be an active faculty member of the request's department).
- `GET /staff/insights/academic`: faculty aggregates cover only their departments' students. Groups smaller than the institution's minimum (at least 5) are suppressed, means are whole numbers and a "below 50%" count that would single out fewer than 3 students is withheld.

## Key payloads

### Academic import — `POST /admin/academic/import` (admin)

```json
{
  "dry_run": true,
  "source_reference": "department-export-2026-11",
  "subjects":   [{"code": "CS401", "name": "Data Structures", "programme": "B.Tech CSE", "semester": 4}],
  "marks":      [{"student_email": "s@example.edu", "subject_code": "CS401", "assessment_name": "Quiz 1",
                  "assessment_type": "quiz", "score": 14, "max_score": 20, "assessed_on": "2026-11-01"}],
  "attendance": [{"student_email": "s@example.edu", "subject_code": "CS401", "period_start": "2026-08-01",
                  "period_end": "2026-10-31", "sessions_held": 36, "sessions_attended": 31}],
  "enrolments": [{"student_email": "s@example.edu", "subject_code": "CS401", "term": "2026-ODD"}]
}
```

Limits: 500 subjects, 5000 rows per other kind. The response reports `accepted`, `unchanged`, `rejected` (row index plus issue codes) and `applied`. All-or-nothing: any rejected row means nothing is saved. Issue codes: `missing_field:<name>`, `unknown_student` (also used for non-student accounts), `unknown_subject`, `invalid_code`, `invalid_semester`, `invalid_assessment_type`, `invalid_number`, `invalid_score_range`, `invalid_date`, `future_date`, `outdated_record` (older than 3 years; marks, attendance periods), `invalid_period`, `invalid_attendance_counts`, `invalid_term`, `duplicate_in_batch`, `conflicts_with_existing_record`, `conflicts_with_existing_subject_name`, `conflicts_with_existing_subject_details`. A concurrent conflicting write returns **409** and saves nothing.

### Academic summary — `GET /academic/me/summary` (student, consent required)

Per subject: `percent` (marks-weighted), `status` (`needs_attention`, `strength`, `on_track`, `insufficient_evidence`, `no_assessment_records`), `performance_flags` (drive the status), `context_flags` (`low_attendance`, never changes the score), `attendance_status` (`low`, `ok`, `no_records`), `enrolled_terms`, `trend`, `evidence[]`. Summary: `overall_percent` (unweighted mean of subject percentages; `null` when nothing is scored), `overall_method`, `overall_subject_count`, `provenance[]`, `data_notes[]`, `rules` (the formulas in words, rule version `academic-analytics-v1`).

### Portfolio — `GET/PUT /users/me/portfolio` (student)

`technical_skills[{name, self_assessed_level}]` (max 50), `projects[{title, description, role, url, skills[]}]` (max 20), `portfolio_links[{label, url}]` (max 10, http/https only, no credentials), `learning_interests[]` (max 20), `target_roles[]` (max 5). Self-reported; replaces only these fields and never changes onboarding status. Requires an existing profile (409 otherwise).

### Career comparison — `GET /intelligence/career-comparison?career_ids=<uuid>&career_ids=<uuid>` (student)

Up to 3 roles; with no ids, the primary target role and portfolio `target_roles` that exactly match catalog slugs. Each role reports `summary` counts (met / measured gap / no evidence / insufficient evidence) and per-skill rows using the skill-gap engine's evidence rules. Declared skills are flagged `declared_by_student` but never counted as met. No fit percentage is produced.

### Mentor message — `POST /mentor/conversations/{id}/messages` (student)

Body `{"content": "...", "language": "en" | "hi"}`. The assistant message's `student_context.response_metadata` records how the answer was produced: `intent`, `retrieval`, `knowledge`, `timings_ms`, `validation` (`sentences_removed` per validator: `catalog_claims`, `profile_claims`, `skill_claims`, `academic_claims`, `premise_claims`, `academic_scope`, `hindi_subjects`; up to five `removed_examples`), `academic_state` (`available` / `synthetic` / `consent` / `none`) for academic questions, and, when the student described their own performance, `premise_check`: `[{"kind": "fail"|"weak"|"strong", "verdict": "contradicted"|"consistent"|"partly"|"no_marks"|"unmatched"|"unverifiable", "subject": "<code>"|null}]`. No academic values are stored in this metadata.

### Privacy — `GET /users/me/export`, `POST /users/me/delete-account` (student)

Export: JSON attachment with every stored category, excluding secret hashes. Deletion body: `{"confirmation": "DELETE MY ACCOUNT", "password": "..."}` (password required for password accounts); returns 204.

## All endpoints

| Method | Path | Access | Area |
|---|---|---|---|
| GET | `/` | public |  |
| POST | `/api/v1/academic/me/demo-records` | student | Campus mentor |
| GET | `/api/v1/academic/me/summary` | student | Campus mentor |
| POST | `/api/v1/admin/academic/import` | admin/super_admin | Campus mentor |
| POST | `/api/v1/admin/academic/students/{user_id}/synthetic` | admin/super_admin | Campus mentor |
| GET | `/api/v1/admin/academic/subjects` | faculty/admin/super_admin | Campus mentor |
| GET | `/api/v1/admin/audit-events` | admin/super_admin | Campus mentor |
| GET | `/api/v1/admin/dashboard` | admin/super_admin | Admin |
| GET | `/api/v1/admin/departments` | faculty/admin/super_admin | Institution and kiosks |
| POST | `/api/v1/admin/departments` | admin/super_admin | Institution and kiosks |
| PUT | `/api/v1/admin/departments/{department_id}` | admin/super_admin | Institution and kiosks |
| GET | `/api/v1/admin/faculty` | admin/super_admin | Institution and kiosks |
| PUT | `/api/v1/admin/faculty/{user_id}/departments` | admin/super_admin | Institution and kiosks |
| GET | `/api/v1/admin/institution` | admin/super_admin | Institution and kiosks |
| PUT | `/api/v1/admin/institution` | admin/super_admin | Institution and kiosks |
| GET | `/api/v1/admin/kiosks` | admin/super_admin | Institution and kiosks |
| POST | `/api/v1/admin/kiosks` | admin/super_admin | Institution and kiosks |
| PATCH | `/api/v1/admin/kiosks/{device_id}` | admin/super_admin | Institution and kiosks |
| POST | `/api/v1/admin/kiosks/{device_id}/rotate-token` | admin/super_admin | Institution and kiosks |
| PUT | `/api/v1/admin/students/{user_id}/department` | admin/super_admin | Institution and kiosks |
| GET | `/api/v1/admin/students/{user_id}/overview` | admin/super_admin | Campus mentor |
| GET | `/api/v1/admin/users` | admin/super_admin | Admin |
| PATCH | `/api/v1/admin/users/{user_id}` | admin/super_admin | Admin |
| GET | `/api/v1/api/v1/admin/assessments` | admin/super_admin | Intelligence administration |
| POST | `/api/v1/api/v1/admin/assessments` | admin/super_admin | Intelligence administration |
| GET | `/api/v1/api/v1/admin/assessments/{assessment_id}/questions` | admin/super_admin | Intelligence administration |
| POST | `/api/v1/api/v1/admin/assessments/{assessment_id}/questions` | admin/super_admin | Intelligence administration |
| DELETE | `/api/v1/api/v1/admin/assessments/{assessment_id}/questions/{question_id}` | admin/super_admin | Intelligence administration |
| PUT | `/api/v1/api/v1/admin/assessments/{assessment_id}/questions/{question_id}` | admin/super_admin | Intelligence administration |
| PUT | `/api/v1/api/v1/admin/assessments/{record_id}` | admin/super_admin | Intelligence administration |
| GET | `/api/v1/api/v1/admin/careers` | admin/super_admin | Intelligence administration |
| POST | `/api/v1/api/v1/admin/careers` | admin/super_admin | Intelligence administration |
| GET | `/api/v1/api/v1/admin/careers/{career_id}` | admin/super_admin | Intelligence administration |
| POST | `/api/v1/api/v1/admin/careers/{career_id}/requirements` | admin/super_admin | Intelligence administration |
| DELETE | `/api/v1/api/v1/admin/careers/{career_id}/requirements/{requirement_id}` | admin/super_admin | Intelligence administration |
| PUT | `/api/v1/api/v1/admin/careers/{career_id}/requirements/{requirement_id}` | admin/super_admin | Intelligence administration |
| PUT | `/api/v1/api/v1/admin/careers/{record_id}` | admin/super_admin | Intelligence administration |
| GET | `/api/v1/api/v1/admin/learning-resources` | admin/super_admin |  |
| POST | `/api/v1/api/v1/admin/learning-resources` | admin/super_admin |  |
| PUT | `/api/v1/api/v1/admin/learning-resources/{resource_id}` | admin/super_admin |  |
| GET | `/api/v1/api/v1/admin/learning-resources/{resource_id}/skills` | admin/super_admin |  |
| PUT | `/api/v1/api/v1/admin/learning-resources/{resource_id}/skills` | admin/super_admin |  |
| GET | `/api/v1/api/v1/admin/skills` | admin/super_admin | Intelligence administration |
| POST | `/api/v1/api/v1/admin/skills` | admin/super_admin | Intelligence administration |
| PUT | `/api/v1/api/v1/admin/skills/{record_id}` | admin/super_admin | Intelligence administration |
| GET | `/api/v1/assessments` | signed-in user | Intelligence |
| GET | `/api/v1/assessments/{assessment_id}` | signed-in user | Intelligence |
| POST | `/api/v1/assessments/{assessment_id}/attempts` | student | Intelligence |
| POST | `/api/v1/auth/forgot-password` | public | Authentication |
| POST | `/api/v1/auth/google` | public | Authentication |
| POST | `/api/v1/auth/login` | public | Authentication |
| POST | `/api/v1/auth/logout` | public | Authentication |
| POST | `/api/v1/auth/refresh` | public | Authentication |
| POST | `/api/v1/auth/register` | public | Authentication |
| POST | `/api/v1/auth/resend-otp` | public | Authentication |
| POST | `/api/v1/auth/reset-password` | public | Authentication |
| POST | `/api/v1/auth/token` | public | Authentication |
| POST | `/api/v1/auth/verify-email` | public | Authentication |
| GET | `/api/v1/careers` | signed-in user | Intelligence |
| GET | `/api/v1/careers/{career_id}` | signed-in user | Intelligence |
| GET | `/api/v1/institution` | public | Institution and kiosks |
| GET | `/api/v1/intelligence/career-comparison` | student | Student portfolio |
| GET | `/api/v1/intelligence/career-recommendations` | student | Intelligence |
| GET | `/api/v1/intelligence/learning-resources` | student | Intelligence |
| GET | `/api/v1/intelligence/skill-gaps` | student | Intelligence |
| POST | `/api/v1/kiosk/heartbeat` | public | Institution and kiosks |
| PATCH | `/api/v1/learning-progress/milestones/{milestone_id}` | student | Learning progress |
| PUT | `/api/v1/learning-progress/milestones/{milestone_id}/resources/{resource_id}` | student | Learning progress |
| POST | `/api/v1/learning-progress/milestones/{milestone_id}/resources/{resource_id}/complete` | student | Learning progress |
| POST | `/api/v1/learning-progress/roadmaps` | student | Learning progress |
| GET | `/api/v1/learning-progress/roadmaps/active` | student | Learning progress |
| PUT | `/api/v1/learning-progress/roadmaps/active/review` | student | Campus mentor |
| GET | `/api/v1/learning-progress/roadmaps/history` | student | Learning progress |
| GET | `/api/v1/learning-progress/roadmaps/{roadmap_id}` | student | Learning progress |
| GET | `/api/v1/learning-progress/share-links` | student | Campus mentor |
| POST | `/api/v1/learning-progress/share-links` | student | Campus mentor |
| DELETE | `/api/v1/learning-progress/share-links/{link_id}` | student | Campus mentor |
| GET | `/api/v1/learning-progress/summary` | student | Learning progress |
| GET | `/api/v1/learning-resources` | student | Intelligence |
| GET | `/api/v1/mentor/admin/documents` | admin/super_admin | AI Mentor |
| POST | `/api/v1/mentor/admin/documents` | admin/super_admin | AI Mentor |
| DELETE | `/api/v1/mentor/admin/documents/{document_id}` | admin/super_admin | AI Mentor |
| PUT | `/api/v1/mentor/admin/documents/{document_id}` | admin/super_admin | AI Mentor |
| POST | `/api/v1/mentor/admin/knowledge/sync` | admin/super_admin | AI Mentor |
| GET | `/api/v1/mentor/admin/status` | admin/super_admin | AI Mentor |
| GET | `/api/v1/mentor/conversations` | student | AI Mentor |
| POST | `/api/v1/mentor/conversations` | student | AI Mentor |
| GET | `/api/v1/mentor/conversations/{conversation_id}/messages` | student | AI Mentor |
| POST | `/api/v1/mentor/conversations/{conversation_id}/messages` | student | AI Mentor |
| GET | `/api/v1/mentor/status` | student | AI Mentor |
| POST | `/api/v1/referrals` | student | Campus mentor |
| GET | `/api/v1/referrals/me` | student | Campus mentor |
| GET | `/api/v1/reports/me/progress` | student | Campus mentor |
| GET | `/api/v1/reports/me/progress.pdf` | student | Campus mentor |
| POST | `/api/v1/shared/roadmap` | public | Campus mentor |
| POST | `/api/v1/shared/roadmap/pdf` | public | Campus mentor |
| GET | `/api/v1/skills` | signed-in user | Intelligence |
| GET | `/api/v1/staff/insights/academic` | faculty/admin/super_admin | Campus mentor |
| GET | `/api/v1/staff/me/scope` | faculty/admin/super_admin | Institution and kiosks |
| GET | `/api/v1/staff/referrals` | faculty/admin/super_admin | Campus mentor |
| PATCH | `/api/v1/staff/referrals/{referral_id}` | faculty/admin/super_admin | Campus mentor |
| GET | `/api/v1/staff/referrals/{referral_id}/report` | faculty/admin/super_admin | Campus mentor |
| GET | `/api/v1/super-admin/dashboard` | super_admin | Super Admin |
| POST | `/api/v1/support/inquiries` | signed-in user | Support |
| GET | `/api/v1/users/me` | signed-in user | Users |
| PATCH | `/api/v1/users/me` | signed-in user | Users |
| GET | `/api/v1/users/me/assessment-attempts` | student | Intelligence |
| GET | `/api/v1/users/me/assessment-attempts/{attempt_id}` | student | Intelligence |
| PUT | `/api/v1/users/me/assessment-attempts/{attempt_id}/draft` | student | Intelligence |
| GET | `/api/v1/users/me/assessment-attempts/{attempt_id}/result` | student | Intelligence |
| POST | `/api/v1/users/me/assessment-attempts/{attempt_id}/submit` | student | Intelligence |
| GET | `/api/v1/users/me/consents` | student | Campus mentor |
| PUT | `/api/v1/users/me/consents/{purpose}` | student | Campus mentor |
| POST | `/api/v1/users/me/delete-account` | student | Privacy |
| GET | `/api/v1/users/me/export` | student | Privacy |
| GET | `/api/v1/users/me/portfolio` | student | Student portfolio |
| PUT | `/api/v1/users/me/portfolio` | student | Student portfolio |
| DELETE | `/api/v1/users/me/profile` | signed-in user | Users |
| GET | `/api/v1/users/me/profile` | signed-in user | Users |
| PATCH | `/api/v1/users/me/profile` | signed-in user | Users |
| POST | `/api/v1/users/me/profile` | signed-in user | Users |
| PUT | `/api/v1/users/me/profile` | signed-in user | Users |
| POST | `/api/v1/users/me/profile/complete` | signed-in user | Users |
| PUT | `/api/v1/users/me/profile/draft` | signed-in user | Users |
| GET | `/api/v1/users/me/skill-evidence` | student | Intelligence |
| GET | `/api/v1/users/me/skill-evidence/{evidence_id}` | student | Intelligence |
| GET | `/health` | public |  |
| GET | `/health/ready` | public |  |