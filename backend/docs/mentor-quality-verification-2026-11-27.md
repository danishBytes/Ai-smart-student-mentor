# Completion verification — 27 November 2026 (IST)

The executable verification plan is complete, with unresolved failures below. This is not a production-readiness or teaching-quality certificate. It continues the [26 November verification](mentor-quality-verification-2026-11-26.md); historical failures and acceptance criteria are preserved.

## Process and data boundaries

PID 36656 was already absent and port 8200 was vacant when inspected. The existing `tests.mentor_live_server` was started on 8200; its serving PID is 17316. No process was stopped. Ports 3000 and 8000 retained PIDs 25928 and 18784. Separate browser verification services use 3100/8100 and 3200/8200, with separate Next.js output and TypeScript configuration files.

Backend tests and migration round-trips use disposable schemas in `trialshopy_test_db`. Real-model evaluations use guarded local `trialshopy_dev_db`. No primary database writes, production migrations, account deletions, model downloads, hosted AI calls, or deployment were performed by this verification.

Raw logs, reports, source hashes, and audits are retained locally in the ignored `docs/completion-evidence/current-2026-11-26/` directory, with `20261127` filenames. Browser failure artifacts and synthetic authentication sessions remain ignored. No evaluation assertions or time limits were weakened.

The exact-prompt verification runner now resolves its output path before switching to the backend directory, ensuring the shared setup loads `backend/.env` when invoked from another directory. The reliability runner accepts an optional output path so a fresh run does not overwrite historical evidence. Both scripts passed compilation and fresh end-to-end execution. Final staging also found whitespace errors and two cp1252 Markdown files: 15 files received SQL-documentation whitespace, EOF-only cleanup, or UTF-8 documentation conversion. Python syntax trees were checked for equality; other source changes were trailing-blank-line-only. No application behavior was changed in this continuation.

## Completed checks

| Check | Result |
| --- | --- |
| Full backend suite | 1,130 passed; four deprecation warnings; exit 0 |
| Frontend unit tests | 48 passed; exit 0 |
| TypeScript, lint, production build | All exit 0; isolated build directories keep the port-3000 build untouched |
| Migration upgrade/downgrade and drift | Passed; known redundant `users_email_key` baseline drift remains |
| npm production vulnerability audit | Zero reported vulnerabilities; exit 0 |
| npm full vulnerability audit | Seven moderate advisories in development tooling; exit 1 |
| Python dependency consistency | `pip check`: no broken requirements |
| Code-checker probes | Disabled mode verified; explicit test mode correctly exercised valid code, intentional errors, resource limits, and blocked operations |
| Initial full browser suite | 31 passed, four failed; exit 1 |
| Sequential campus recheck | All six passed in 41.7 seconds; assertions and timeouts unchanged |
| Live Mentor browser suite | All four passed in 1.9 minutes: desktop, mobile, student isolation, and onboarding routing |
| Local real-model suite | 34/35; exit 1; p50 21.8 seconds, maximum 53.8 seconds; only localhost contacted |
| Broader live suite | 56/56; exit 0; baseline 21/21, extended 27/27, repeated regressions 8/8 |
| Academic suite | 38/38; exit 0; two rounds; p50 13.3 seconds, maximum 27.1 seconds |
| Exact-prompt transport checks | Five HTTP 201 responses; exit 0; semantic defects remain below |
| Warm/repeated/concurrent probe | Three repeated HTTP 201 responses; concurrent HTTP 201 and retryable 503; maximum 14.861 seconds; exit 0 under the existing busy-admission criterion |
| Supplemental generated-code diagnostics | Local, live, academic, and exact reports inspected; original scores preserved; findings qualified below |
| Python installed-package vulnerability audit | Two advisories in `fpdf2 2.8.3`; exit 1 |
| Production configuration audit | Exit 1: development environment and HTTP frontend origin; fail-closed execution checks passed |

The first browser failure occurred at the five-second academic-data visibility assertion while the page still displayed loading indicators. Three subsequent campus failures depended on the missing roadmap/support/audit records. Concurrent model and verification workloads were active; that is context, not a proven root cause. The unchanged campus workflow passed all six tests when rerun sequentially. The original failures remain evidence of timing sensitivity; the full initial run is not relabelled as passing.

The Local suite's remaining failure is the Hindi variable re-explanation: the answer omitted the expected variable terminology and used confused invented terminology and a clothing/box analogy. Reading the saved answer confirms a teaching-quality problem, not merely an overly narrow keyword matcher. The preceding answer passed automated checks but also contains unnatural terminology. Human teaching acceptance remains unresolved despite the improved 34/35 score. All six previously failing Local cases passed this run; model nondeterminism produced the new failure.

Supplemental saved-answer code diagnostics and editorial inspection found problems beyond that score:

- The first Hinglish loop lesson presents an unindented loop and claims it prints 0 through 4. The application appends an accurate `IndentationError` warning, but still publishes the defective lesson. Its simpler follow-up uses a correct prepared example. The first answer passes the suite's keywords; it is not an acceptable runnable example.
- The RAG follow-up uses `eval` in a misleading retrieval/generation analogy. Its constructed formula retains an assignment operator, so it is not a valid expression. Restricted checking refuses `eval`; no such expression was executed in verification. The opening RAG answer also incorrectly claims RAG prevents fabricated facts.
- Diagnostics compare exercise expected output with an intentionally unsolved starter's empty output. Those mismatch warnings are not themselves exercise defects. The list/tuple task's literal tuple and placeholder are a valid unsolved starter on inspection, despite the supplemental checker's conservative warning. Dictionary/loop starter output warnings receive the same qualification.

The diagnostic report preserves the original evaluation score and does not constitute a stronger automated pass certificate. These examples reinforce the unresolved general teaching-quality gate.

Editorial sampling of the passing broader live suite also found an outdated claim that Python dictionaries are unordered, a confusing recursion analogy, and mixed strength/weakness prose around a correct deterministic skill-gap summary. The 56/56 heuristic result does not certify those explanations. Its measured response latency was p50 11.1 seconds, p90 14.5 seconds, maximum 20.6 seconds.

The exact-prompt run confirms that the no-code print/None question receives a conditional explanation and clearly labelled example, rather than an invented claim about the learner's unseen program. However, the Hinglish first-priority follow-up incorrectly says Python has not been assessed, contradicting its own correct deterministic summary. The opening loop lesson again contains an unindented loop plus an error warning; the follow-up uses a correct prepared lesson. Five successful HTTP responses are therefore a transport result, not five teaching-quality passes. Both sampled academic Hindi recursion responses use the same explicitly disclosed, correct prepared countdown example after the original draft failed checks; they do not establish the model's unaided Hindi explanation quality.

Visual inspection covered saved desktop skill-gap, citation, timeout/error and mobile-answer screenshots, plus fresh viewport captures at 1366×900 and 390×844. Both viewport widths matched document scroll width. The fresh captures showed the header at the expected top position; full-page captures include fixed elements at their scroll offsets. Numbered advice items visibly restart at 1 in the inspected answer; that formatting issue remains. Automated checks covered typed-message preservation on a simulated 504, citation expansion, history reload, and mobile width. This does not replace physical-device or screen-reader acceptance.

The installed-package Python audit used a temporary scanner environment with `--path backend-venv/Lib/site-packages` to inspect the application's actual packages. It reported `CVE-2026-114610` / `GHSA-wqw6-wpr3-45rh` (SVG reference expansion resource consumption) and `CVE-2026-114609` / `GHSA-rw7v-4hrq-x6r9` (resource dereferencing through image/HTML/SVG rendering), both with a reported fix in `fpdf2 2.8.8`. No dependency upgrade was performed. An earlier scan of the temporary scanner environment reported pip advisories; that result is not the application dependency audit. The PDF service search found no `image()` or `write_html()` call, but that limited inspection is not a security clearance.

The code-checker probe is diagnostic, not an isolation certification. Imports, filesystem access, dynamic execution, and introspection were refused. An infinite loop reported `Timeout`; an oversized allocation reported `MemoryError`; a valid smaller allocation completed. The print/None example produced `5` and `None`. Its observed wall time under load was 6.482 seconds, so the configured execution budget must not be described as an end-to-end latency guarantee.

The reliability run did not force a model unload or stop the shared Ollama service. It establishes the recorded warm/repeat/busy behavior, not a fresh cold-start guarantee. Supplemental code diagnostics found no additional flagged snippets in the live or academic report; the exact run reproduced the opening loop's indentation failure.

## Primary database audit

An explicitly read-only transaction confirmed schema revision `d4f901b36708`. Six table fingerprints differ from the saved 24 November baseline: `learning_milestones`, `mentor_conversations`, `mentor_messages`, `mentor_requests`, `refresh_sessions`, and `student_resource_progress`. No beginning-of-turn fingerprint exists, so attribution and unchanged-since-turn-start claims are not possible. The comparison is not evidence that these verification commands wrote to the primary database.

The final read-only audit matched all table fingerprints from the first audit in this turn (07:01:29–07:28:45 UTC / 12:31:29–12:58:45 IST). The older-baseline differences remained the same. A separate read-only development-database export preserved 888 synthetic evaluation messages dating from 25 November onward; it remains excluded from Git.

## Remaining acceptance gates

Human Hindi/Hinglish teaching review, real microphone/phone/kiosk testing, assistive-technology acceptance, institutional/privacy review, and production hosting hardening remain external gates. Automated keyword checks cannot certify general teaching quality. Restricted subprocess execution remains unsuitable as a hostile-code isolation boundary and is disabled in production/multi-tenant/unrecognized environments.

The working tree includes the existing platform, learner/staff workflows, migrations, frontend redesign, Mentor changes, tests, and documentation. The candidate audit found no unclassified files; its three credential-shaped matches were inspected and are intentionally invalid URL fixtures. Raw evidence, secrets, uploaded records, database backups, sessions, and generated builds are excluded from publication. Commit and push occur only after verification and the staged-file audit; their resulting commit identifier is reported separately.

After formatting cleanup, the full backend suite again passed 1,130 tests (89.04 seconds; four deprecation warnings). Frontend unit tests again passed 48/48, and TypeScript, lint, and the isolated `.next-final` build all exited 0. The staged audit covered 314 added/modified text files plus four deletions, found no unexpected secrets or private artifact paths, and verified only the recorded EOF changes against earlier application-source hashes. `git diff --cached --check` passed after normalization. Final listeners remained 3000/PID 25928, 8000/PID 18784, and 8200/PID 17316. Isolated verification services remain available for review.
