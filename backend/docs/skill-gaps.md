# Phase 5: Skill Gap Analyzer v1

`GET /api/v1/intelligence/skill-gaps` uses existing bearer authentication and
`require_student`. No user ID or career override is accepted as an input. Extra
query parameters have no effect. Administrators receive 403; unauthenticated
requests receive 401. Every profile, attempt and evidence query is scoped to the
authenticated user. The endpoint writes no data and trains no model.

## Mapping and requirements

The current profile's `target_role` is trimmed, lowercased, and runs of whitespace,
underscores and hyphens become a single hyphen, matching the catalog's existing
slug normalization. The resulting ASCII slug must exactly match an active
CareerRole. There are no aliases, substring/fuzzy matches, name-based matches or
default careers. For example, `Software Engineer` maps only to `software-engineer`.
If an administrator chose a different slug, the target must use that slug; v1
does not guess. No seeded catalog or mapping table is introduced.

All domain outcomes return HTTP 200 with a structured status: `missing_profile`,
`missing_target_role`, `unmapped_career`, `no_active_requirements`, or `ready`.
Unresolved outcomes have empty skills and zero summary counts. A resolved career
with no student evidence is `ready`, with unknown results for its requirements.
Requirements have no active flag; v1 includes existing requirements for the active
career whose referenced skills are active. Retired skills are excluded.

## Evidence and aggregation policy

Rule version: **skill-gaps-v1.0.0**. The existing 0–5 integer scale is preserved.
The analyzer reuses Phase 4's `evidence_level` function to validate stored levels:
at least three distinct questions for the same skill in one attempt; weighted
score below 40% gives 0, 40% to below 80% gives 1, and 80% or above gives 2.
It never creates evidence or infers levels 3–5. Missing evidence is never zero.

For each required skill, collect the student's completed assessment samples and
stored evidence for that exact skill ID. Samples with fewer than three questions
are visible even though Phase 4 intentionally emits no evidence row for them.
In-progress/abandoned attempts without evidence are not assessment samples.
Evidence attached to invalid attempts or unrelated question sets is surfaced as
invalid provenance and cannot supply a measured level.

Select the newest sample by completion timestamp descending, breaking equal-time
ties by UUID string descending. **Only this sample can supply the measured level.**
Do not average, maximize or pool retakes, and do not fall back to an older good
score when the newest sample is insufficient or invalid. This prevents historical
high scores from hiding a more recent lower or unknown result. UUID ties are
deterministic but do not imply a meaningful real-world order.

The selected sample must have responses for all its skill questions, point awards
consistent with stored correctness, a matching Phase 4 level and source, and an
evidence timestamp equal to attempt completion. Its completion must be within
the inclusive interval `[now - 180 days, now]`. Future-dated evidence is also
unusable. The **180-day validity window is a conservative product assumption**,
not a measured rate of skill decay. Results are deterministic for fixed database
state and evaluation time; they can change as evidence expires. The service's
optional `now` argument permits exact boundary tests; API clients cannot set it.

Each history entry retains attempt and assessment IDs, evidence ID/source/time,
completion time, question count, stored level and disposition: `selected`,
`superseded`, `insufficient_questions`, `stale`, `invalid_provenance`, or
`missing_evidence`. Older unusable samples retain their exclusion reason;
`superseded` denotes older otherwise-eligible evidence. No answer keys, submitted
answers, other users' identifiers or other users' history are returned.

| Result | Measured level / gap / priority |
| --- | --- |
| `requirement_met` | Known level, gap 0, priority 0; no rank. |
| `skill_gap` | Known level, positive gap and weighted priority; ranked. |
| `no_assessment_evidence` | No sample/evidence for the skill; all three null. |
| `insufficient_evidence` | Samples exist but latest cannot establish a level; all three null. |

`evidence_status` is separately `available`, `no_assessment_evidence`, or
`insufficient_evidence`. Summary counts partition all returned skills, including
unknown skills with a level-zero requirement; even those require evidence before
being marked met.

## Calculation and priority

For known levels: `gap = max(required_level - measured_level, 0)`.
`priority_score = gap * importance_weight`, using exact Decimal arithmetic.
Weights are existing catalog values in (0, 1] and need not sum to one. Positive
gaps are ranked by score descending, then skill slug and UUID ascending. Skill
results themselves are returned in slug/UUID order. Decimal JSON values are strings.
Unknown skills have no score/rank: assessment needs are not invented learning gaps.
There are no prerequisite relationships in the current models, so none are used.

## Example

Illustrative response for a career with one required skill (UUIDs are examples):

```json
{
  "rule_version": "skill-gaps-v1.0.0",
  "status": "ready",
  "target_role": "Software Engineer",
  "career": {
    "id": "00000000-0000-0000-0000-000000000001",
    "name": "Software Engineer", "slug": "software-engineer",
    "description": null, "is_active": true
  },
  "evidence_max_age_days": 180,
  "summary": {"total_skills": 1, "requirement_met": 0, "skill_gap": 1,
              "no_assessment_evidence": 0, "insufficient_evidence": 0},
  "skills": [{
    "skill_id": "00000000-0000-0000-0000-000000000002",
    "skill_slug": "python", "skill_name": "Python",
    "required_level": 4, "importance_weight": "0.50000",
    "measured_level": 2, "gap": 2, "status": "skill_gap",
    "evidence_status": "available", "priority_score": "1.00000", "priority_rank": 1,
    "evidence": [{
      "attempt_id": "00000000-0000-0000-0000-000000000003",
      "assessment_id": "00000000-0000-0000-0000-000000000004",
      "completed_at": "2026-11-18T10:00:00Z",
      "evidence_id": "00000000-0000-0000-0000-000000000005",
      "recorded_at": "2026-11-18T10:00:00Z", "evidence_source": "assessment",
      "question_count": 3, "stored_level": 2, "disposition": "selected"
    }]
  }]
}
```

## Limitations and verification

These are provisional sample-based estimates, not complete mastery, statistical
confidence, or a calibrated instrument. Levels 3–5 cannot be demonstrated by the
current rubric. Linear priority does not estimate effort, learning order or job
readiness. Assessment category/difficulty are editable and supply no multiplier;
only immutable question-to-skill relationships establish relevance. Retiring an
assessment does not invalidate its historical sample within the validity window.
Direct database writers must continue to honor Phase 4's question immutability
and trusted grading contract. Existing evidence lacks a persisted rubric version;
v1 validates it against the current Phase 4 rubric and fails closed on mismatch.
A future rubric change must update this analyzer's version/policy explicitly.
Full relevant history is returned without pagination; very large histories may
require a separately versioned pagination/performance extension.

Files added: `app/services/skill_gap_service.py`, `app/schemas/skill_gaps.py`,
`tests/test_skill_gaps.py`, and this document. Modified:
`app/api/v1/intelligence.py` (imports and one read route). No model/migration,
authentication, onboarding, frontend or other intelligence module changes.

Run the complete PostgreSQL suite from `backend`:

```powershell
& ../backend-venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider
```

Tests use the existing rollback fixtures in `trialshopy_test_db`, exercising
actual Phase 4 evidence generation and HTTP authorization. Coverage includes all
four result states, partial scores, history/ties, unequal weights, stale/future
samples, invalid provenance, unrelated evidence, ownership, inactive catalogs,
target/profile failures, and deterministic repeated results.

Executed 2026-11-18 against PostgreSQL: **215 passed in 8.25 seconds**
(195 existing cases and 20 analyzer cases). `git diff --check` passed.
