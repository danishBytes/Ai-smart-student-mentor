# Phase 7: learning resource recommendations

GET `/api/v1/intelligence/learning-resources` uses the existing authenticated student dependency and the caller's own profile. No user ID parameter is accepted as identity. Rule version: `learning-resources-v1.0.0`.

## Reuse and scope

Inspection found no resource catalog. This implementation reuses StudentProfile, Skill, CareerRole, CareerSkillRequirement, and skill_gap_service.analyze without modifying their behavior. The existing career recommendation service was inspected; its neutral treatment of unknown evidence is appropriate for career exploration but is not used to invent resource-level skill gaps. Target resolution and evidence provenance come from the existing gap analyzer, including the latest-assessment policy, minimum sample size, and 180-day freshness policy.

Authentication, onboarding, frontend, existing intelligence modules, and pre-existing uncommitted work are preserved. Only model registration and router registration were appended to shared integration files. There is no AI Mentor, model training, interaction tracking, or resource seed data. Test fixtures are synthetic and confined to rolled-back PostgreSQL test transactions.

## Database and migration

Migration `d842b5f03102`, following `c731a4e92001`, creates:

- `learning_resources`: UUID, timestamps, title, optional description, URL, resource type, difficulty, duration in minutes, language tag, access classification, optional cost information, active status.
- `resource_skills`: composite primary key `(resource_id, skill_id)`, referencing the existing skills table. Resource deletion cascades to links; skill deletion remains referentially protected.

Indexes cover active resources and reverse skill lookup. Check constraints validate title, HTTP(S) URL shape, enum values, positive bounded duration, and language tag shape. ORM writes additionally use Pydantic validation, rejecting credentials, private/reserved IP literals, local hosts, malformed URLs, and invalid metadata. Reads revalidate catalog entries and skip invalid records defensively. SQL/bulk writers must call ResourceWrite validation themselves; SQL URL constraints deliberately provide only a basic shape check.

Apply from backend with the existing environment: `python -m alembic upgrade head`. Migration was validated in a disposable schema in `trialshopy_test_db`; the application database was not migrated. No existing skills/careers tables are duplicated. No prerequisite relationships exist in the current model, so none are invented. Catalog curation is through validated server-side ORM writes; this phase adds no catalog administration API.

## Ranking formula

For each resource, select associated active target-career skills with usable measured evidence and positive gaps. Requirement-met, unrelated, inactive, and unknown skills contribute no points. Unknown skills retain null proficiency/gap in `skill_gap_context`, with assessment guidance.

For eligible skill s:

- `g_s = max(required_level - measured_level, 0)`
- `w_s = importance_weight`
- measured entry band `b_s = min(floor(measured_level / 2), 2)`
- resource band `d = 0, 1, 2` for beginner, intermediate, advanced
- `f_s = 1 / (1 + abs(d - b_s))`

Resource factors:

- `G = sum(g_s * w_s)`
- `D = sum(g_s * w_s * f_s) / G`
- `T = min(1, weekly_learning_hours * 60 / duration_minutes)` for known positive budgets; neutral 1 for unknown budgets
- `P = 1.1` for an explicit recognized format match, otherwise 1
- **`score = G * D * T * P`**

Format preferences are trimmed and case-normalized exact values: video -> video; reading -> article/book/documentation; hands-on -> exercise/project; course -> course. Other free text stays neutral and is explained; no preference is inferred from demographics or biography. Language/access metadata are returned but no language/budget preference fields exist to justify personalized filtering.

Scores use Decimal arithmetic and sort descending, then case-folded title and UUID. Rank starts at 1. Scores are relative rule-based indicators, not learning success probabilities. Difficulty mismatch reduces rank without asserting prerequisite eligibility.

Estimated weeks are `ceil(duration_minutes / (weekly_hours * 60))`. Each estimate assumes the full budget goes to that resource alone, not to the list as a combined schedule. Unknown/invalid budgets yield null weeks. Zero hours yields `no_available_time` with no recommendations.

## Response and graceful states

Each ranked item returns rank, validated resource metadata, score and all four factors, skill coverage with measured gap/evidence provenance, estimated weeks, and explanations. Resource duration is available under `resource.estimated_duration_minutes`. Full target-career gap context also includes unknown and met skills.

Example response for a student who has no profile (no invented resource or interaction data):

```json
{
  "rule_version": "learning-resources-v1.0.0",
  "status": "missing_profile",
  "skill_gap_context": {
    "rule_version": "skill-gaps-v1.0.0",
    "status": "missing_profile",
    "target_role": null,
    "career": null,
    "evidence_max_age_days": 180,
    "summary": {
      "total_skills": 0,
      "requirement_met": 0,
      "skill_gap": 0,
      "no_assessment_evidence": 0,
      "insufficient_evidence": 0
    },
    "skills": []
  },
  "weekly_learning_hours": null,
  "preferred_learning_style": null,
  "excluded_invalid_resources": 0,
  "recommendations": [],
  "guidance": []
}
```

Other HTTP 200 states: missing_target_role, unmapped_career, no_active_requirements, empty_resource_catalog, missing_evidence, no_measured_gaps, no_matching_resources, no_available_time, ready. Context failures are evaluated first, then empty catalog, measurable gaps, time budget, and resource matches. Partial evidence may produce recommendations for known gaps alongside guidance for unknown skills. Missing credentials return 401; non-student roles return 403.

## Files changed in Phase 7

Added:

- `backend/alembic/versions/d842b5f03102_learning_resources.py`
- `backend/app/models/learning_resource.py`
- `backend/app/schemas/learning_resources.py`
- `backend/app/services/learning_resource_service.py`
- `backend/app/api/v1/learning_resources.py`
- `backend/tests/test_learning_resources.py`
- `backend/docs/learning-resources.md`

Updated only for integration:

- `backend/app/models/__init__.py`
- `backend/app/main.py`

## Actual validation results

Executed on PostgreSQL `trialshopy_test_db`:

- `python -m pytest tests/test_learning_resources.py -q -p no:cacheprovider`: **33 passed in 2.30s**.
- `python -m pytest -q -p no:cacheprovider`: **270 passed in 11.92s**.
- `python tests/validate_intelligence_migrations.py`: **PASS**, upgrade/downgrade/re-upgrade and metadata comparison. Only the known pre-existing redundant `users_email_key` constraint difference was reported; no new migration drift. Disposable schema removed by the validator.

Tests cover filtering, measured gap/importance/proficiency ranking, difficulty, explicit preference, time budgets, inactive resources/skills, unknown/stale/future/invalid evidence, invalid URLs/metadata, ORM and SQL validation, empty catalogs/missing profiles, student authorization, cross-user isolation, and deterministic tie-breaking.

## Limitations

Catalog content must be curated before recommendations can appear. URL validation checks syntax and public-host shape only; it does not resolve DNS, fetch destinations, follow redirects, verify availability, verify provider claims, or estimate resource quality. Duration and difficulty are curator-supplied. The engine considers only the profile's explicitly mapped target career, has no inferred prerequisites, and does not guarantee skill improvement. Format preferences are deliberately narrow. It reads active catalog candidates in memory and has no pagination; large catalogs may require batching in a future version.
