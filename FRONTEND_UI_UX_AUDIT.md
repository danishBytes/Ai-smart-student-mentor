# Frontend UI/UX Audit

## 0. Visibility investigation — 22 November 2026

**Reported problem:** the redesign was not visible when opening Trialshopy in the browser.

### What was checked (evidence, not assumptions)
| Check | Finding |
|---|---|
| Which frontend is running | One `next dev` (PID 32528) on **:3000**, started from `E:\Trialshopy-AI-Mentor\frontend` — the correct directory. No duplicate frontend. |
| Stale build / cached CSS | No. The CSS served on :3000 contains the v2 `--ts-*` tokens; `next dev` reflects source edits live. |
| API the browser talks to | `frontend/.env.local` → `NEXT_PUBLIC_API_URL=http://localhost:8000`. :8000 is a uvicorn (system Python 3.12, `--reload`) whose `backend/.env` points at **`trialshopy_db`**. A second uvicorn from `backend-venv` exists but is not listening. |
| Database schema behind :8000 | **`trialshopy_db` is at Alembic `a175e8c36405`; the code needs `b2d6f8e14506`.** Read-only comparison of the ORM against the database: 11 tables missing (consent, academic records, audit, referrals, share links, departments, institution settings, kiosks, …) and missing columns `student_profiles.department_id / technical_skills / projects / portfolio_links / learning_interests / target_roles` and `learning_roadmaps.review_on / student_feedback`. The running backend itself reports this: `GET :8000/health/ready` → `{"status":"not_ready","checks":{"schema":"outdated"}}`. |
| Accounts in `trialshopy_db` | One account (role `student`). No faculty or admin account exists there, so the staff portal cannot be reached on this database at all. |
| Routes / components | Every route imports the redesigned layout (`dashboard/layout.tsx`, `admin/page.tsx`, `kiosk/Kiosk.tsx`); no duplicate or shadowing page implementations; no auth redirect to old pages. |
| Pages that were never redesigned | The previous pass itself recorded the public site and all auth pages as "visual redesign NOT STARTED" (§2 below). The login page — the first screen a user sees — was still the old dark `auth.css` design. |

### Root cause
1. **Database schema out of date (primary).** Every authenticated page queries `student_profiles` / `learning_roadmaps` / campus tables. On `trialshopy_db` these queries fail with SQL errors; the 500 response carries no CORS headers, so the browser only reports **"Failed to fetch"**. The redesigned shell (sidebar, top bar) renders, but every page body is an error box. Reproduced in isolation (throwaway schema in `trialshopy_test_db` with the same tables/columns removed): `docs/ui-verification/2026-11-22/before/oldschema-student-after-login.png`, `…/oldschema-admin-admin.png`.
2. **Login, registration, password and verification pages, and the public site, had not been redesigned** — so the parts of the app a user *can* reach on that database looked unchanged (`before/login.png`, `before/home.png`).

### What was changed
| Area | Files | Change |
|---|---|---|
| Schema errors made visible | `backend/app/main.py` | Missing-table/column errors (SQLSTATE 42P01/42703) now return **503** `{"code":"schema_outdated","detail":"The server's database is not up to date… apply the pending database migrations"}`, handled inside CORS so the browser shows the message instead of "Failed to fetch". Other SQL errors stay 500 without details. Startup logs `DATABASE SCHEMA OUTDATED` when the revision is behind. Test: `tests/test_platform_hardening.py::test_outdated_schema_errors_are_readable_and_cross_origin`. |
| Network failures | `frontend/src/lib/http.ts`, `src/lib/student-api.ts` | A rejected `fetch` becomes `ApiError(status 0)` "Could not reach the Trialshopy server…"; 0/503 messages are shown without a misleading "Request failed." prefix. |
| Auth pages redesigned | `src/app/auth.css` (rewritten on v2 tokens), `login`, `register`, `forgot-password`, `reset-password`, `verify-email` pages | Light v2 design: brand-gradient panel with the app's icon mark, white form card, bordered inputs with focus ring, v2 primary button, danger/success message boxes, outline Google button, sentence-case headings, responsive stacked layout on phones. Register field relabelled "Full name" (it asked for a full name under the label "Username"). |
| Public site aligned | `src/app/globals.css` (public section only), `src/app/page.tsx`, `privacy`, `terms`, `components/public/{Navbar,Footer,PageHero,ContentPage,FeatureCard}.tsx` | Mauve palette remapped to the v2 brand tokens (primary `#5b3cc4`, ink `#1b2232`, muted `#5b6578`, v2 lines and soft surfaces; dark bands to deep indigo). Layout and typography unchanged. |
| Staff queue filters | `src/components/admin/CampusAdmin.tsx`, `globals.css` (`.segmented`) | Three solid purple buttons replaced by a v2 segmented control (pressed state kept via `aria-pressed`). |
| Tooling | `eslint.config.mjs`, `tests/onboarding.test.cjs`, `tests/student.test.cjs`, `e2e/auth.spec.cjs` | ESLint ignores the `.next-e2e`/`.next-mentor-live` build folders (it was linting 13,948 generated-file problems); unit harness stubs `lucide-react`; tests updated for the new network-error message and "Full name" label. |

No database was migrated or written; `trialshopy_db` received read-only schema queries only.

### Pages visually verified in a real browser (Microsoft Edge via Playwright)
Screenshots in `docs/ui-verification/2026-11-22/after/`. Logged-in pages were captured against the isolated test backend (`tests/browser_server.py`, migrated schema, test accounts), from a `next dev` server built from the same source as :3000. Public and auth pages were also captured directly from **your :3000 server** (`home-on-port-3000.png`, `login-on-port-3000.png`).

| Page | Screenshot | Result |
|---|---|---|
| Homepage (desktop, phone) | `home.png`, `home-mobile.png`, `home-on-port-3000.png` | v2 palette visible |
| About | `about.png` | v2 palette visible |
| Login (desktop, phone), Register, Forgot password | `login.png`, `login-mobile.png`, `login-on-port-3000.png`, `register.png`, `forgot.png` | New design visible |
| Student dashboard (desktop, phone) | `dashboard.png`, `dashboard-mobile.png` | Redesigned shell and cards |
| Student profile | `profile.png` | Rendered |
| AI Mentor | `ai-mentor.png` | Rendered (test backend has no AI provider: shows the configuration notice) |
| Academic performance | `academics.png`, `academics-loaded.png` | Rendered with labelled synthetic records |
| Assessments | `assessments.png` | Rendered |
| Learning roadmap | `roadmap.png` | Rendered |
| Career recommendations / skill gaps | `careers.png`, `skills.png` | Rendered |
| Learning resources | `resources.png` | Rendered |
| Progress report | `report.png` | Rendered |
| Human support | `support.png` | Rendered |
| Faculty portal | `faculty.png` | Rendered, segmented filter visible |
| Admin portal | `admin.png` | Rendered, segmented filter visible |
| Kiosk (desktop, phone) | `kiosk.png`, `kiosk-mobile.png` | Rendered |

### Not verified / still open
- **Logged-in pages on your own :3000 → :8000 → `trialshopy_db` stack.** They cannot render until `trialshopy_db` is migrated to `b2d6f8e14506` (`a1c5e7d93405` + `b2d6f8e14506`; SQL previews in `backend/docs/*-migration-preview.sql`). This needs your approval. After migrating, a faculty/admin account is also needed there to see the staff portal. Until then those pages now show the readable "database is not up to date" message instead of "Failed to fetch" (requires the :8000 process to have reloaded `main.py`; it runs with `--reload`).
- The onboarding page and assessment-attempt pages were not screenshotted in this pass (covered functionally by Playwright).
- Route announcer: with `cacheComponents` the previous route stays mounted hidden and all routes share one `<title>`, so after client navigation screen readers may announce the previous page's heading. Per-route titles would fix it; not done in this pass.
- Leftover throwaway schemas `browser_*` in `trialshopy_test_db` (19, including ones from earlier sessions) — not deleted; removing them needs your approval.

### Test results (22 November 2026, after the changes)
| Suite | Result |
|---|---|
| Frontend unit (`npm test`) | 39 / 39 pass |
| TypeScript (`tsc --noEmit`) | 0 errors |
| ESLint | 0 problems |
| Production build (`next build`) | Success, 35 routes |
| Playwright E2E (production build + isolated backend) | 20 / 20 pass |
| Backend pytest | 646 pass |

---

Pass of 21 November 2026. Covers all 35 routes produced by `next build`. Statuses: COMPLETE · PARTIALLY COMPLETE · NOT STARTED · NOT VERIFIED.

## 1. What changed in this pass

### Design system (v2) — `frontend/src/app/globals.css`, end of file
One token layer (`--ts-*`) now drives the student workspace, staff portal, onboarding, shared roadmap and kiosk:

| Token group | Values / purpose |
|---|---|
| Brand | primary `#5b3cc4`, strong `#46289f`, soft `#f1edfc`; teal accent `#0e7c74` for staff role badges |
| Text | ink `#1b2232`, secondary `#344054`, muted `#5b6578`, subtle `#667085` (all ≥ 4.5:1 on white) |
| Surfaces | canvas `#f6f7fb`, surface white, borders `#e3e7ef` / `#cfd5e1` |
| Semantic | success, warning, danger, info — each with text, soft background and line colour |
| Shape | radii 8/12/16/22 px; three shadow levels; one focus ring |
| Gradients | one restrained brand gradient (brand mark, primary emphasis) and one soft gradient (hero cards, QR panel) |

Shared components restyled or added: primary / secondary (`.button-secondary`) / danger (`.button-danger`) / inline (`.link-button`) buttons; inputs with hover and focus ring; `.table-wrap` tables with sticky headers; status badges with semantic tones (`Badge` + `tone()` in `components/student/ui.tsx`, so "strength", "open", "offline" etc. look the same everywhere); `.notice` callouts; empty state with icon; loading state with skeleton lines; error state with icon and "Try again"; `.catalog-row` selectable list items; sticky blurred top bar.

### Staff portal (`/admin`) — redesigned
Before: a page heading, two plain links and a row of eleven identical purple buttons as navigation; tables with underlined text buttons.
Now: the same application shell as the student workspace — sidebar grouped into *Mentoring* (Support queue, Academic data), *Governance* (Audit log, Accounts, Institution, Kiosks) and *Content catalogs* (Skills, Careers, Assessments, Resources, Mentor documents), icons, `aria-current` on the active section, mobile drawer with overlay and Escape, top bar with breadcrumb, role badge (Faculty mentor / Administrator / Super administrator), home link and a single sign-out button, a privacy note, and a one-line description of every section. Faculty see only the Mentoring group. Non-staff users get a proper "Staff access required." page with a link back to their workspace instead of a bare sentence.

### Other fixes
- **Shared roadmap** (`/shared/roadmap`): the loading and error states had no `h1` (found by the new responsive test); added a heading, styled loading/error states and an explanation that links expire and only the student can create a new one.
- **Kiosk dialogs**: "End session" and the idle warning now trap Tab inside the dialog and close with Escape (Escape on the idle warning means "continue").
- **External links** announce "(opens in a new tab)" to screen readers; the arrow is hidden from them.
- Status badges on the dashboard, progress report and Human support now use semantic tones.

## 2. Route inventory

| Route | Area | This pass | Responsive check (390 px, automated) | Status |
|---|---|---|---|---|
| `/`, `/about`, `/how-it-works`, `/services`, `/resources`, `/success-stories`, `/contact`, `/privacy`, `/terms` | Public site | Content reviewed for accuracy (no fabricated testimonials, statistics or partner logos; success stories explicitly await verified experiences); all internal links resolve to real routes; visual design unchanged (already cohesive) | Pass | COMPLETE (content/links); palette aligned to v2 on 22 Nov (§0) |
| `/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email` | Auth | Redesigned on v2 tokens on 22 Nov (§0) | Pass (`/login`, `/register`, `/forgot-password`) | COMPLETE (visually verified 22 Nov) |
| `/onboarding` | Student | Inherits tokens | Covered only when the account is not onboarded | PARTIALLY COMPLETE |
| `/dashboard` and 10 workspace pages (`profile`, `careers`, `skills`, `academics`, `report`, `assessments`, `resources`, `roadmap`, `ai-tutor`, `support`) | Student | Tokens, cards, badges, buttons, empty/loading/error states | Pass, one `h1` each | PARTIALLY COMPLETE (system-level restyle, page layouts unchanged) |
| `/dashboard/assessments/[id]`, `…/attempts/[id]`, `…/attempts/[id]/result` | Student | Inherits tokens | Not in the responsive test (need an attempt id); covered functionally by `platform.spec` | NOT VERIFIED (responsive) |
| `/admin` | Faculty, admin, super admin | Redesigned shell and navigation, tables, buttons | Pass (faculty, phone) | COMPLETE |
| `/kiosk` | Kiosk | Tokens, dialog keyboard support | Pass at 390 px; 1920 px flows in `campus.spec` | PARTIALLY COMPLETE (no hardware test) |
| `/shared/roadmap` | Public token view | Heading and states | Pass | COMPLETE |
| `/_not-found`, route errors | Error | New `not-found.tsx` (404 with links home and to the workspace) and `error.tsx` (route error boundary that shows no error details, "Try again") | Pass (404) | COMPLETE (404); error boundary NOT VERIFIED in a browser |

## 3. Interactive-element audit

- Every internal `href` in `src/` was resolved against the route tree: no missing routes, no `href="#"`, no empty click handlers, no "coming soon" placeholders.
- Section buttons, tabs and filters in the staff portal are exercised by Playwright (`campus`, `completion`, `platform`, `design` specs).
- No backend functionality was invented for the UI.

## 4. Accessibility

| Item | State |
|---|---|
| Visible focus | 3 px focus outline on all app surfaces (student, staff, kiosk, shared view) |
| Skip links | Student workspace and staff portal |
| Headings | One `h1` per workspace page (automated check on 11 student routes, staff portal, shared view, public pages) |
| Dialogs | Kiosk dialogs: `role=dialog/alertdialog`, `aria-modal`, labelled, autofocus, Tab trap, Escape. Mobile navigation drawers: Escape closes; student drawer traps Tab |
| Reduced motion | Global rule disables animations; skeleton shimmer and hover lift are disabled too |
| Colour contrast | Token text colours chosen ≥ 4.5:1 on white; not measured with an automated tool |
| Automated axe audit | NOT PERFORMED (`@axe-core/playwright` is not installed; adding it needs approval) |
| Screen reader | NOT PERFORMED (manual; see `TESTING_GUIDE.md` §5) |

## 5. Dark mode
Not supported, deliberately. The application uses colour to separate evidence types (verified records, assessment evidence, self-reported data, AI text) and statuses; these were only checked on light surfaces, and many page components still carry fixed light Tailwind colours. Shipping a partial dark theme would risk unreadable or misleading states. Documented in `KNOWN_LIMITATIONS.md`.

## 6. Remaining UI/UX work
1. Visual refresh of the auth pages and the public site to the v2 tokens (they use their own, older palette).
2. Page-level layout work on the dense student pages (academics, roadmap, report) — this pass restyled their components but did not restructure them.
3. Automated axe checks in Playwright and a manual screen-reader pass.
4. Dark mode, after every component uses tokens instead of fixed colours.
5. Real-device testing on phones, tablets and kiosk displays.
