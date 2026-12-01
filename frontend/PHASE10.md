# Phase 10: Student frontend integration

Phase 12 now adds profile-aware authentication routing and onboarding. The
historical statements below about missing onboarding and home-page login
redirects are superseded by [PHASE12.md](PHASE12.md).

## Audit and implementation approach

The existing App Router has public marketing pages, login, registration, email
verification, password recovery, and a single dashboard page. The root layout
provides Google authentication and global Tailwind styling. Public components
include Navbar, Footer, PublicLayout, ContentPage, PageHero, and FeatureCard.

The dashboard previously contained its own responsive sidebar/header, hardcoded
activities/statistics, and navigation to absent routes. Its uncommitted session
changes used `watchSession` and `logout`; those behaviors now live in the shared
dashboard layout. Purple colors, rounded cards, and responsive navigation remain.

Authentication uses browser storage through `auth.ts`. `api.ts` attaches bearer
tokens, coordinates refresh after 401, and retries once; `http.ts` handles JSON
and typed API errors. All feature services reuse this stack unchanged.

No onboarding UI or redirect existed in the inspected frontend. Login goes to
`/`, email verification goes to login, and unauthenticated dashboard access goes
to `/login`. These behaviors remain unchanged. Missing profiles are displayed as
empty states instead of redirecting to an absent onboarding route.

Implementation sequence: extract protected layout, model backend contracts,
connect feature pages, exercise service and session behavior, validate types,
lint changed files, and build all routes. No backend files were changed in Phase 10.

## Routes

| Route | Behavior |
| --- | --- |
| `/dashboard` | Authenticated profile, target, progress, roadmap milestones, gaps, careers, resources, recent attempts |
| `/dashboard/skills` | Measured/required levels, unknown proficiency, gaps, evidence dispositions, career explanations |
| `/dashboard/assessments` | Catalog and all owned attempts with resume/result links |
| `/dashboard/assessments/[id]` | Details and attempt creation |
| `/dashboard/assessments/attempts/[id]` | Exact single-choice and boolean answers, submission, closed-attempt result link |
| `/dashboard/assessments/attempts/[id]/result` | Server score, question results, recorded evidence |
| `/dashboard/roadmap` | Generation, ordered milestones, effort, progress reports, explicit completion, archived versions |
| `/dashboard/ai-tutor` | Conversation creation/selection, history, messages, source citations |
| `/dashboard/resources` | Personalized resources, skills, difficulty, duration, access/cost, explanations and links |

## Files and components

Modified existing files:

- `src/app/dashboard/page.tsx`: replace mock content with independent API-backed sections.
- `tests/auth.test.cjs`: relocate the existing unauthenticated guard test to DashboardShell.

Added files:

- `src/app/dashboard/layout.tsx`: DashboardShell, shared protected navigation, session lifecycle, logout, Suspense boundary.
- Eight `page.tsx` files for the new routes listed above.
- `src/lib/student-types.ts`: typed backend response contracts, including decimal strings and nullable proficiency.
- `src/lib/student-api.ts`: authenticated feature services, catalog/history pagination, error descriptions, safe external URLs.
- `src/components/student/ui.tsx`: Card, Heading, Empty, Loading, Failure, Lines, ExternalLink, Query, useQuery.
- `src/components/student/reports.tsx`: GapSummary, CareerList, ResourceList, AttemptList, ProgressSummary.
- `src/components/student/assessment.tsx`: AssessmentDetails, AssessmentAttempt, AnswerForm, AssessmentResult.
- `tests/student.test.cjs`: service contracts, pagination, error/empty states, session gating, query lifecycle.
- `PHASE10.md`: this report.

All pre-existing changes outside this scope remain in place. The auth utilities,
public navbar, login, registration, verification, and onboarding behavior were
not edited by this phase. No packages or provider keys were added.

## API integrations

All paths are under `/api/v1`:

| Feature | Endpoints |
| --- | --- |
| Profile | GET `/users/me`, `/users/me/profile` |
| Intelligence | GET `/intelligence/skill-gaps`, `/intelligence/career-recommendations`, `/intelligence/learning-resources` |
| Assessments | GET `/assessments`, `/assessments/{id}`; POST `/assessments/{id}/attempts` |
| Attempts | GET `/users/me/assessment-attempts`, `/{id}`, `/{id}/result`; POST `/{id}/submit` |
| Roadmaps | GET `/learning-progress/summary`, `/learning-progress/roadmaps/history`; POST `/learning-progress/roadmaps` |
| Progress | PATCH `/learning-progress/milestones/{id}`; PUT `/{id}/resources/{resource_id}`; POST `/{id}/resources/{resource_id}/complete` |
| Mentor | GET/POST `/mentor/conversations`; GET/POST `/mentor/conversations/{id}/messages` |

No scores, recommendations, grading, proficiency calculations, or roadmap ordering
rules are duplicated in the frontend. It displays backend outputs. Overall
learning progress is the backend's active milestone completion percentage, not an
invented academic score. Unknown proficiency remains unknown.

Read failures expose retry controls. Session expiry follows the existing refresh
and logout lifecycle. 403, 404, 422, network failures, and empty results have visible
states; 409 and rate-limit responses retain backend details. Profile 404 alone is
treated as an absent profile. Mutation controls expose pending/error states.

Assessment submission reconciles the attempt after a failed response to account
for a committed submission whose response was lost. Chat refreshes history after
a failed send so the student can check before resending. Archived roadmap versions
are read-only. Resource completion is explicit and remains self-reported activity.

## Validation

- `npm.cmd test`: 21 tests passed (13 existing session tests, 8 new integration/hook tests).
- `npx.cmd tsc --noEmit`: passed.
- Targeted ESLint for dashboard, student components/services, and both test files: passed.
- `npm.cmd run build`: passed; all student routes generated successfully.
- Full `npm.cmd run lint`: two existing `react-hooks/set-state-in-effect` errors in
  `src/app/login/page.tsx:26` and `src/app/reset-password/page.tsx:23`. Left unchanged
  to preserve the requested authentication scope.

Tests use the existing Node harness with simulated HTTP responses and hook
execution. They cover authenticated access, unauthorized removal/redirect,
refresh, loading/errors, pagination, assessment payloads (including boolean false),
resource progress/completion contracts, and mentor conversation/citation contracts.
They are not browser E2E tests or proof of a deployed backend connection.

## Remaining limitations / live acceptance

- Live authenticated browser testing against FastAPI/PostgreSQL has not been run.
  Configure `NEXT_PUBLIC_API_URL`, backend CORS, migrations, and active catalogs;
  use a verified student account with a profile and assessment evidence.
- Mentor responses require the backend's provider configuration and knowledge
  sources. The frontend never receives provider credentials.
- The repository has no onboarding UI. Students without profiles see the backend's
  missing-profile states; this phase does not introduce a new onboarding flow.
- Unsubmitted assessment answers remain in component memory and are lost when
  leaving/reloading. The backend has no draft-answer endpoint.
- Lists fetch all server pages to avoid silent truncation. Large catalogs and
  histories may benefit from incremental UI pagination in a later phase.
- Some result evidence uses skill IDs because the result endpoint supplies IDs;
  the linked skill-analysis page supplies names for target career requirements.

Live acceptance should cover a new/empty student, a student with evidence, a
non-student forbidden response, expired refresh credentials, true/false and
single-choice submission, cumulative resource updates, completion/reassessment,
roadmap adaptation/history, mentor citations, and mobile navigation.
