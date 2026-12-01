# Phase 12: Student onboarding and dashboard access

## Behavior

Password login, Google login, and Google registration save sessions using the
existing authentication utility and replace the route with `/dashboard`. Its
shared profile gate checks `GET /api/v1/users/me/profile` before mounting any
dashboard feature pages. A 404 or a status other than `completed` redirects to
`/onboarding`; completed students remain on their requested dashboard route.
Onboarding uses the same gate and sends completed students to `/dashboard`.
Both routes send unauthenticated students to `/login`.

Only profile 404 means a missing profile. Permission, network, and server failures
show an error with retry instead of guessing a destination. Session refresh and
logout keep their existing behavior. Late profile responses cannot restore
access after logout, account switches, retries, or unmounts. A session refresh
does not reload the form and discard unsaved input. There is no persisted
client-side completion flag. The backend remains the authorization boundary;
these client guards control presentation and navigation.

The responsive four-step form covers education, experience, career goals, and
learning preferences, including all eleven requested fields. It uses the existing
student cards, input styles, and buttons. Labels, required indicators, inline
errors, progress, focused step headings, and status messages support keyboard
and assistive-technology use. Free-text fields match the backend's string schema;
the UI does not invent enum restrictions.

`Save draft` permits missing required fields. `Save and continue` validates the
current step and saves all entered fields with `PUT /users/me/profile/draft`.
Back preserves values in memory. Reloading restores the saved backend draft and
opens the first step with a missing required field (or the last step if all are
valid). Optional blanks become null; strings are trimmed. Length limits match
the backend; weekly hours are optional, and supplied values must be whole numbers
from 1 through 168. Unknown hours remain null, including on completed profiles.

Completion validates all four required fields, saves the draft, then calls the
bodyless `POST /users/me/profile/complete`. It redirects only after a completed
response. Failed saves do not trigger completion; failures retain form values
for retry. Controls are disabled while writing and duplicate submits are blocked.

Existing assessment-catalog, career, resource, attempts, and roadmap empty states
remain in use. No fake catalog data, backend changes, migrations, schema changes,
or authorization changes were introduced. Existing uncommitted work was retained.

## Files changed in this phase

Paths below are relative to `frontend/` (including files already uncommitted
before Phase 12).

| File | Change |
| --- | --- |
| `src/app/login/page.tsx` | Password/Google redirect into the guarded dashboard; derive verification notice from search parameters without effect-driven state |
| `src/app/register/page.tsx` | Google registration enters the same guarded dashboard |
| `src/app/dashboard/layout.tsx` | Gate child pages by profile completion |
| `src/app/onboarding/page.tsx` | New four-step protected form |
| `src/components/student/access.tsx` | Shared route gate, loading, error and retry handling |
| `src/lib/student-routing.ts` | Profile destination and session-scoped access subscription |
| `src/lib/onboarding.ts` | Form fields, normalization, validation, resume and persistence sequence |
| `src/lib/student-api.ts` | Draft and completion API methods |
| `src/lib/student-types.ts` | Full profile response and writable draft types |
| `tests/onboarding.test.cjs` | Eight routing, login, persistence and form tests |
| `tests/auth.test.cjs` | Account for the new gate in the existing shell harness |
| `tests/student.test.cjs` | Verify shell mounts the gate rather than directly admitting content |
| `PHASE10.md` | Link historical routing notes to this phase |
| `PHASE12.md` | Implementation and validation report |

## Validation

- `npm.cmd test`: 29 tests passed.
- `npx.cmd tsc --noEmit`: passed.
- `npm.cmd run build`: passed; `/onboarding` and all existing routes generated.
- Changed-file ESLint: passed for all twelve changed/new TypeScript and test files.

New tests cover missing/incomplete/completed profiles in both route guards,
unauthenticated redirects, API errors and retry controls, stale results after
logout/unmount, draft roundtrips and resume, every required field, invalid hours,
save-before-complete ordering, bodyless completion, failed saves/completions,
session changes, password and Google login handlers, Back/Next preservation,
retained input after network failure, and the completion redirect.

Tests use the project's Node harness with simulated HTTP and React hooks. They
are not real-browser end-to-end tests. Existing authentication tests continue to
exercise token refresh, session persistence and logout.

## Remaining limitations and live acceptance

- Live password/Google authentication against the configured backend and visual
  browser QA have not been run. Verify these flows with a verified student,
  including fresh, partially saved and completed profiles, plus mobile layout.
- Drafts persist on Save draft, Save and continue, and Complete profile. Typing
  alone does not autosave; unsaved changes are lost on reload or leaving the page.
- The backend has no saved step index. Resume selects the first invalid required
  step, rather than remembering the exact last screen.
- Profile checks occur when the gate mounts or the session changes, and on retry;
  external profile edits are not polled while the same session stays mounted.
- Empty catalogs still require real backend content before recommendations can
  populate. Completion does not create catalog records.
