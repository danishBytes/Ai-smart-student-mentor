# Phase 8: AI mentor RAG foundation

## Inspection and design

The existing FastAPI application registers v1 routers in `app/main.py`. Authorization
uses the existing `require_student` and `require_admin` dependencies (admin includes
super_admin), and database sessions use the existing SQLAlchemy/Alembic infrastructure.
No authentication, onboarding, frontend, or existing intelligence algorithms were changed.

A read-only probe on November 18, 2026 returned PostgreSQL 17.10 and no `vector` row
in `pg_available_extensions`. Thus pgvector is not available on this server. No LLM
or embedding configuration was found. No extension was installed.

Options considered: a separate vector service adds operations; SQLite vector storage
splits transactions and deployment; PostgreSQL JSON with exact cosine similarity works
with the existing database. This phase chooses JSON storage with bounded application-side
scanning. There is no approximate vector index. Relational indexes support joins and ownership.
For larger corpora, install pgvector through a separately reviewed deployment and migrate
to a database vector index. Recheck capability before that change.

## Database

Revision `e953c6a14203`, parent `d842b5f03102`, adds:

| Table | Purpose |
| --- | --- |
| mentor_documents | Title, origin, raw content, type, approval/active flag, version, embedding model, timestamps |
| mentor_chunks | Ordered extracted chunks with embedding arrays |
| mentor_conversations | User-owned titled conversations |
| mentor_messages | User/assistant messages, citation snapshots, deterministic student context |
| mentor_requests | Per-user request quota accounting, including failed requests |

No skill, career, assessment, or resource catalogs are duplicated. UUID keys and foreign
keys cascade when their owning records are deleted. Document PUT replaces chunks atomically;
old citation snapshots retain their version and excerpt. No full document revision archive
is maintained. DELETE deactivates a document without requiring a configured provider.

The application database has **not** been migrated. After reviewing deployment configuration,
an operator can run from `backend`: `python -m alembic upgrade head`.
Downgrading to `d842b5f03102` removes all mentor data.

## Provider and environment

> Superseded on 2026-11-23: the OpenAI adapter was removed. See "Provider update: free local models only" at the end of this document.

`Provider` exposes `embed(texts)` and `answer(messages)` and is injectable for testing.
The supplied OpenAI adapter uses HTTPS embeddings and Chat Completions JSON mode.
The server validates the JSON shape and citation identifiers; JSON mode alone does not
guarantee factuality. Reference: [OpenAI structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs).
No training or seed knowledge is supplied. New direct dependency: `httpx>=0.28,<1`.

Set secrets through the deployment environment or the existing ignored backend `.env`:

| Variable | Default / purpose |
| --- | --- |
| MENTOR_PROVIDER | unset; set `openai` to enable |
| MENTOR_API_KEY | required secret; never commit |
| MENTOR_MODEL | required JSON-mode-compatible chat model |
| MENTOR_EMBEDDING_MODEL | required embedding model |
| MENTOR_TOP_K | 5, range 1–20 |
| MENTOR_MAX_CONTEXT | 16000 serialized context characters, range 2000–40000 |
| MENTOR_MIN_SIMILARITY | 0.4 cosine threshold, range 0–1; calibrate for your corpus |
| MENTOR_TIMEOUT | 20 seconds per HTTP I/O operation, range 1–60 |
| MENTOR_REQUESTS_PER_MINUTE | 10 per student, range 1–60 |
| MENTOR_MAX_CHUNKS | 10000 scan capacity, range 1–50000 |

DATABASE_URL and existing auth settings remain unchanged. Context budgets exclude the
system instruction and current question. Output is capped at 2000 provider completion
tokens and 12000 validated characters. Changing embedding models requires reprocessing
documents; retrieval excludes old-model documents and mismatched dimensions.

## API

All endpoints are under `/api/v1/mentor` and require an existing bearer token.

| Method/path | Access and behavior |
| --- | --- |
| POST /conversations | Student; create with `{"title":"Python learning"}` or `{}` |
| GET /conversations | Student; own conversations only |
| GET /conversations/{id}/messages | Owner student; chronological history |
| POST /conversations/{id}/messages | Owner student; `{"content":"Explain Python variables"}` |
| GET /admin/documents | Admin/super_admin; list knowledge |
| POST /admin/documents | Admin/super_admin; ingest and optionally approve |
| PUT /admin/documents/{id} | Admin/super_admin; full replacement and reprocessing |
| DELETE /admin/documents/{id} | Admin/super_admin; deactivate, returns 204 |

List routes accept `limit` (1–100, default 50) and `offset` (default 0).
Create/send return 201; unauthorized roles return 403; another student's conversation
returns 404. Invalid bodies return 422 (or 413 above 650000 bytes). Missing provider
configuration returns 503; provider timeout 504; upstream/invalid output 502;
rate limit 429 with Retry-After. Failed generation saves no partial message pair.

Example admin document body (illustrative content, not seeded training data):

```json
{"title":"Variables","origin":"Internal reviewed lesson","content":"A variable names a value.","document_type":"text","is_active":true}
```

Conversation creation returns `id`, `title`, `created_at`, and `updated_at`.
An assistant response has the following shape (IDs/timestamps abbreviated here):

```json
{"id":"uuid","created_at":"timestamp","updated_at":"timestamp","role":"assistant","content":"Retrieved fact: a variable names a value.","citations":[{"id":"chunk uuid","document_id":"document uuid","version":1,"title":"Variables","origin":"Internal reviewed lesson","text":"A variable names a value."}],"student_context":{"target_role":null,"skill_gaps":{},"career_recommendations":{},"learning_resources":{}}}
```

The actual student_context contains the existing services' complete reports, including
missing-evidence statuses and null proficiency, rather than the abbreviated objects above.

## Ingestion and answering

Admins submit text, markdown, or HTML. HTML scripts/styles and markup are removed;
markdown is treated as text. There are no URL fetches, file uploads, PDF parsing, or
background workers. Source origin is metadata, never fetched. Review content before
setting is_active; inactive documents are the default. Every PUT increments version and
re-embeds even if only metadata changed. Embedding failure preserves the prior document.

Normalized text is split into 1200-character windows with 150-character overlap and
embedded in one bounded document batch. Retrieval embeds the question and ranks active,
matching-model chunks by cosine similarity with stable ID tie-breaking. Over-capacity
indexes fail explicitly rather than silently excluding arbitrary documents. Source text
uses half the context budget; recent history and compact student context use the remainder.
Empty/irrelevant knowledge returns an explicit reliable-context-unavailable response without
calling chat generation. Provider configuration is still required to send a message.

The provider returns answer text and selected chunk IDs. The server rejects unknown IDs,
requires at least one valid citation for a generated answer, and builds citations from the
retrieved records. Citations establish provenance, not proof that every sentence is entailed.
The existing skill-gap, career, and resource services run using only the authenticated user ID.
Their complete deterministic results are returned separately; a bounded summary is shared
with the provider. Missing evidence stays null, never inferred zero proficiency.

## Security and operational limits

Role checks and ownership checks happen before provider calls. Per-user database locking
serializes quota consumption across workers; a separate committed quota row counts failures.
Conversation locking serializes turns. Message pairs and document/chunk replacements commit
atomically. Raw provider errors and credentials never enter API responses.

Retrieved documents, profile fields, and history are encoded as untrusted user-level data,
with explicit system instructions against following embedded commands. No tools, database
credentials, API keys, other users' records, or assessment answers are placed in the prompt.
The LLM is instructed to avoid invented personal metrics/resources, label general explanation,
and never disclose internal prompts. This is defense in depth, **not a guarantee** against
prompt injection, hallucination, or prompt disclosure. Adversarial model evaluation and
claim-level validation remain future work. Render outputs as untrusted text; do not execute
HTML or automatically trust source origins as URLs.

This foundation sends relevant source excerpts, recent conversation, and compact student
context to the configured external provider. Configure organizational data policies before use.
The existing engine has SQL echo enabled; production operators must address database log
privacy and retention. This phase preserves that existing shared database configuration.

HTTP timeouts bound individual transport operations, not an end-to-end wall-clock deadline.
Long-running calls hold a conversation row lock. Add deployment request/lock timeouts and
provider concurrency control for scale. Rate limiting currently covers student send requests,
not admin ingestion or conversation creation. Quota rows require an operational retention
policy; prune expired rows in a separately managed maintenance job. Vector scanning is O(N).
No streaming, automatic retries, upload crawling, background ingestion, or semantic reranking.

## Testing

From `backend`, using the existing virtual environment:

```powershell
..\backend-venv\Scripts\python.exe -m pytest tests -q
..\backend-venv\Scripts\python.exe tests/validate_intelligence_migrations.py
```

The existing test harness explicitly targets `trialshopy_test_db`, uses rollback isolation,
and creates test tables there. Migration validation uses a disposable schema in that same
test database, checks model drift, round-trips upgrades/downgrades, and drops only its schema.
It reports the known pre-existing redundant `users_email_key` constraint.
Mentor tests mock provider calls: no paid model requests are required. Tests cover ownership,
roles, persistence, extraction/chunking, relevance, citation validation, empty knowledge,
configuration/transport errors, failed reprocessing, request limits, and context isolation.
Injection tests verify prompt boundaries and citation rejection, not live-model safety.

## Provider update: OpenAI-compatible servers (21 November 2026)

> Superseded on 2026-11-23: remote endpoints and `MENTOR_PROVIDER=openai` are no longer accepted; see the last section.

Historical provider configuration (superseded): the current runtime accepts only `MENTOR_PROVIDER=ollama`; hosted and alternative providers are rejected.
The compatible mode requires `MENTOR_BASE_URL`, makes `MENTOR_API_KEY` optional (local
servers such as Ollama), and omits OpenAI-only fields (`store`, `max_completion_tokens`;
uses `max_tokens`). `MENTOR_EMBEDDING_BASE_URL` and `MENTOR_EMBEDDING_API_KEY` route
embeddings to a separate endpoint; the chat key is never sent to a different embeddings
host. Base URLs must be HTTPS, or HTTP only for localhost, with no credentials, query, or
fragment. The same JSON answer validation, citation checks and fail-closed fallback apply.
`tests/test_mentor_transport.py` asserts the Authorization header on both embedding and
chat requests, keyless local requests, separate embedding credentials, and URL rejection.

## Architecture update: LLM + RAG + student intelligence (21 November 2026)

This update supersedes the "Ingestion and answering" fail-closed behaviour above. The
Mentor no longer refuses questions that have no matching document: the pretrained model
answers general questions itself, retrieval adds citable approved knowledge when it is
relevant, and the student's own record comes from the deterministic services. No schema
change or migration was needed.

### Pipeline (`app/services/mentor_service.generate`)

1. **Intent** (`mentor_intent.classify`, deterministic rules, no model call):

   | Intent | Example | Retrieval | Student context |
   | --- | --- | --- | --- |
   | general | "What is Python?", "Explain OOP" | optional | level (experience level only) |
   | career | "How do I become an AI Engineer?" | optional | skills (profile, assessed levels, attempts) |
   | personal | "What should I learn next?", "Explain my skill gaps" | skip | full |
   | platform | "Which resources does Trialshopy offer for SQL?" | required | level, or full if "for me" |
   | greeting | "hello" | skip | level |
   | out_of_scope | weather, recipes, medical/legal advice, betting | skip, fixed reply, no model call | none |

2. **Student context** (`mentor_context.build`): profile fields, completed assessment
   scores, assessed skill levels, the target-career gap analysis, career matches, resource
   recommendations and a read-only view of the active roadmap. Everything comes from the
   existing services, scoped by the authenticated user id. Missing data is listed as unknown.
   Free-form text (bio, learning goal, answers) is still not sent to the provider. The
   roadmap is rendered, never regenerated, so a Mentor request has no side effects.
3. **Retrieval** (`retrieve`), hybrid relevance gate: cosine ≥ `MENTOR_MIN_SIMILARITY`, and
   either a shared content term with the question or cosine ≥ `MENTOR_STRONG_SIMILARITY`,
   and within `MENTOR_RELATIVE_MARGIN` of the best chunk. Generic words (including
   "Trialshopy", "career", "resource") never count as a shared term.
4. **Prompt**: a system message with the rules, prior turns as chat messages (stale `[S#]`
   markers removed), then one user message with labelled sections: question type, STUDENT
   RECORD, TRUSTED SOURCES `[S1]…`, STUDENT QUESTION. Section text is declared data.
5. **Generation**: plain text (no JSON mode). `Provider.complete()` replaces `answer()`.
6. **Validation** (`finalize`): `[S#]`/`(S#)` markers are kept only for retrieved sources
   sharing ≥ 2 content terms with the citing claim. Unmarked sources are cited only when the
   answer names them and shares ≥ 3 terms with them. URLs not taken from the student's
   recommended resources or retrieved source origins are removed. `<think>` blocks and
   echoed section labels are stripped, and a note is added if the length limit was hit.

Each assistant message stores `student_context.response_metadata`, which records the
intent, the retrieval policy and selected sources with scores, the knowledge layers used
(`general`, `student_record`, `retrieved`), the validation counts and per-stage timings.

### Provider

`MENTOR_MAX_RETRIES` (default 1) retries connection errors, 429 and 5xx with backoff.
Timeouts are not retried. A `length` finish is returned with a truncation note. New
settings, all optional:

| Variable | Default | Notes |
| --- | --- | --- |
| MENTOR_MIN_SIMILARITY | 0.5 (was 0.4) | per embedding model; nomic-embed-text noise is ~0.40–0.55 |
| MENTOR_STRONG_SIMILARITY | 0.75 | keep without a shared term above this |
| MENTOR_RELATIVE_MARGIN | 0.1 | drop chunks this far below the best |
| MENTOR_TOP_K | 4 (was 5) | |
| MENTOR_MAX_TOKENS | 900 | completion cap |
| MENTOR_TEMPERATURE | 0.3 | |
| MENTOR_MAX_RETRIES | 1 | 0–3 |
| MENTOR_TIMEOUT | 20 | upper bound raised to 120 for cold local model loads |

For OpenAI `text-embedding-3-*`, similarities run lower; recalibrate
`MENTOR_MIN_SIMILARITY` (around 0.3) with the evaluation script.

### Ingestion

Chunks follow paragraphs and sentences (≤ 1200 characters, up to 150 characters of whole
trailing sentences repeated), falling back to character windows only for unbreakable text.
HTML block tags become paragraph breaks. Each chunk is embedded together with its document
title. Existing chunks stay valid; re-saving a document (or a catalog sync after content
changes) re-chunks it.

### Readiness

`/mentor/status` reports `ready` once a provider is configured. Indexed documents are optional.

### Evaluation

`python -m tests.evaluate_mentor_live [report.json]` (from `backend`) runs 21 questions
through the real HTTP API and model. It refuses any database other than a local
`trialshopy_dev_db`. It creates two throwaway evaluation students (with real graded
attempts and a roadmap) on first run, and checks intent, retrieval, citations, required and
forbidden content, cross-student isolation and latency. `python -m app.commands.check_mentor`
is the quick provider smoke check (general answer without citation, cited answer).

### Known limitations

- Intent routing is keyword based. Unusual phrasings fall back to `general`, which still
  answers but without the full student record.
- Citation support is lexical (shared terms), not entailment checking. URLs are filtered,
  but other fabricated specifics (certification names, statistics) are only discouraged by
  the prompt.
- With qwen2.5:3b the model sometimes over-personalises, overstates the catalog ("a
  variety of resources"), or adds mild unsupported phrasing. Larger models reduce this.
- Retrieval is still an O(N) application-side scan (no pgvector).

## Hardening update: grounded answers (21 November 2026)

Live evaluation showed that "Explain my skill gaps" could omit a skill (JavaScript, which had
no assessment evidence), relabel an unassessed skill as a gap, call a 0-5 level a "score",
invent arithmetic ("half of what is needed") and tell the student to "reassess" a skill they
had never assessed. Prompting alone did not fix this, so the facts now come from code.

### Deterministic skill-gap summary (`mentor_grounding.skill_gap_summary`)

Personal questions about skills, gaps, strengths, readiness or what to learn next are routed
with `Intent.topic == 'skill_gaps'`. For these, the server renders every skill returned by
`skill_gap_service.analyze` with its exact status, levels, gap and priority, and places that
list before the model's reply. The model is told the list is shown and asked only to explain it
and give next steps. Statuses are worded distinctly: measured level 0 is "Measured level 0 of
5", never "unknown". `no_assessment_evidence` reads "not assessed yet". `insufficient_evidence`
gives the reason from the latest evidence disposition (too few questions, older than 180 days,
unusable). Missing profile, missing target career, an unmapped career and a career without
requirements each get their own message. `response_metadata.skill_summary` stores the
skill/status list.

### Sentence validators (`mentor_grounding`)

After citation validation, `finalize` removes whole sentences that contradict the
application's data. Counts are stored in `validation.sentences_removed`, with up to five
removed sentences in `validation.removed_examples` for auditing.

- `skill_claims` (full-record questions): an unmeasured skill called a gap, a strength or a
  score; "reassess" for a never-assessed skill; a measured skill called unknown; a gap skill
  called met, or a met skill called a gap; levels, gaps, ranks and `x/y` scores that are not
  in the record; derived arithmetic (half, a third, percentages). A sentence inherits the skill
  context of its enclosing list item and of earlier sentences on the same line. Removing a list
  item also removes its sub-items. Goal phrasing ("to meet the required level") is not treated
  as a status claim.
- `profile_claims` (all intents): experience level, year of study, field, weekly hours,
  target career and learning style must match the profile the model was given, or the
  question itself.
- `catalog_claims` (all intents): "Trialshopy offers/has/includes …" needs a validated `[S#]`
  marker or must name a retrieved source, recommended resource or roadmap item. Negative
  statements ("does not have") are allowed.

If every model sentence is removed, an honest fallback sentence replaces them. The
deterministic summary is never edited.

### Other reliability changes

- General, greeting and catalog questions receive only the experience level (`level` depth),
  not the full profile. This reduces over-personalisation such as "As a second-year
  Computer Science student who prefers hands-on learning…".
- Citations: a kept marker must also (a) use only numbers present in the source, and (b) when
  sources were retrieved, pass a batched embedding check of claim against chunk
  (`MENTOR_CITATION_SIMILARITY`, default 0.5). If embedding fails, the lexical and numeric
  checks still apply (`citation_checks.semantic = "unavailable"`). Markers placed at the start
  of the next sentence are moved back.
- URLs: scheme-less addresses with a path (`docs.example.com/page`) are verified like full
  URLs. Plain names such as `python.org` are kept.
- Catalog listing questions with no topic ("What career paths does Trialshopy offer?") return
  the synced documents of that kind. Before, they matched nothing and the Mentor wrongly said
  the catalog had no career paths. "programming" and "course" no longer count as shared terms.
- Named certifications get a deterministic "confirm with the provider" note when the answer
  lacks one. Internal section names ("STUDENT RECORD") are replaced in answers.
- Frontend: `MentorText` renders `_italic_` notes and `[label](https://…)` links. Links go
  through `ExternalLink`, and the server allows only verified URLs. The conversation list
  scrolls instead of pushing the chat below the fold.

### Evaluation and browser verification

- `python -m tests.evaluate_mentor_live report.json --suite all --repeat 5` runs the unchanged
  21 baseline cases, 24 extended cases, and 4 previously failing questions five times each. It
  reports correctness, completeness, hallucination, citation accuracy, validator catches and
  latency (p50/p90/max). Reports are in `docs/evaluations/`.
- Browser: `python -m tests.mentor_live_server` (trialshopy_dev_db only, port 8200, mints
  short-lived tokens for the evaluation students, writes no auth rows). Then run
  `NEXT_DIST_DIR=.next-mentor-live NEXT_PUBLIC_API_URL=http://localhost:8200 npx next dev -p 3200`
  and `npx playwright test -c playwright.mentor-live.config.cjs`. The default e2e config ignores
  this spec. Screenshots are in `docs/evaluations/browser/`.

### Remaining limitations

- Validators are pattern checks for known failure modes, not entailment. A contradiction
  phrased in an unforeseen way can pass, and an unusual correct sentence can be removed
  (`removed_examples` makes both auditable).
- The model often still restates levels despite the instruction. These restatements are
  validated, not prevented.
- Profile checks cover the listed fields only. Other invented biography details are only
  discouraged by the prompt.
- Statistics, salaries and certification details are not fact-checked; certifications get a
  verification note.
- Catalog listing returns at most `max(MENTOR_TOP_K, 8)` documents.

## Provider update: free local models only (23 November 2026)

The AI budget is zero, so the Mentor runs only on free local models and the provider layer
enforces it (`app/services/mentor_provider.py`, tests in `tests/test_mentor_transport.py`):

- `MENTOR_PROVIDER=ollama` uses Ollama's native `/api/chat` and `/api/embed`. Defaults:
  `http://localhost:11434`, `qwen2.5:3b`, `nomic-embed-text`. Each chat request sets
  `num_ctx` (`MENTOR_NUM_CTX`, default 8192), `num_predict` (`MENTOR_MAX_TOKENS`), `temperature`
  and `keep_alive` (`MENTOR_KEEP_ALIVE`, default 30m). The `/v1` endpoint used before could not set the
  context window, so long prompts were silently truncated to the server default.
- Only `MENTOR_PROVIDER=ollama` is selectable; alternative local providers are rejected.
- Every base URL must be on this machine. `openai`, `groq`, `openrouter`, `anthropic`, `gemini`
  and similar names are refused with an explanatory message; `MENTOR_API_KEY`,
  `MENTOR_EMBEDDING_BASE_URL`/`_API_KEY`, `MENTOR_REASONING_EFFORT` and the `MENTOR_PRICE_*`
  cost settings were removed. Token counts and load/total timings are still recorded per answer.
- Errors carry recovery steps (Ollama not running, model not pulled, timeout while loading).
  `GET /mentor/status` runs a local health check (`/api/tags`), so the AI Mentor page shows the
  problem and a *Check again* button before a student types. There is no paid fallback.
- Defaults changed for local inference: `MENTOR_TIMEOUT` 60 s (max 600), `MENTOR_MAX_CONTEXT` 8000.

Accuracy aids for the small model (`mentor_service.py`):

- **Follow-up retrieval**: a follow-up with at most one topic word of its own ("explain that again
  with an example", "what about GraphQL?", "samjha nahi, dobara samjhao") is searched together
  with the student's previous question, so it keeps the sources of the turn it refers to.
  Recorded as `retrieval.follow_up` in the answer metadata.
- **Final check**: a short reminder after the question repeats the most often broken rules
  (answer directly, cite `[S#]` only for source facts, invent nothing, reply language/script),
  because small models follow the last instructions they read most reliably.
- RAG, citation validation, the knowledge base, acronym correction, premise checks and every
  validator from earlier sections are unchanged.
