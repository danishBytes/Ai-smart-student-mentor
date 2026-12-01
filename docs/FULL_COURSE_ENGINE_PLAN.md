# Full course engine implementation plan

24 November 2026. This is an implementation proposal, not an implemented feature or migration authorization. All development and migration rehearsal must use isolated schemas in `trialshopy_dev_db`. Do not migrate `trialshopy_db` without a separate release decision.

## Existing progression and its boundary

### Progression review (verified against the code, 24 Nov 2026 remediation pass)

| What is saved | Where | What it means | What it does NOT mean |
|---|---|---|---|
| Mentor conversations and messages, citations, response metadata | `mentor_conversations`, `mentor_messages` (`app/models/mentor.py`) | The learner can reopen a chat; the Mentor re-reads up to 12 recent turns (trimmed to a context budget) | No lesson position, no record of what was understood, no grade. A practice task answered in chat is never scored or stored as an attempt |
| Roadmap versions and ordered milestones | `learning_roadmaps`, `learning_milestones` (`app/models/learning_progress.py`) | A personalised, versioned resource plan built from skill gaps; superseded versions archived | Not a curriculum: milestones are resources/reassessments, not lessons with objectives, prerequisites or checks |
| Resource progress (percent, minutes, completed_at) | `student_resource_progress` | What the learner **reports** about an external resource | Not verified learning. Completing a resource triggers reassessment; it is not skill evidence |
| Assessment attempts and versioned skill evidence | intelligence/proficiency tables | Graded, deterministic evidence that sets measured skill levels (rubric v2) | Introductory banks only; no per-lesson mastery |
| Practical evidence submissions | `skill_practice_evidence` | Staff-reviewed coding/project evidence | No automated execution or grading |

UI disclosure added in this pass: the Mentor chat (English and Hindi) and the Roadmap progress card now state that chats and reported resource progress are saved but are not course completion, mastery or measured skill. The Mentor system prompt already instructs the model never to call a chat exercise graded or saved as completion.

**Conclusion:** Trialshopy has *persistent conversation continuity* and *persistent self-reported roadmap progress*. It has **no course engine**: no lesson sequence, no mastery decision, no unlocking, no lesson resume point.

The Mentor persists owned conversations and messages, validated citations and the context used for each answer. It reads recent turns to continue a discussion. This supports conversational continuity, not reliable mastery tracking.

`LearningRoadmap`, `LearningMilestone` and `ResourceProgress` persist versioned recommendations, ordered resource milestones, student-reported percentages/minutes, review dates and feedback. Archived plans retain snapshots. Completing a resource requires reassessment; it is not new measured skill evidence. Assessments produce graded, versioned skill evidence. Submitted practice evidence has a staff review workflow; there is no general code execution/grading service.

Missing: versioned lesson curricula, prerequisites, course enrollments, lesson resume positions, exercise banks, mastery decisions, lesson unlocks, remediation paths and course completion. Do not relabel saved conversations or a 100% resource report as a completed course.

## Curriculum and sequence

Start with one faculty-reviewed Python course, then add SQL using the same engine. Each lesson needs explicit prerequisites, measurable objectives, an explanation, a worked example, guided practice, independent practice, expected outputs, edge cases and a mastery check. Authors supply English, Hindi and Roman Hindi/Hinglish text; technical identifiers and code stay unchanged. A second reviewer approves correctness, language and rubric before publication.

| Stage | Python sequence | Exit evidence |
|---|---|---|
| Foundations | run a program; variables/types; input/output; comparisons; branches | predict output and fix a comparison bug |
| Beginner | loops; lists/tuples; dictionaries; functions; exceptions | implement and test a small function; explain mutation and exceptions |
| Intermediate | modules; files; testing; debugging; classes; complexity | tested CLI project, error handling, explanation of tradeoffs |
| Advanced | iterators; generators; typing; concurrency; API/data integration | reviewed project with tests, design justification and failure handling |

SQL sequence: tables/types → SELECT/filter/order → aggregates/grouping → joins → constraints/NULL → transactions → indexes/query plans → tested data project. A learner starts with placement questions or at foundations. Placement can satisfy specific prerequisites using equivalent versioned evidence; it cannot silently grant every lesson in a level. A prior course or self-reported experience alone is insufficient.

## Data model and invariants

Add new tables; preserve existing accounts, assessments, records and resource progress.

| Entity | Required fields and constraints |
|---|---|
| Course / CourseVersion | stable course ID; immutable published version; level; locale availability; rubric version; draft/published/retired state |
| LessonVersion | course version; stable lesson key; position; objectives; reviewed content; estimated effort; unique key and position per version |
| LessonPrerequisite | lesson and prerequisite IDs in same version; unique edge; cycle-free graph validated before publish |
| ExerciseVersion | lesson; type; prompt; starter code/data; public examples; private tests; constraints; hint ladder; grading rubric; resource limits |
| Enrollment | learner; pinned course version; started/updated/completed timestamps; unique learner/version enrollment |
| LessonProgress | enrollment/lesson unique pair; available/in_progress/submitted/mastered state; resume position; timestamps; revision counter |
| ExerciseAttempt | owner/enrollment; immutable exercise version; submitted artifact; idempotency key; queued/running/graded/error state; timestamps; grading evidence |
| MasteryDecision | objective, evidence attempt IDs, rubric version, score, pass/fail, reviewer/system actor, decision time; append-only |
| ProgressEvent | owner/enrollment; event type; causation ID; old/new state; unique idempotency key; audit timestamp |

A unique constraint plus row locking prevents double completion and duplicate awards. Store grading failures separately from learner failures. Record code-runner version and test-bundle hash. Retain the original submission for review within the institution's retention policy. Course version upgrades are explicit mappings with a preview; never erase or rewrite historical mastery.

## Mastery and unlocking policy

Proposed pilot rubric (requires faculty approval): at least 80% on an objective-aligned knowledge check, all essential coding checks passing, and a short explanation showing understanding. Critical safety/correctness checks cannot be averaged away. Advanced projects require a human rubric review. LLM feedback may explain a result but cannot assign authoritative scores or unlock lessons.

Unlock a lesson when every prerequisite objective has accepted mastery evidence in the pinned course version. Root lessons are immediately available. Unlock rules run server-side in the same transaction that records mastery. Never trust client percentages or a chat message saying “done.” A failed check leaves the lesson available for retry and provides targeted remediation. Keep prior attempts; rotate equivalent questions and use hint-assisted attempts for practice, followed by an independent check. Do not lock already mastered content after a failed practice attempt. Retired material remains readable to enrolled learners under the course retention policy.

Course completion requires mastery of every required objective and the final project signoff. Optional exercises cannot block it. Show the exact missing requirement and evidence behind every locked lesson. Reassessments can refresh evidence without deleting prior completion; policy changes require a new version.

## Services and API

Implement `course_catalog_service`, `enrollment_service`, `mastery_service`, `exercise_grading_service` and `course_progress_service`. Keep existing roadmap services intact. Connect a resource to an optional course version; show resource progress and course mastery as separate fields.

- `GET /courses`, `GET /courses/{id}/versions/{version}`: published curriculum and prerequisites.
- `POST /course-enrollments`: idempotent enrollment with ownership and consent checks.
- `GET /course-enrollments/{id}`: next available lessons, reasons for locks and evidence-backed progress.
- `PUT /course-enrollments/{id}/lessons/{key}/resume`: revision-checked checkpoint, no mastery effect.
- `POST /exercise-attempts`: authenticated, idempotent submission; return job ID.
- `GET /exercise-attempts/{id}`: owned grading state, public test feedback, hints and next action; never expose private answers.
- `POST /exercise-attempts/{id}/review`: authorized human project decision, audited and reversible by superseding decision.
- Admin draft/review/publish APIs: validate graph, rubric, content and test bundles before immutable publication.

For untrusted code, build a separate isolated runner with no network, no host mounts/secrets, non-root execution, ephemeral filesystem, CPU/memory/time/output limits, language allowlists, queue admission and per-user quotas. Do not use `exec` in the API process or send submissions to a paid API. SQL tasks run only against disposable per-attempt schemas/containers with restricted credentials. A runner outage yields retryable infrastructure error, never a failed learner grade.

## Learner flow and meaningful feedback

Show objective → example → task → submission → expected versus actual output → targeted hint → retry → mastery check → unlocked next lesson. Save draft/resume state explicitly. Feedback names the failing case, explains the mismatch without revealing hidden answers, and suggests the smallest next debugging action. Test at least a normal case, a boundary case and an error case. Label Mentor feedback as advice; label executable test results and teacher review separately. Preserve code and transcripts across refresh, logout and a second device.

Example beginner task: from `original = (10, 20)`, make a list copy and append 30. Expected values: `original == (10, 20)` and `edited == [10, 20, 30]`. Hint: convert before appending. Review catches tuple mutation, assigning the return value of `append`, and unintended mutation of an original list. Mastery check uses different values and asks why tuple `.append` raises `AttributeError` while tuple item assignment raises `TypeError`.

## Concrete Python v1 lesson graph (proposal for faculty review)

Each lesson key is stable across course versions. `→` lists prerequisites. M = mastery check type: K knowledge check (≥80%, rotated items), C coding check (all essential tests pass in the runner), E short written explanation (rubric-scored by staff in the pilot; LLM may only draft feedback).

| # | Key | Level | Prerequisites | Objectives (abridged) | Mastery |
|---:|---|---|---|---|---|
| 1 | `py.run` | Foundations | — | run a script; read a traceback's last line | K |
| 2 | `py.values` | Foundations | `py.run` | int/float/str/bool; `type()`; conversion; `ValueError` from `int("abc")` | K + C |
| 3 | `py.io` | Foundations | `py.values` | `print`, `input`, f-strings | C |
| 4 | `py.compare` | Foundations | `py.values` | `==` vs `=`; boolean logic; `SyntaxError` for `if x = 1` | K + C |
| 5 | `py.branch` | Foundations | `py.compare`, `py.io` | `if/elif/else`; nested conditions | C |
| 6 | `py.loops` | Beginner | `py.branch` | `for`/`range`, `while`, `break`; off-by-one tracing | C + E |
| 7 | `py.lists` | Beginner | `py.loops` | indexing, slicing, `append` returns `None`, aliasing, `IndexError` | K + C |
| 8 | `py.tuples` | Beginner | `py.lists` | immutability; `AttributeError` for `t.append`, `TypeError` for `t[0] = …`; tuple holding a list | K + C + E |
| 9 | `py.dicts` | Beginner | `py.lists` | keys/values, `KeyError` vs `.get`, counting pattern | C |
| 10 | `py.functions` | Beginner | `py.loops` | parameters, `return` vs `print`, default values, scope | C + E |
| 11 | `py.exceptions` | Beginner | `py.functions`, `py.dicts` | `try/except/else/finally`; choosing the exception type | C |
| 12 | `py.beginner-project` | Beginner exit | 6–11 | tested CLI tool (e.g. grade calculator) | C + staff review |
| 13–18 | `py.modules`, `py.files`, `py.testing`, `py.debugging`, `py.classes`, `py.complexity` | Intermediate | beginner exit (+ listed edges) | as in the stage table above | C + E |
| 19 | `py.intermediate-project` | Intermediate exit | 13–18 | tested project with error handling | staff rubric |
| 20–24 | `py.iterators`, `py.generators`, `py.typing`, `py.concurrency`, `py.api-data` | Advanced | intermediate exit | as above | C + E |
| 25 | `py.capstone` | Advanced exit | 20–24 | reviewed project with design justification | staff rubric |

SQL v1 follows the same pattern: `sql.tables` → `sql.select` → `sql.aggregate` → `sql.joins` → `sql.constraints-null` → `sql.transactions` → `sql.indexes` → `sql.project`, graded in disposable per-attempt schemas.

Placement: an optional placement check maps directly to lesson objectives (for example, passing the `py.compare` and `py.branch` items marks those objectives `mastered` with `source=placement`). Existing assessment evidence may pre-fill objectives only where an assessment item is explicitly mapped to that objective in the course version. Self-reported experience never unlocks anything.

## Lesson state machine and unlock algorithm

```
locked ──(all prerequisites mastered)──▶ available ──(first open)──▶ in_progress
in_progress ──(attempt submitted)──▶ submitted ──(grader result)──┬─ pass all mastery parts ─▶ mastered
                                                                 └─ fail ─▶ in_progress (remediation shown)
grader infrastructure error ─▶ submitted stays queued/retryable (never a learner fail)
mastered is terminal for that course version (a later failed practice attempt never re-locks it)
```

Server-side, in one transaction with `SELECT … FOR UPDATE` on the enrolment row:

```
record_attempt_result(enrolment, lesson, attempt):
    insert ExerciseAttempt result (idempotency key unique)          # duplicate submit = no-op
    decision = mastery_rule(lesson.mastery_parts, attempts_for(lesson), rubric_version)
    insert MasteryDecision(append-only)
    if decision.passed and progress(lesson).state != 'mastered':
        set progress(lesson).state = 'mastered'; insert ProgressEvent
        for child in lessons_with_prerequisite(lesson):
            if all(progress(p).state == 'mastered' for p in prerequisites(child)) and progress(child).state == 'locked':
                set progress(child).state = 'available'; insert ProgressEvent(unlock, cause=decision.id)
    if all required lessons mastered and final project signed off: set enrolment.completed_at
```

`mastery_rule` for the pilot: K ≥ 80% on a rotated form not used in the hinted practice attempt; every essential C test passes; E scored ≥ 2/3 by staff. Hint-assisted attempts count as practice only. Lock reasons are returned by the API as data (`{"lesson": "py.tuples", "missing": ["py.lists"]}`), never inferred by the client.

## Migration and preservation approach

- One new Alembic revision adding only new tables (`courses`, `course_versions`, `lesson_versions`, `lesson_prerequisites`, `exercise_versions`, `course_enrolments`, `lesson_progress`, `exercise_attempts`, `mastery_decisions`, `progress_events`). No changes or data rewrites to existing tables; optional nullable FK `learning_resources.course_version_id` only after review.
- Rehearse upgrade → downgrade → upgrade on `trialshopy_dev_db` only, with row-count and checksum comparison of all existing tables before/after. `trialshopy_db` is migrated only after a separate written approval and a fresh `pg_dump -Fc` backup.
- Seed content via an idempotent command that refuses any database other than `trialshopy_dev_db`/`trialshopy_test_db` (same guard as `seed_development`).

## Required tests before any pilot

Graph: cycle rejection at publish; unreachable lesson detection. Unlocking: root lessons available on enrolment; child unlocks only after every prerequisite; concurrent double submit creates one decision; two tabs/devices see the same state; failed practice never re-locks mastered work. Grading: runner timeout/memory/network/file escapes; infrastructure error leaves state retryable; golden right and deliberately wrong submissions per exercise. Privacy: ownership on every endpoint, faculty scope, consent gates. Version upgrade: mapping preview, no loss of mastery history. Language: each lesson's EN/HI/Hinglish text approved by a native reviewer.

## Delivery gates and estimates

Estimates assume one backend and one frontend engineer plus a curriculum/language reviewer, not a completion promise.

1. **Week 1: specification and content.** Approve objectives/rubrics, author ten foundation lessons, design screens and threat model. Gate: independent solution/test review and language review.
2. **Weeks 2–3: persistence and sequencing.** Add models/services/API and enrollment/resume UI. Gate: dev-only migration up/down rehearsals, preservation checks, cycle rejection, ownership, consent, concurrency and version-upgrade tests.
3. **Weeks 4–5: exercise runner and feedback.** Build isolated grading workers, queue/status UI and retries. Gate: escape/network/file-access tests, timeout/output/memory controls, idempotency, worker crash recovery, trusted golden submissions and deliberately wrong submissions.
4. **Week 6: mastery/unlocks and roadmap integration.** Server-side objective decisions and completion. Gate: prerequisites enforced across concurrent tabs/devices; infrastructure failure cannot lower mastery; self-reports cannot unlock lessons.
5. **Weeks 7–8: broader content and pilot.** Review intermediate/advanced units, projects and Hindi variants; learner usability and accessibility sessions; capacity, backup/restore and incident drills. Gate: signed teaching acceptance, measured learning outcomes, explicit production review and separate deployment authorization.

Production release is blocked until these gates, security/operational review and native-language acceptance are met. Automated pass rates alone are insufficient. No course engine tables, migrations, unlocks or code runner are implemented by this plan.
