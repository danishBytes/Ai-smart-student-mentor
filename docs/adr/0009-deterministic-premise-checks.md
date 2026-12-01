# ADR 0009: Student statements about their own performance are checked by the application, not the model

- Status: Accepted (implemented in `backend/app/services/mentor_grounding.py` → `check_premises`, `premise_checker`, used by `mentor_service.generate`)
- Date: 2026-11-21

## Context
Live evaluation with `qwen2.5:3b` showed the Mentor adopting false premises: for "Since I am failing DSA, what should I do?" (DSA at 79.2 %, status strength) the model answered "here are steps to address your failing grade in DSA" in one of two runs, directly under the computed record. Prompt instructions alone did not prevent it. Small models also invented or garbled subject names in Hindi answers.

## Decision
1. **Detect** first-person statements about performance with fixed patterns in English and Hindi ("I am failing X", "I'm weak in X", "my X marks are low", "I'm topping X", "X में फेल/कमज़ोर/अच्छा"). Match X to recorded subjects by full name, code, acronym (DSA, DBMS, OS) or a distinctive word ("networks", "maths").
2. **Compare** with the computed record: `contradicted`, `consistent`, `partly`, `no_marks`, `unmatched` (subject not in the record) or `unverifiable` (no consent or no records). "Failing" is contradicted at ≥ 50 % unless the subject is flagged; "weak" is contradicted only by a `strength` status; "strong" is contradicted by `needs attention`.
3. **State the result deterministically** in the answer ("Checking what you said against your record: …", Hindi equivalent), using only values already in the record. Without records the answer says the statement cannot be checked and is treated as self-reported.
4. **Constrain the model**: the prompt gets a PREMISE CHECK note with the verdict (no numbers); the system prompt distinguishes verified records from self-reported statements.
5. **Validate the output**: sentences that adopt a contradicted premise ("your failing grade in DSA") are removed unless hedged ("you said", "your record shows", "not"). Hindi academic answers also drop sentences that talk about a specific "विषय" without naming a recorded subject. Without usable records, sentences that blame a missing profile for missing marks are removed.
6. A statement that names a recorded subject routes the question to the academic record even if its wording would otherwise go to the skill-gap analysis.

## Consequences
- The correction never depends on the model; it is unit-tested (`tests/test_mentor_premises.py`) and was correct in every live run.
- Pattern detection is deliberately narrow; unusual phrasing ("DSA is killing me") is not detected and falls back to prompt instructions only.
- Removing sentences can leave a shorter or slightly disjointed answer; when everything is removed, an academic-specific fallback sentence is used.
- The Hindi subject check removes correct sentences that name a subject in Devanagari transliteration; the computed record and the flagged-subject line still carry that information. A stronger model is the real fix for Hindi prose quality.
