# Project Architecture

Trialshopy AI Smart Student Mentor: how the system is built today (21 November 2026). This describes the code in this repository, not planned features.

## 1. Components

```mermaid
flowchart LR
  subgraph Browser
    W[Student web app<br/>/dashboard/*]
    K[Kiosk<br/>/kiosk]
    S[Shared roadmap<br/>/shared/roadmap#t=token]
    A[Staff portal<br/>/admin]
  end
  subgraph Frontend[Next.js 16 frontend :3000]
    N[App Router pages<br/>static + client components]
  end
  subgraph Backend[FastAPI backend :8000]
    MW[Middleware<br/>BodyLimit, SecurityHeaders, CORS]
    R[Routers /api/v1]
    SV[Services<br/>deterministic rules]
    MP[Mentor provider adapter]
  end
  DB[(PostgreSQL 17)]
  LLM[Local Ollama only<br/>qwen2.5:3b<br/>+ nomic-embed-text]
  WS[Browser Web Speech API<br/>vendor cloud STT/TTS]
  W & K & S & A --> N
  N -- JSON over HTTPS --> MW --> R --> SV --> DB
  SV --> MP --> LLM
  K & W -. speech to text .-> WS
```

- **Frontend** (`frontend/`): Next.js 16 App Router, React 19, Tailwind 4. Session tokens are kept in browser storage by `src/lib/auth.ts` (tab-scoped for the kiosk). API clients: `src/lib/api.ts`, `student-api.ts`, `campus-api.ts`, `kiosk-device.ts`. Security headers and CSP in `next.config.ts`.
- **Backend** (`backend/app/`): FastAPI with SQLAlchemy 2 and Alembic. `api/v1/*` routers, `services/*` business rules, `models/*` ORM, `schemas/*` Pydantic, `core/*` cross-cutting concerns (auth, permissions, audit, rate limits, body limits, headers), `commands/*` operator CLIs.
- **Database**: PostgreSQL. Three local databases: `trialshopy_db` (primary/local app data), `trialshopy_dev_db` (development verification), `trialshopy_test_db` (automated tests; `create_all` managed).
- **AI Mentor**: retrieval-augmented generation over admin-approved knowledge documents (`mentor_documents`/`mentor_chunks`), a student-context builder (`mentor_context.py`), intent classification, prompt-injection boundaries and post-generation grounding validation (`mentor_grounding.py`). For academic questions the application, not the model, writes the lead of the answer: consent/no-records/synthetic notice, the computed per-subject record (Hindi labels for Hindi replies), the subjects flagged for attention and a check of any statement the student made about their own performance against the record (ADR 0009). Validators then remove model sentences that adopt a contradicted statement, quote percentages absent from the record, name unrecorded subjects in Hindi, or blame a missing profile for missing marks. The provider is local Ollama (native API, free); hosted/paid AI APIs are refused and there is no paid fallback.

## 2. Request flow and boundaries

1. `BodyLimit` (`core/mentor_limits.py`) rejects oversized bodies before parsing.
2. `SecurityHeaders` adds the API headers and CSP.
3. Router dependency `get_current_user` validates the JWT and the user's active status; `require_student/require_staff/require_admin/require_super_admin` enforce the role.
4. Every student-owned lookup filters by the authenticated user id (IDOR protection). Staff lookups go through `scope_service` (department scoping for faculty).
5. Services compute everything deterministically. The LLM never calculates academic scores, skill levels or recommendations; it only phrases answers from facts the services provide.
6. Sensitive reads and all administrative writes call `core/audit.record` (identifiers and action names only, never content).

## 3. Key modules

| Area | Backend | Frontend |
|---|---|---|
| Auth, sessions, OTP, Google | `api/v1/auth.py`, `core/security.py`, `services/otp_service.py`, `google_auth_service.py` | `/login`, `/register`, `/verify-email`, `/reset-password`, `lib/auth.ts` |
| Profile and onboarding | `api/v1/users.py` | `/onboarding`, `/dashboard/profile` |
| Portfolio (self-reported) and career comparison | `api/v1/portfolio.py` | `components/student/Portfolio.tsx` on profile and careers pages |
| Catalog, assessments, skill evidence, skill gaps, careers | `api/v1/intelligence.py`, `services/assessment_service.py`, `skill_gap_service.py`, `career_recommendation_service.py` | `/dashboard/assessments`, `/skills`, `/careers` |
| Learning resources and roadmap | `api/v1/learning_resources.py`, `learning_progress.py`, `services/learning_progress_service.py` | `/dashboard/resources`, `/roadmap` |
| Academic connector and analytics | `services/academic_service.py` (rule set `academic-analytics-v1`), `schemas/academic.py` | `/dashboard/academics`, admin "Academic data" |
| Consent | `services/consent_service.py` | consent prompts on academics, kiosk, support |
| Reports and PDF | `services/report_service.py` (fpdf2; optional Unicode fonts) | `/dashboard/report` |
| QR share links | `services/share_service.py` | `RoadmapTools.tsx`, `/shared/roadmap` |
| Human support referrals | `api/v1/campus.py` | `/dashboard/support`, admin "Support queue" |
| Institution, departments, faculty scope, kiosk devices | `api/v1/organization.py`, `services/scope_service.py` | admin "Institution", "Kiosks" |
| Privacy rights and retention | `api/v1/privacy.py`, `services/privacy_service.py`, `commands/retention_cleanup.py` | profile "Your data" |
| AI Mentor | `api/v1/mentor.py`, `services/mentor_*.py` | `/dashboard/ai-tutor`, kiosk Mentor panel, `lib/voice.ts` |
| Kiosk | public institution config + heartbeat | `/kiosk` (`Kiosk.tsx`) |

## 4. Data model (ER diagram)

Generated from the SQLAlchemy metadata (36 tables). Columns are abbreviated to keys and the most important fields.

```mermaid
erDiagram
  roles ||--o{ users : role_id
  users ||--o| student_profiles : user_id
  departments ||--o{ student_profiles : department_id
  departments ||--o{ faculty_departments : department_id
  users ||--o{ faculty_departments : "faculty user_id"
  users ||--o{ refresh_sessions : user_id
  users ||--o{ email_verifications : user_id
  users ||--o{ password_resets : user_id

  skills ||--o{ career_skill_requirements : skill_id
  career_roles ||--o{ career_skill_requirements : career_role_id
  assessments ||--o{ assessment_questions : assessment_id
  skills ||--o{ assessment_questions : skill_id
  users ||--o{ assessment_attempts : user_id
  assessments ||--o{ assessment_attempts : assessment_id
  assessment_attempts ||--o| assessment_drafts : attempt_id
  assessment_attempts ||--o{ assessment_responses : attempt_id
  assessment_questions ||--o{ assessment_responses : question_id
  assessment_attempts ||--o{ student_skill_evidence : assessment_attempt_id
  skills ||--o{ student_skill_evidence : skill_id

  learning_resources ||--o{ resource_skills : resource_id
  skills ||--o{ resource_skills : skill_id
  users ||--o{ learning_roadmaps : user_id
  learning_roadmaps ||--o{ learning_milestones : roadmap_id
  users ||--o{ student_resource_progress : user_id
  learning_resources ||--o{ student_resource_progress : resource_id
  learning_roadmaps ||--o{ roadmap_share_links : roadmap_id
  users ||--o{ roadmap_share_links : user_id

  academic_subjects ||--o{ academic_marks : subject_id
  academic_subjects ||--o{ academic_attendance : subject_id
  academic_subjects ||--o{ academic_enrolments : subject_id
  users ||--o{ academic_marks : user_id
  users ||--o{ academic_attendance : user_id
  users ||--o{ academic_enrolments : user_id
  users ||--o{ consent_records : user_id

  users ||--o{ mentor_referrals : "student user_id"
  users ||--o{ mentor_referrals : assigned_to_id
  departments ||--o{ mentor_referrals : department_id
  users ||--o{ audit_events : "actor / subject (SET NULL)"

  mentor_documents ||--o{ mentor_chunks : document_id
  users ||--o{ mentor_conversations : user_id
  mentor_conversations ||--o{ mentor_messages : conversation_id
  users ||--o{ mentor_requests : user_id

  users ||--o{ kiosk_devices : registered_by_id
  users ||--o{ institution_settings : updated_by_id

  academic_marks {
    uuid user_id
    uuid subject_id
    string assessment_name
    string assessment_type
    numeric score
    numeric max_score
    date assessed_on
    string source "synthetic_demo | manual_import | institution_api"
    string source_reference
    timestamptz synced_at
  }
  roadmap_share_links {
    string token_hash "SHA-256 only"
    timestamptz expires_at
    timestamptz revoked_at
    int access_count
  }
  kiosk_devices {
    string token_hash "SHA-256 only"
    timestamptz last_heartbeat_at
    json last_status "operational fields only"
  }
  institution_settings {
    int id "always 1"
    int kiosk_idle_seconds "30-600"
    int aggregate_min_group_size "5-100"
  }
```

Deletion behaviour: most student-owned tables cascade from `users`. Assessment attempts, responses and skill evidence do not cascade, so `privacy_service.delete_account` removes them explicitly first. `audit_events` keeps rows with the user reference set to NULL.

## 5. Migrations

Alembic chain (oldest first): `84dde5c86487` (roles) → `f85bbddf0cbb` (email verification) → `083e512f19ae` (refresh sessions) → `9b670994e1f8` (password resets) → `f50b3e7a013e` (Google sub) → `b64b151be195` (student profiles) → `c731a4e92001` (intelligence) → `d842b5f03102` (learning resources) → `e953c6a14203` (Mentor RAG) → `f064d7b25304` (learning progress) → `a175e8c36405` (assessment drafts) → `a1c5e7d93405` (campus mentor: academic records, consent, audit, share links, referrals, faculty role) → `b2d6f8e14506` (campus completion: enrolments, institution settings, departments, faculty scoping, kiosk devices, portfolio columns). Both campus migrations are additive. SQL previews: `backend/docs/campus-mentor-migration-preview.sql`, `backend/docs/campus-completion-migration-preview.sql`.

## 6. Design decisions

See `docs/adr/` for the recorded decisions: deterministic analytics outside the LLM, fragment-borne hashed share tokens, department-scoped faculty access, single-tenant institution model, in-process rate limiting, self-reported portfolio separation, configurable Unicode PDF fonts, kiosk heartbeat monitoring, and deterministic checks of student statements about their own performance (ADR 0009). The frontend design system (tokens, light theme only) is described in `FRONTEND_UI_UX_AUDIT.md`.
