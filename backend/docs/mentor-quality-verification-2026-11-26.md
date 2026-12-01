# AI Mentor completion verification — 26 November 2026 (IST)

**Historical in-progress record; final continuation results are in the [27 November report](mentor-quality-verification-2026-11-27.md). Not a production-readiness certificate.** Original acceptance reference: [25 November report](mentor-quality-verification-2026-11-25.md). No evaluation assertions, cases, scores or thresholds were relaxed.

## Preservation and scope

Resumed the dirty `main` working tree. Existing source, migrations, frontend redesign, authentication, staff/learner workflows, and documentation are intended project work and are preserved. No reset, restore, migration, deployment, primary-database write, account deletion, model download, hosted AI call, or server restart was performed.

Tests use fresh disposable schemas in `trialshopy_test_db`; live evaluations use the existing synthetic students in guarded local `trialshopy_dev_db`. Raw logs, response exports, execution records and source hashes are retained under `docs/completion-evidence/current-2026-11-26/` and excluded from Git. Earlier evidence is retained. Browser screenshots, sessions, caches and generated build output are also excluded. The secret scan prints only filenames/rules/line numbers, never matched values.

## Fixes

- Preserved the deterministic no-code print/None response and follow-up handling.
- Completed explicit deterministic first-priority advice and unknown-skill weakness filtering. Record-derived rankings remain authoritative.
- Withhold incomplete or still-defective practice drafts after a failed rewrite. Neutralize solved starters to literal input data plus a placeholder, including when execution is disabled. Require an explicit percentage denominator. Prepared dictionary/loop fallback exercises disclose their origin, define expected output and edge cases, and contain no solution.
- Compile visibly indented unfenced learner code even when it is syntactically invalid. Route supplied “My Python code” attempts into review with compiler evidence. Intentional syntax-error demonstrations are allowed, but code claimed to be corrected is still checked.
- Compare explicit output blocks and simple print comments with observed output; uncertain mappings are not asserted. Startup/resource pressure is distinguished from code exceeding its runtime budget; a timeout is not proof of an infinite loop. Unexplained child failure is `CheckerError`, not an invented memory diagnosis.
- Do not infer built-in list semantics from a custom method's name. Reject generator/decorated/redefined/rebound function assumptions. Failed or unexecuted snippets do not certify runtime values. Conservative extraction and execution limitations are disclosed.
- Correct range-end claims without allocating enormous ranges. A failed concept draft is removed, rather than retained beside a correct definition. Prepared runnable loop, variable and recursion examples include short, correct traces; re-explanations use a different example. Non-coding concepts no longer automatically demand toy code. Acronym context survives genuine follow-up questions. A narrow numeric-list function fallback addresses omitted requested functions and is explicitly disclosed.
- Background warm-up loads embeddings before chat and uses the same context allocation as chat, avoiding a first-answer runner reload. Already-resident models are not unnecessarily reloaded at startup. State reads/writes are locked, thread-start failures clear the in-flight flag, and cold request timeouts remain explicit 503 responses with Retry-After. Warm request timeouts remain 504. The accepted configured answer budget remains 60 seconds.
- Restricted execution is disabled in production, multi-tenant and unset/unrecognized environments; an acknowledgement cannot bypass this. Production readiness rejects an unknown schema. Output and per-process concurrency limits remain enforced. No hardened isolation boundary is claimed.
- Removed accidental alternate-build type paths from `frontend/tsconfig.json`. Verification builds use an ignored separate tsconfig through the documented Next.js `tsconfigPath` option.
- Full-diff review found that staff accounts may have no email while the account-list response required one. The nullable response field now matches the model, with a regression test.

## Verification ledger

Fresh results will be finalized here after all checks complete. Initial fresh results: full backend 1,109 passed (exit 0); Mentor 558 passed (exit 0); frontend 48 passed (exit 0); TypeScript/lint/build exit 0. The initial Local evaluation was 29/35 (exit 1), with localhost as its only contacted host. All six failed answers are preserved and drove subsequent corrections. The first complete default browser run was 34 passed/1 failed (exit 1); its dashboard data-loading timeout passed unchanged on isolated recheck (1 passed, exit 0). No timeout or assertion was changed.

A later backend run had 1,125 passed/1 failed and Mentor 574 passed/1 failed (both exit 1): the timeout-message regression expected the configuration name. The message now names the unchanged `MENTOR_TIMEOUT` budget without recommending an increase; the existing test was retained. Subsequent targeted checks passed 76/76 (exit 0).

## External acceptance and deployment gates

- **Human Hindi/Hinglish teaching acceptance is pending.** No genuine Hindi-speaking teacher/reviewer was available through this session. Assistant-written/editorially reviewed fallbacks and automated language heuristics are not human sign-off. A teacher must review factual correctness, naturalness, beginner comprehension, repetition, and simpler follow-ups across fresh answers, including topics outside the prepared lessons.
- General model prose remains heuristic-checked; arbitrary natural-language claims and all possible exercise semantics cannot be proven by these checks. Explicit safe fallbacks may reduce answer coverage. Passing evaluation keywords does not establish teaching quality.
- The subprocess shares the service identity and has no filesystem/network deny boundary. Compilation/static analysis still run in the parent. Concurrency limits are per worker, and Linux isolation behavior has not been certified on this Windows host. Keep execution disabled in production; no acknowledgement constitutes hardening.
- The read-only production configuration audit returned exit 1: the preserved configuration is development with HTTP frontend origin. Local-only Ollama, approved models, the 60-second budget, signing-secret minimum length, and fail-closed production/multi-tenant execution checks passed. No secrets or configuration files were modified, and the audit opened no database connection.
- Existing primary schema/data were not migrated or changed. Deployment still requires operator-owned TLS, secrets, schema verification, resource capacity, and the pre-existing privacy/hardware/voice acceptance gates. Nothing was deployed.

## Review and Git classification

`backend/scripts/audit_worktree.py` inventories every changed/untracked Git candidate, hashes it, classifies source/configuration, dependencies, tests/tooling and documentation, and scans for literal credentials. Initial scan: 315 candidate files, no unclassified files; three credential-URL matches were inspected and are deliberately invalid validation fixtures (`example.com`/localhost), not real credentials. Generated and private artifacts remain local under ignore rules. Final commit/push evidence is recorded after verification.
