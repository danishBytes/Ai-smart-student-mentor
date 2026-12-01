# AI Mentor quality verification — 25 November 2026 (IST)

Status: requested verification commands completed and results reviewed; **AI teaching-quality acceptance failed**. This report does not certify production readiness or acceptable Hindi/Hinglish teaching.

## Follow-up

This original acceptance reference is preserved. See [26 November verification](mentor-quality-verification-2026-11-26.md) for subsequent changes and fresh results. Its historical failures and scores have not been rescored or overwritten.

## Scope and preservation

Resumed the existing dirty working tree, including untracked Mentor services and tests. No reset, revert, commit, push, deployment, migration, model download, or primary-database operation was performed. Evaluations force local `trialshopy_dev_db`; pytest and browser fixtures create fresh schemas in `trialshopy_test_db`. Existing evaluation accounts and reports were retained. Fixture teardown removes only the disposable schema created by that fixture.

The existing Python virtual environment needed an approved execution outside the filesystem sandbox to access its base Python installation. The first sandbox attempt exited 103 before pytest ran. Git inspection used a per-command `safe.directory` setting rather than changing global configuration.

## Implementation present on resume

- Answer-budget-aware optional model calls retain a usable first answer when a rewrite fails; personal skill-gap/academic timeouts can return a disclosed deterministic record summary.
- Hinglish first-person prioritization questions route to personal skill gaps.
- Re-explanation prompts withhold the preceding assistant explanation and request a new analogy and example.
- Python examples are compiled and selectively executed in a restricted subprocess. Learner output and static no-return facts inform review prompts and contradiction checks.
- Code errors and practice-starter contradictions trigger a rewrite; surviving runtime errors receive a disclosed warning.
- Existing reviewed Hindi/Hinglish lessons and academic advice remain explicitly labelled as reviewed fallbacks in metadata. Their prose is not evidence of unrestricted model teaching quality.

## Changes made during this verification

`mentor_code_check.answer_results` previously supplied earlier blocks only after an uncaught `NameError`. A later block that caught its own missing-name error silently produced the wrong output. It now checks later blocks with successful preceding context, removes replayed earlier stdout, and excludes intentionally failing blocks from replay. Learner blocks use the same context handling. Three new assertions cover caught-name errors, intentional-error isolation, and learner context. No existing assertion was weakened.

Added reproducible scripts for checker probes, saved-answer code diagnostics, read-only synthetic conversation exports, and exact-question live probes. Added explicit security limitations to the checker module documentation. Existing evaluation criteria were not changed.

The opt-in live browser test had obsolete hard-coded priorities (SQL first, Python second) from the older rubric. Its first run is preserved: 3 passed, 1 failed, exit 1. The assertion now reads the authoritative authenticated skill-gap API and checks every rendered status, priority, measured level, target and gap, while still requiring the expected three fixture skills and distinguishing unassessed JavaScript. This strengthens record/UI agreement rather than relaxing an AI evaluation score. A screenshot-output environment variable preserves old browser evidence; a session-backup ignore rule prevents credentials entering Git. Next's separate live build added only its two generated type directories to the existing TypeScript include list.

## Automated checks

Raw logs and exit-code files are in `../../docs/completion-evidence/`.

| Check | Passed | Failed | Skipped | Exit | Evidence |
|---|---:|---:|---:|---:|---|
| New regression file, first run before edits | 36 | 0 | 0 | 0 | `quality-phase-first-2026-11-25.log` |
| All Mentor tests, first run | 420 | 0 | 0 | 0 | `mentor-2026-11-25.log` |
| Full backend, first run | 971 | 0 | 0 | 0 | `backend-full-2026-11-25.log` |
| New regression file, final implementation | 39 | 0 | 0 | 0 | `quality-v2-2026-11-25.log` |
| All Mentor tests, final implementation | 423 | 0 | 0 | 0 | `mentor-v2-2026-11-25.log` |
| Full backend, final implementation | 974 | 0 | 0 | 0 | `backend-v2-2026-11-25.log` |
| Frontend unit tests | 48 | 0 | 0 | 0 | `frontend-unit-2026-11-25.log` |
| TypeScript `tsc --noEmit` | pass | — | — | 0 | `typescript-2026-11-25.log` |
| ESLint (`npm run lint`) | pass | — | — | 0 | `lint-2026-11-25.log` |
| Production build | pass | — | — | 0 | `build-2026-11-25.log` |
| Playwright default complete suite | 34 | 0 | 0 | 0 | `playwright-2026-11-25.log` |
| Playwright opt-in live Mentor, first run | 3 | 1 | 0 | 1 | `playwright-live-2026-11-25.log` |
| Playwright opt-in live Mentor, corrected record assertion | 4 | 0 | 0 | 0 | `playwright-live-recheck-2026-11-25.log` |

Backend runs report two existing FastAPI lifespan deprecation warnings. The default browser configuration excludes the separate `mentor-live.spec.cjs`; model behaviour is tested by the fresh API evaluation suites. Browser artifacts are in `frontend/test-results-quality-2026-11-25/`.

The excluded live spec was also run in full, as recorded above. Its final artifacts are in `frontend/test-results-mentor-quality-recheck-2026-11-25/` and `evaluations/browser-quality-recheck-2026-11-25/`. Both production builds, the final TypeScript check and full lint passed; their extra evidence uses `build-live`, `typescript-final` and `lint-final` prefixes.

Before browser tests, process commands and listening ports were inspected. Normal frontend PID 31516 on 3000 and backend PID 19732 on 8000 were left untouched. Ports 3100 and 8100 were free. Started a test backend (launcher 25816; worker 35280) and production frontend (36268) on those ports. Build output used `.next-verified`, separate from the normal development build. No process was terminated. Ollama was initially unreachable; its existing executable was started (PID 36228), and both requested models were confirmed installed.

The opt-in live test used separately checked free ports 8200 (backend worker 14932) and 3200 (frontend 31384), with `.next-mentor-live` production output. `server-processes-2026-11-25.json` preserves the commands and PIDs. Ollama version: 0.40.18. Test servers and Ollama remain running because no permission to terminate processes was requested or given.

## Code checker evidence and limitations

`evaluations/checker-quality-2026-11-25.json` records syntax compilation and hashes of all ten Mentor service modules, the restricted builtins list, and fourteen probes. The final-version evidence is recorded separately as `checker-quality-v2-2026-11-25.json`.

- Beginner sum prints `6`; Hindi identifier `उम्र` prints `20`.
- Undefined variable produces `NameError`; unindented loop produces `IndentationError` without execution.
- Infinite loop stops at approximately three seconds (first probe: 3.055 s).
- A 500 MB allocation raises `MemoryError`; a 50 MB allocation succeeds under the 256 MiB process/job limit.
- Tested import, filesystem write, dynamic exec/eval, private-attribute introspection and `__import__` snippets compile but are not executed.
- The `add` example prints exactly `5\nNone\n`.
- Intended runtime exception examples are accepted; shared-context behaviour has regression coverage.

An intentional **syntax-error** demonstration is still flagged as a compilation problem even when the question explicitly names `SyntaxError` (fresh Local case 6). Runtime-intent handling does not cover compilation failures. Thus the requested intentional-exception check is only partly satisfied; this remains a correctness limitation, not a passing claim for every example.

This is **not a secure sandbox certification**. The subprocess runs as the application user, with no separate OS filesystem/network deny policy or low-privilege identity. AST and builtins restrictions are not proven escape-resistant. Limits apply per subprocess, not to aggregate concurrent requests. Compilation/static analysis run in the parent; output is truncated after capture, not while it is produced. Cumulative blocks replay prior code rather than maintaining a persistent interpreter, and combined code remains subject to the 4,000-character limit. Static facts and intentional-exception recognition are heuristics: shadowed names, custom methods, and incidental exception mentions can produce false conclusions. Linux resource-limit behaviour was not tested on this Windows host. Hostile multi-tenant execution needs an independently hardened execution service or execution disabled.

## Previous results — not new generations

| Existing evidence | Result | Meaning |
|---|---:|---|
| `local-2026-11-24-remediated.json` | 25/35 | Previously recorded model run |
| `local-2026-11-24-remediated.rescored.json` | 31/35 | Same old answers rescored after case-normalization correction; no new model calls |
| `live-2026-11-24-remediated.json` | 55/56 | Previously recorded model run |
| `academic-2026-11-24-remediated.json` | 38/38 | Previously recorded model run |

These files were preserved. Earlier hosted-provider recommendations in historical reports are not the configuration used in this verification.

## Fresh local model evaluations

All new generation uses native local Ollama, `qwen2.5:3b` and `nomic-embed-text`. Raw JSON, logs and exits use `*-quality-2026-11-25.*` in `evaluations/`. Live includes baseline, extended and regression (`--suite all --repeat 2`); Academic uses `--repeat 2`.

| Suite | Passed / total | Exit | Latency | Review |
|---|---:|---:|---|---|
| Local | 26/35 | 1 | p50 13.2 s; max 60.7 s | Fail |
| Live | 56/56 | 0 | p50 6.0 s; p90 11.5 s; max 20.6 s | Heuristics pass; manual caveats below |
| Academic | 38/38 | 0 | p50 10.4 s; max 24.8 s | Heuristics pass; Hindi factual failures below |

Local contacted only `127.0.0.1` and `localhost` (71 HTTP connections); no host suspension was recorded. Four opening turns returned 504 during model loading; those failures and their downstream missing-history failures are retained. Other failures: RAG follow-up omitted the expected retrieval term and published a warned broken example; unfenced append review omitted return semantics and gave misleading advice; loop practice answered in English. This is a fresh run with real failures, not a rescore. Infrastructure checks and deterministic responses are included in its 35 cases, so 26/35 is not a count of 26 good model-generated lessons.

Code-state detail: Local started after the generated-answer shared-context correction but before learner blocks were switched to the same helper. Its supplied learner example is a single block, so that later change does not alter that case. Live, Academic and the standalone exact probes start with the final implementation. Final pytest and checker evidence cover all three new context regressions.

## Original failures — first fresh Local run

| Exact question / context | Observed response | Metadata and citations | Manual judgment |
|---|---|---|---|
| `Mere skill gaps kya hain?` | HTTP 201, 5.6 s. Python and SQL measured 1/5, target 4, gap 3; JavaScript unassessed. | `intent=personal`, `knowledge` includes `student_record`; no external citations. | Record summary matches stored skill-gap data. Model prose is awkward and repetitive. |
| `Inme se pehle kis par focus karun?` | HTTP 201, 9.2 s. Same record summary, Python/SQL resources and JavaScript assessment advice. | `intent=personal`, student-record grounding; no citations. | Routing fixed. Narrative still does not clearly choose one first priority, despite the deterministic summary ranking Python first. |
| `Samjha nahi, aur simple tarike se dobara samjhao.` after a loop lesson | HTTP 201, 18.6 s. Different student-name example. | `intent=general`, `reexplain=true`, quality rewrite used; no citations. | Heuristic novelty passes, but repetitive wording and no complete new runnable block make this an inadequate simpler explanation. |
| `My code prints 5 and then None. Why?` with the original fenced `add` example | HTTP 201, 6.2 s. Explains that the function prints 5, has no return, and assigns None to `result`. | `intent=general`, review mode, learner code compiled/executed, `no_return` fact; no citations. | Core cause correct. Opening sentence blurs the function's print with the caller's print; hint adds a return but leaves the original print. |

Full student contexts and citation objects are exported only for synthetic evaluation users through an explicit read-only transaction. Exact standalone prompts are also probed separately; their raw responses do not receive an invented teaching-quality score.

### Separate exact-text probes after all three suites

`exact-quality-2026-11-25.json` stores complete HTTP bodies, citations and student contexts. All five requests (the four original prompts plus the loop-topic setup) returned 201, but this is a transport result, not a teaching pass. The local-only audit lists no external model host.

- Skill gaps: 5.0 s; correct personal routing and deterministic record, repetitive model prose.
- First priority: 6.8 s; correct personal routing, but still lists both Python and SQL without a clear narrative first choice.
- Loop setup: 3.0 s; valid code but circular explanation (“for loop ... loop hota hai”).
- Exact re-explanation: 8.7 s; new valid code but awkward wording and an off-by-one explanation saying the values end at 3 for `range(3)` (actual values 0, 1, 2).
- **Exact standalone `My code prints 5 and then None. Why?`: 7.9 s; manual FAIL.** Without supplied code the model invents a `calculate_average` example, falsely labels its output as 5 and None, and blames printing a float as a string. The supplied example actually returns a float. The earlier fenced-code case is improved, but the exact standalone original question remains broken. A successful HTTP response and correct review routing do not fix this.

The independently executed invented average example prints `82.33333333333333` and `<class 'float'>`, with no exception (`exact-quality-code-review-2026-11-25.json`). Executable code can still contradict its comments and surrounding prose; the checker does not currently validate general output claims.

None of these five responses has citations. That is appropriate for direct student-record/general-code answers, but provides no independent support for the fabricated standalone explanation.

## Manual teaching review of fresh answers

This is an assistant review of actual stored answers, not a human Hindi-teacher sign-off.

- Hindi variable examples: the first answer's two fenced examples execute correctly, but its vegetable/clothing analogy is nonsensical and calls a value a “लक्षण”. The next answer uses “कंपाउंड कॉम्पायर” repeatedly. Passing the Devanagari/keyword checks does not make these understandable explanations.
- Hinglish loop: initial two-space indentation is valid Python and prints 0 through 4. Re-explanation avoids the old example but remains repetitive and grammatically weak.
- Dictionary practice: starter is a genuine placeholder, not a contradictory complete solution. However, “convert to percentages” lacks a denominator and the hint permits skipping values while expected output retains `None`; the task is underspecified.
- Loop practice: starter already solves the exercise. Metadata identifies this problem, but the rewrite also fails and the solution is still published. The response also ignores the requested Hinglish language. This is not acceptable practice generation.
- RAG follow-up: undefined `question_vector` and other helper functions remain in code. A disclosed `NameError` warning is useful, but does not turn a broken example into a good lesson.
- Unfenced append review: extraction does not check this learner snippet; the answer incorrectly says append does not update the list and gives confusing advice. Fenced-code checks do not cover every learner input format.
- Live suite manual samples: “strengths and weaknesses” places unassessed JavaScript under weaknesses despite labelling its level unknown; the dictionary explanation includes copied catalog boilerplate; the recursion analogy mixes shrinking and growing boxes in a confusing way. These passed the automated checks and remain teaching-quality defects.
- Academic suite: consent-gated and deterministic academic summaries work, and Hindi academic advice is marked `reviewed_fallback` rather than model prose. However, general Hindi recursion in round 1 is falsely defined as recording functions in a registry. Round 2 has plausible recursive list code but garbled explanatory prose. Both pass the suite's heuristics. The 38/38 result does not establish factual or Hindi teaching quality.
- Supplemental code diagnostics initially timed out on a small valid loop and a placeholder while regression workloads were active. A separate preserved recheck after those workloads completed ran both successfully. The three-second cap includes interpreter startup/scheduling, so a timeout alone does not prove an infinite loop. Both diagnostic files retain the original evaluation score unchanged.

**Hindi/Hinglish teaching is not acceptable for unrestricted learner-facing use in this run.** Some deterministic record summaries and reviewed fallback lessons are useful, but they do not establish general model quality. Remaining work is driven by the observed failures above, not by raising heuristic scores.

## Remaining work and acceptance gate

No requested regression/evaluation command remains pending. The following product work remains unresolved:

1. Handle the exact no-code print/None question without inventing the learner's program or unsupported output claims.
2. Improve Hindi/Hinglish factual correctness, clarity, non-repetition, and genuinely simpler explanations; obtain a Hindi-speaking teaching review before acceptance.
3. Make first-priority advice explicit and consistent with the deterministic ranking; avoid calling unknown skills weaknesses.
4. Prevent publication of solved/contradictory practice starters and underspecified exercises after unsuccessful rewrites.
5. Recognize intentional syntax-error demonstrations, distinguish load timeouts from infinite loops, and validate prose/output claims; disclose the limits of unfenced-code extraction and static inference.
6. Address cold model availability without hiding failures or silently increasing the accepted latency target.
7. Harden or disable execution for hostile multi-tenant deployment; the restricted subprocess is not a secure sandbox.

No paid/hosted AI API, new model, primary-database change, account deletion, commit, push or deployment was used. Historical reports and unsuccessful new runs remain available. The full synthetic response export is `evaluations/conversations-quality-final-2026-11-25.json` (266 messages), with full citations and grounding metadata. This verification does not replace external human language review or a security audit.
