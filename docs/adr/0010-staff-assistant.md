# ADR 0010: Staff AI assistant uses permission-checked tools, aggregates and confirmed actions

- Status: Accepted (implemented in `backend/app/services/staff_assistant.py`, `backend/app/api/v1/staff_assistant.py`, `frontend/src/components/admin/StaffAssistant.tsx`)
- Date: 2026-12-01

## Context
Faculty, administrators and super administrators asked for an AI assistant for analytics, student performance insights, document verification, knowledge-base questions and portal help. The staff portal already enforces roles, per-permission grants for administrators and department scope for faculty. A free-form model with database access would bypass those rules, could leak individual student data to a cloud vendor, and could take irreversible actions from an ambiguous sentence.

## Decision
1. **Deterministic routing** (English, Hindi, Hinglish keywords) to a fixed set of tools: analytics, cohort performance, verification queue, knowledge base, portal guidance. Questions about one student ("marks of …", "chat history") get a fixed refusal pointing to the consent-gated pages.
2. **Every tool re-checks access**: `require_staff`, admin permission grants (`academic.verify`, `learners.manage`) and faculty department scope (`scope_service`). Out-of-scope items look like missing items.
3. **Privacy**: tools return aggregates. Department-scoped counts between 1 and the institution's minimum group size (at least 5) are withheld; cohort means need at least that many learners. The model only ever receives approved knowledge-base text for knowledge questions, never names, emails, enrolment numbers or files. A model answer is shown only if it cites real sources and no others; otherwise source excerpts are shown.
4. **Sensitive actions are two-step**: `prepare` returns a human-readable summary and an HMAC-signed token bound to the user, action, target and reason, valid for 5 minutes. `confirm` (explicit `confirm: true`) re-checks permission and scope, consumes a single-use nonce, executes through the same service functions as the manual pages, and writes audit events. Rejections require a reason.
5. **Audit** records the tool and language of every query, never the question text. Per-user rate limits: 20 questions and 30 actions per minute.

## Consequences
- Answers are predictable, testable (`tests/test_staff_assistant.py`, `frontend/e2e/assistant.spec.cjs`) and cost nothing except knowledge-base questions (one free-tier Cloudflare call).
- The assistant cannot answer open analytical questions outside its tools; staff use the existing pages for those.
- The single-use nonce store is in process memory (one Render worker). With several workers a replay inside the 5-minute window would still hit the target's state check (already reviewed → 409).
