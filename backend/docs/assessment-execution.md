# Phase 4: assessment execution

Extends the Phase 3 intelligence API and reuses its eight existing models. No
migrations, model changes, seed records, ML model, or frontend changes are added.
The Phase 3 document describes the earlier read-only phase; this document
supersedes its execution limitations and defines the current scoring contract.

## API

All paths have the `/api/v1` prefix and use existing bearer authentication and
`require_student`. Administrators have no ownership bypass. Missing and other
students' attempts return 404; unauthenticated requests return 401 and other roles
403.

| Method | Path | Behavior |
| --- | --- | --- |
| POST | `/assessments/{assessment_id}/attempts` | Start an active, nonempty assessment; 201 with attempt and public questions. No request body required. |
| GET | `/users/me/assessment-attempts/{attempt_id}` | Existing route extended with public questions; retains attempt and responses. |
| POST | `/users/me/assessment-attempts/{attempt_id}/submit` | Submit complete answer set, atomically grade and complete; 200 with result. |
| GET | `/users/me/assessment-attempts/{attempt_id}/result` | Completed attempt, graded responses and attempt-specific evidence; 409 before completion. |

Submission shape:

```json
{"answers": [{"question_id": "<question UUID>", "submitted_answer": "<exact option>"}]}
```

For true/false questions, `submitted_answer` is a JSON boolean. The submission
must contain exactly one answer per assessment question. Missing, duplicate,
foreign, unknown IDs, invalid options, wrong answer types and extra fields return
422 without saving answers or changing the attempt. Draft/partial saves are not
supported. Score, awarded points, correctness, skill levels and ownership cannot
be supplied by the client. Rejected attempts remain available for a corrected
submission. Completed or abandoned attempts return 409 on submission.

Inactive/missing assessments return 404 on start; empty, malformed or unsupported
question sets return 409. Already-started attempts can finish after retirement.
Retakes create separate attempts. Question keys and explanations are excluded
from every student execution/result response, including before submission.
The existing administrator question endpoint remains restricted to administrators.

## Scoring and evidence

Only existing `single_choice` and `true_false` types are supported. A choice must
exactly match a stored option, including case and whitespace. A boolean must be
a boolean, never a number or coerced string. Exact agreement with the backend
answer key earns all of the question's stored positive integer points; an
incorrect valid answer earns zero. No partial credit or negative marking.
`score` sums awarded points; `max_score` sums all question points, both at start
and submission. Unsupported types fail closed, with no fallback scoring rule.

Each skill is evaluated separately using its questions' point-weighted score.
At least **three distinct questions for that skill in this attempt** are required
to emit evidence. Otherwise no evidence row is created (unknown, not level zero).
No history, onboarding claims or other skills are used to fill missing evidence.

| Skill score / skill maximum | Provisional measured level |
| --- | --- |
| Below 40% | 0: no demonstrated proficiency in this assessment sample |
| At least 40%, below 80% | 1: foundational evidence |
| At least 80% | 2: basic applied evidence |

Integer cross-multiplication implements boundaries without floating-point
rounding. Levels 3–5 (independent, advanced, expert) are never inferred. This is
an explicit conservative product heuristic, **not a calibrated proficiency
instrument or proof of mastery**. Three questions are only the minimum sample
policy, not a statistical confidence guarantee; question quality and coverage
still matter. Difficulty metadata is editable in Phase 3 and is deliberately
not used as a proficiency multiplier. A level applies only to this attempt's
sample and must not be interpreted as a complete skill evaluation.

Evidence is append-only per attempt/skill with `evidence_source='assessment'`,
the authenticated user, skill and attempt IDs, and a timezone-aware `recorded_at`
equal to completion time. Existing creation/update timestamps are maintained by
the ORM/database. Retakes preserve historical and unrelated evidence. The
attempt, immutable question references and stored responses retain provenance.

## Transactions and concurrency

Start acquires the same assessment `FOR UPDATE` row lock used by Phase 3 question
editors. It validates the question set, calculates the maximum and inserts the
attempt in one transaction. The existing editor guard prevents any later question
changes once an attempt exists, preserving scoring content without new snapshot
tables. Direct database writers remain a trusted boundary and must respect this
immutability contract.

Submit selects the owned attempt `FOR UPDATE`, refreshing any cached ORM state.
Concurrent submissions wait for that row lock; after the winner commits, the
loser sees completed status and returns 409. Validation, responses, score,
completion and evidence share one transaction and one commit. Any exception
rolls back every write. Database integrity conflicts return a generic 409;
unexpected failures propagate as server errors after rollback. Responses are
serialized before commit so output validation failures also roll back. Existing
unique and composite foreign-key constraints remain a second line of protection.
There is no retry or partial commit inside grading.

## Verification

`tests/test_assessment_execution.py` covers lifecycle, exact scoring, maximum,
skill isolation, evidence boundaries and insufficient samples, provenance,
historical retention, privacy, ownership/roles, rejected payloads, retirement,
question immutability, repeats, unsupported types, rollback and concurrency.
Unsupported types are injected as detached objects because existing PostgreSQL
constraints already prohibit storing them. Concurrency uses two independent
PostgreSQL sessions and verifies a real row-lock wait before releasing the first
transaction. Rollback tests inject failures after SQL writes and before commit,
then verify a clean retry succeeds.

Tests use existing rollback fixtures; the concurrency test creates and removes a
UUID-named schema only in `trialshopy_test_db` for independently committed test
fixtures. No application data is generated or seeded.

Run the complete PostgreSQL backend suite from `backend`:

```powershell
& ../backend-venv/Scripts/python.exe -m pytest tests -q -p no:cacheprovider
```

Executed 2026-11-18 against PostgreSQL: **195 passed in 6.83 seconds**
(166 existing cases and 29 execution cases). No migration changes were needed.
