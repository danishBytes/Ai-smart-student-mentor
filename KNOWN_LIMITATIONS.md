# Known Limitations

What does not work yet, or works only under conditions. Updated 27 November 2026. See the [current verification report](backend/docs/mentor-quality-verification-2026-11-27.md) for fresh results and unresolved failures; historical passing heuristic scores do not establish teaching quality.

## Blocked by external dependencies

- **No real university integration.** No SIS/LMS/ERP connector and no university SSO / ID-card login. Academic data comes from a validated administrator import (approved export, JSON) or clearly labelled synthetic demo data (`ACADEMIC_SYNTHETIC_DATA=enabled`). Student department membership is set manually by administrators.
- **No kiosk hardware testing.** Proximity sensor, touch display, microphone array, directional speaker and OS lock-down have not been tested (checklist below).
- **No legal review.** DPDP / institutional privacy review has not been performed (see `SECURITY_AND_PRIVACY.md` section 11).
- **Deployed 1 December 2026** to the existing projects: frontend https://trialshopy.vercel.app (Vercel), API https://trialshopy-api.onrender.com (Render Free, Singapore), Supabase Postgres at `e6b1a9c3d742` with RLS on every public table, Supabase Storage bucket `academic-documents`, Cloudflare Workers AI (gemma-4 + bge-m3), Brevo SMTP. Live verification: 44/44 checks across student, faculty, admin and super-admin workflows. Pre-migration backup: `db-backups/supabase-prod-20261201-204220-pre-deploy.dump`.
- **Free-tier limits.** Render Free sleeps after 15 idle minutes (first request then takes about a minute) unless an uptime monitor pings `/health/ready`; Supabase Free pauses after about 7 idle days; Cloudflare Workers AI free allocation is 10,000 neurons per day, and no chat fallback (Groq) is configured, so the Mentor and knowledge answers fail until the daily reset if it is exhausted. The staff assistant's other tools need no model.
- **Primary database verified on 24 November 2026.** `trialshopy_db` is at `d4f901b36708`; `alembic check` reports no pending operations. A fresh archive and unchanged row fingerprints are in `db-backups`. Restricted runtime credentials are in the ignored `backend/.env.runtime`; use `python run_server.py` to activate them for the API. Existing processes must be restarted to use this launcher.

## Implemented but not fully verified

- **Voice with a real microphone** has not been tested in any browser (automated browsers have no microphone). Speech-to-text, text-to-speech, Hindi vs English recognition quality and the vendor-speech disclosure flow are untested with real audio. Firefox has no `SpeechRecognition`; the UI falls back to typing (verified in automated UI tests only).
- **Hindi PDF shaping**: Devanagari text is embedded and readable when `REPORT_FONT_DIR` points to suitable fonts (verified with locally installed Windows fonts), but correct conjunct/vowel-sign shaping needs the optional `uharfbuzz` package, which is not installed here. Unicode fonts are not bundled in the repository.
- **Mentor answer quality**: see `PROJECT_FINAL_AUDIT.md` for the live evaluations with `qwen2.5:3b`. Checks are heuristic; answers were read by hand. The application-computed parts of academic answers (notice, record, flagged subjects, premise check) are deterministic and were correct in every run, but the model's own prose still has problems:
  - **Roman Hinglish (24 Nov 2026):** the cause of Devanagari answers to Hinglish follow-ups was the prompt itself ("Do not use Devanagari" primed the model into it); the instruction now describes Roman Hinglish positively, with a fresh-request retry when the script check fails. Live: every Hinglish turn passed the script check in the final local run. The Hinglish is understandable but not always idiomatic ("Tuple ke beech ..."), and answers often open with the same phrase.
  - **Time-sensitive questions** (salary, job openings, which certification, exam codes/fees, latest version, cut-offs/dates) get a fixed, localised answer that points to official sources, without a model call. Detection is pattern-based (`live_data_topics`); unusual phrasings reach the model, where the certification caveat and URL scrubbing still apply. "Salary vs wage in accounting" is also treated as a salary question.
  - **Hindi prose is not reliable.** The skill-gap and academic summaries are deterministic and now localised (Hindi/Hinglish), but the model's own Hindi still contains nonsense words (24 Nov live run: "शिकारी राहिलोग"). Hand review found transliterated or garbled subject names ("डाटा स्ट्रक्चर्स और एलिमेन्टरी एलिमेन्ट्स"), a stable trend described as falling, and meaningless phrases, even when every heuristic passed. The Hindi subject validator only catches sentences that say "विषय" without a recorded subject name. Not suitable for Hindi-first use without a stronger model and native-speaker review.
  - Premise detection uses fixed patterns ("I am failing X", "I'm weak in X", "X में फेल"); other phrasings ("DSA is killing me") are not detected and rely on prompt instructions only.
  - Removing invalid sentences can leave a shorter or slightly disjointed answer (e.g. "Once you have done that…" after the sentence it referred to was removed).
  - The English model text sometimes gives generic "improve this subject" advice even after the record shows the subject is a strength (it no longer claims the student is failing it).
- **Concurrency**: share-link limits are verified under real concurrent transactions; academic imports are serialized by an advisory lock (verified by statement inspection, not by a concurrent-import stress test).

## Functional gaps

- Multi-institution (multi-tenant) operation from a single deployment is not supported (ADR 0004).
- Rate limits other than the Mentor quota are per process; multi-worker production needs a proxy or shared store.
- Tokens are kept in browser storage (not httpOnly cookies). The CSP allows inline scripts (no nonces).
- Roadmap scheduling is weekly; no daily plan, reminders or notifications.
- Mock interviews, resume intelligence, aptitude practice and advanced career matching are deferred. The career comparison reports evidence counts only (no fit score).
- No achievements/badges (no evidence-based design yet).
- Retention cleanup covers only expired operational records; retention of academic records, conversations, referrals and audit events awaits institutional policy. The cleanup job is not scheduled.
- Account deletion removes Trialshopy's copy only, not institutional source records or existing backups.
- Re-opening a shared roadmap after reloading the page requires the original link (the token is removed from the address bar for privacy).
- No automated accessibility (axe) audit; accessibility relies on semantic markup, labels, focus states and the existing Playwright checks.
- **UI redesign is partial.** The v2 design tokens drive the student workspace, staff portal, onboarding, kiosk and shared roadmap; the staff portal was rebuilt. The public site and auth pages keep their earlier palette, and dense student pages (academics, roadmap, report) were restyled but not restructured. See `FRONTEND_UI_UX_AUDIT.md`.
- **No dark mode** (deliberate; evidence and status colours are only validated on light surfaces).
- Responsive behaviour is checked automatically at 390 px (no horizontal overflow) but not on real phones, tablets or kiosk displays.
- `alembic check` reports one pre-existing difference unrelated to this pass (the `users.email` unique constraint vs. index).
- The 27 November installed-package `pip-audit` scan found two advisories in `fpdf2 2.8.3` (`CVE-2026-114609`, `CVE-2026-114610`; reported fix: 2.8.8). No dependency upgrade was performed. Seven moderate npm advisories remain in development lint tooling; the production npm audit reports zero vulnerabilities.

## Analytics assumptions (need faculty validation)

`academic-analytics-v1` in `backend/app/services/academic_service.py`: attention below 50 %, or ≥ 10 points below the mean of the student's other subjects; strength at ≥ 75 %; at least 2 assessments before any flag; stable trend band < 5 points; attendance flag below 75 % (context only); records (marks, attendance periods) older than 3 years or in the future are rejected; data older than 30 days flagged as possibly stale. Subject percentages are marks-weighted; the overall figure is an unweighted mean of subject percentages (not a CGPA). Aggregates suppress groups under 5 students (configurable upward), round means to whole numbers and withhold counts that would single out fewer than 3 students. Boundary tests exist for each threshold.

## Physical kiosk test checklist (none performed)

| # | Check | Pass criteria |
|---|---|---|
| 1 | Touch display | All controls operable by touch at arm's length; no accidental double activation; on-screen keyboard appears for sign-in fields |
| 2 | Proximity / wake | Screen wakes on approach without capturing images; returns to welcome when idle |
| 3 | Microphone array | "Speak" captures English and Hindi questions in a noisy corridor at 50–80 cm; red "Microphone on" indicator matches actual capture; mic off after the answer |
| 4 | Speaker / headset | "Read answers aloud" audible to the student only (directional speaker or headset); silent when off |
| 5 | Session safety | Idle timeout ends the session and clears the screen; "End session" signs out; a second person cannot see the first person's data; browser back button does not restore data |
| 6 | OS lock-down | No access to browser chrome, address bar, other apps, downloads folder or system dialogs; crash recovery restarts the kiosk page |
| 7 | Network loss | Clear error, no data shown from cache; heartbeat shows "offline"/"stale" on the admin dashboard; recovers automatically |
| 8 | QR | Generated QR scans on at least two phone models in kiosk lighting; link opens and expires as configured |
| 9 | Accessibility | Screen reader (Narrator/NVDA) announces controls and alerts; keyboard-only operation; captions/visible text for every spoken output; contrast acceptable under kiosk lighting |
| 10 | Heartbeat | Device registered, shows "online" within 60 s, "stale" within 15 min of power-off |

## Operational notes

- `trialshopy_test_db` is created by `Base.metadata.create_all`; columns added to existing tables in this pass (`student_profiles.technical_skills/projects/portfolio_links/learning_interests/target_roles/department_id`, `mentor_referrals.department_id`) were added to it manually. A fresh test database needs nothing extra.
- Browser test schemas created by `tests/browser_server.py` are dropped on a clean shutdown; a forcibly stopped server can leave a `browser_<hex>` schema in `trialshopy_test_db` (safe to drop).
- The Playwright suites assume a fresh browser-test schema; restart `tests/browser_server.py` before re-running.
- Dev-database evaluation accounts (`mentor-eval-a/b`, `mentor-e2e`, `acad-consent/acad-noconsent/acad-norecords@example.invalid`) remain in `trialshopy_dev_db`; deleting them awaits approval. The 22 November evaluations reused these accounts and created no new ones.
