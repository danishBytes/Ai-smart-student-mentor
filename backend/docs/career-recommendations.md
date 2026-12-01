# Phase 6: Career Recommendation Engine v1

`GET /api/v1/intelligence/career-recommendations` is a read-only endpoint using
existing bearer authentication and `require_student`. Unauthenticated callers
receive 401; admin and super-admin callers receive 403. The caller cannot select
another user, profile, target, or evaluation time. Extra query parameters are
ignored. All profile, attempt, and evidence lookups are scoped to the authenticated
student. No answers, answer keys, or other students' records are returned.

Rule version: **career-recommendations-v1.0.0**. This is a transparent rule-based,
content-based engine. No model was trained, no training data was created, and no
career or skill tables, migrations, or catalog seeds were added. Test fixtures
are isolated test records, not training data.

## Ranking formula

For each active career, use its existing requirements for active skills. Let
`w_i` be the existing importance weight, `r_i` the required level, and `m_i` a
usable measured level. Weights need not sum to one.

```text
W = sum of all active requirement weights
K = sum of weights with usable measured evidence
C = K / W                                  (weighted evidence coverage)
a_i = min(m_i / r_i, 1)                     (known skills only)
a_i = 1 when r_i = 0 and evidence is known
S = sum(w_i * a_i for known skills)
A = S / K, or null when K = 0               (measured alignment)
skill_points = 90 * (S + 0.5 * (W - K)) / W
target_points = 7 for exact target slug match, otherwise 0
field_points = 3 * matched category requirement weight / W
match_score = skill_points + target_points + field_points
```

Scores lie between 0 and 100 and are **relative ranking indicators only, not
employment probabilities or guarantees**. A score of 90 does not mean a 90%
chance of employment. No eligibility, suitability, or hiring cutoff exists.
The coefficients and neutral midpoint are explicit product assumptions, not
empirically calibrated parameters. Their modification requires a rule version
change.

Unknown evidence is never stored or returned as proficiency zero. Its neutral
alignment contribution of 0.5 shrinks the aggregate toward the midpoint: it can
lower a strong measured match or raise a weak one. It does not assert skill or
unsuitability. With no evidence, skill points are 45, measured alignment is null,
and confidence is `none`; contextual bonuses can still order exploration options.
This intentionally avoids treating unassessed students as incapable. Consumers
should always show coverage next to score. The engine returns all active careers
as exploration candidates; inclusion alone is not a claim of demonstrated fit.

Confidence is a coverage label, not statistical confidence:

| Weighted coverage | Label |
| --- | --- |
| 0 | none |
| Greater than 0 and below 0.5 | limited |
| At least 0.5 and below 0.8 | partial |
| At least 0.8 | high |

Careers with no active requirements have null scores, zero coverage, and
`no_active_requirements` status. They appear after scored careers. Sorting uses
full Decimal scores descending, then catalog slug and UUID ascending. Decimal
fields serialize as JSON strings. No randomness or rounded-score tie breaking
is used. Results are deterministic for fixed database state and evaluation time;
expiry can change results. One UTC evaluation time is captured per request.

## Context and safe matching

Target role normalization matches the existing skill-gap convention: trim,
lowercase, replace runs of whitespace/underscores/hyphens with a hyphen, and
require an ASCII catalog slug. Only an exact active career slug earns the 7-point
bonus. An absent/unmapped target does not block recommendations. Preference is
not a filter and cannot override a sufficiently stronger skill match.

Field of study uses the same normalization and matches only the entire category
of an explicitly required active skill. The 0-to-3 bonus is proportional to the
matched requirement weights. It does not infer proficiency. No descriptions,
career-name substrings, fuzzy matches, aliases, invented education-to-role maps,
or experience-based skill estimates are used. Unrecognized/non-ASCII values
receive no matching bonus. Existing free-text categories may be coarse; exact
matching is conservative and can miss legitimate relationships.

Education level supplies contextual study-plan guidance in each result. It earns
no ranking bonus because the existing catalog contains no education eligibility
metadata. A doctorate or experience label cannot create measured proficiency,
exclude a career, or establish formal qualifications. Field and education context
are returned with explanations so this limitation is visible to API clients.

## Evidence policy and reuse

The existing skill-gap evaluator was extracted into `evaluate_requirements` and
is called by both services. Its evidence and assessment behavior is unchanged.
It uses exact skill IDs, the authenticated student's samples, and Phase 4's
`evidence_level` function to validate provenance and stored scores.

Only the latest sample can supply a measured level, ordered by completion time
descending and UUID descending for ties. It must be a completed attempt with
consistent responses, at least three questions for the skill, matching stored
level/source/timestamps, and completion in the inclusive range
`[now - 180 days, now]`. Future timestamps, expired evidence, missing evidence,
invalid provenance, and insufficient question counts remain unknown, with reasons
in the skill's evidence history. There is no pooling or fallback to an older good
sample when the latest one fails. Historical evidence from a retired assessment
can remain valid; inactive skills and careers are excluded.

Current assessment evidence can demonstrate only levels 0, 1, and 2 even though
catalog requirements range from 0 to 5. Levels 3 to 5 must not be inferred.
Measured gaps are `max(r_i - m_i, 0)`; unknown gaps stay null. Even a level-zero
requirement needs usable evidence to be marked met. Measured gaps are ordered by
the existing weighted-gap priority; unknown skills trigger assessment actions
instead of invented remediation needs.

The 180-day window is a product assumption, not an observed skill-decay rate.
Assessment samples are provisional, not a complete measure of professional
mastery. No persisted rubric version exists in the current evidence model; this
version validates against the current Phase 4 rubric. Trusted direct database
writers must respect the existing grading and question-immutability contract.

## API response

All domain outcomes return HTTP 200 with `status`: `missing_profile` (empty
recommendations), `empty_career_catalog` (no active careers), or `ready`. A profile
without target, education, or evidence can still produce exploration results.

Top-level fields are `rule_version`, `score_meaning`, `evidence_max_age_days`,
`status`, `target_role`, `education_level`, `field_of_study`,
`context_explanation`, and `recommendations`.

Each recommendation returns:

| Field | Meaning |
| --- | --- |
| career_id, career_name, career_slug | Existing catalog identity |
| status | ranked or no_active_requirements |
| match_score | Decimal ranking indicator, or null |
| score_components | skill_points, target_preference_points, field_context_points, measured_alignment |
| match_explanation | Coverage, missing-evidence policy, contributions, confidence meaning |
| skills_meeting_requirements | Existing SkillGapRead records for measured requirements met |
| skills_with_gaps | Measured gaps in weighted priority order |
| skills_with_insufficient_or_missing_evidence | Unknown proficiency and gap, with evidence dispositions |
| recommended_next_actions | Assess unknown skills, practice gaps, maintain evidence, contextual study planning |
| evidence_coverage, confidence | Weighted coverage ratio and descriptive label |

All three skill lists reuse `SkillGapRead`, including exact skill identity,
requirement and importance, nullable proficiency/gap, priority, and the student's
own evidence history. For example, two equally weighted measured skills at level
2 with requirements 2 yield skill points 90; an exact target adds 7, for score 97
and coverage 1. Requirements of 4 instead yield skill points 45. With neither
skill assessed, skill points are also 45, but alignment is null and coverage is
0: coverage and the partitioned skill lists distinguish these cases explicitly.

The endpoint does not paginate the catalog or histories. It batches requirement
loading but performs two evidence queries per career with requirements, reusing
the existing evaluator. Very large catalogs or histories may warrant a later
batched evidence-cache/pagination implementation; this v1 adds no such module.

## Files and verification

Added:

- `app/services/career_recommendation_service.py`
- `app/schemas/career_recommendations.py`
- `tests/test_career_recommendations.py`
- `docs/career-recommendations.md`

Modified existing uncommitted files additively:

- `app/api/v1/intelligence.py`: imports and student-only GET route.
- `app/services/skill_gap_service.py`: extracted shared evaluation function;
  existing analyzer output and evidence rules preserved.

Existing uncommitted work was retained. Authentication, onboarding, frontend,
models, migrations, and assessment execution were not edited.

Run from `backend` against the existing PostgreSQL `trialshopy_test_db` with
rollback fixtures:

```powershell
& ../backend-venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider
```

The first sandbox invocation could not access the virtual environment's base
interpreter; the authorized run outside that sandbox successfully used the
project environment and PostgreSQL. An initial full run passed 235 tests in
10.40 seconds. Final results after explicit tie and invalid-evidence tests are
recorded below.

Final full PostgreSQL suite on 2026-11-18: **237 passed in 9.01 seconds**
(215 pre-existing cases and 22 recommendation cases). Coverage includes strong
and partial matches, missing/insufficient evidence, unequal importance weights,
target preference, safe text matching, education/field context, inactive catalog
entries, missing profile, empty catalog, expiry boundaries and future evidence,
cross-user isolation, student-only authorization, deterministic ties, invalid
latest evidence, zero requirements, and the explicit non-probability contract.
`git diff --check` passed; a separate trailing-whitespace check included all six
Phase 6 files, including those still untracked, and found no issues.
