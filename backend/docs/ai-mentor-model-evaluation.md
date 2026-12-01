# AI Mentor model evaluation and GPT migration (2026-11-23)

> **Current verification — 25 November 2026:** local Ollama only (`qwen2.5:3b`, `nomic-embed-text`), `trialshopy_dev_db` evaluations. Fresh Local **26/35 (exit 1)**, Live **56/56 (exit 0)**, Academic **38/38 (exit 0)**. These are new generations, not the previous Local 25/35 recording or its 31/35 rescore. Manual review still fails Hindi/Hinglish teaching and the exact standalone print/None question. Passing heuristics do not establish teaching quality. Full evidence, exact prompts, latency, citations, checker limitations and raw-report paths: [25 November quality verification](mentor-quality-verification-2026-11-25.md).

> Final regressions: quality **39 passed**, all Mentor **423 passed**, full backend **974 passed**, frontend units **48 passed**, default Playwright **34 passed**, live Mentor Playwright **4 passed** after correcting an obsolete record-priority assertion (first run 3 passed / 1 failed retained). Final runs have zero failures/skips; TypeScript, lint and production builds passed. Verification is executed; **AI quality acceptance remains failed**. No primary-database changes, hosted APIs, downloads, commits or deployment.

> **Decision 2026-11-23 (later the same day): the GPT migration below is NOT adopted.** The project
> budget for AI APIs is zero, so the Mentor runs only on free local models through Ollama
> (`qwen2.5:3b` + `nomic-embed-text`). The backend now refuses paid/hosted providers
> (`MENTOR_PROVIDER=openai` is rejected). The model-independent fixes in this document (concept
> documents, acronym / attribution / current-level guards) remain in force. The GPT comparison is
> kept only as a record; for upgrading to a stronger *free* local model see
> `docs/ollama-mentor-setup.md` section 7.

## Why

A student asked "What is RAG?" and the Mentor answered "Relevance, Accuracy, and Generality".
RAG means **Retrieval-Augmented Generation**. While testing the full student journey, the same
model also invented book authors ("Python Essential Reference" by Bruce Eckel; the author is David
Beazley) and stated an unassessed skill's *target* level as the student's current level.

## Current setup (verified)

| Setting | Value |
|---|---|
| Provider | `openai_compatible` -> local Ollama 0.40 (`http://localhost:11434/v1`) |
| Chat model | `qwen2.5:3b` (3 billion parameters, quantised, on an RTX 2050) |
| Embeddings | `nomic-embed-text` (768 dimensions) |
| Retrieval | cosine similarity over `mentor_chunks`, hybrid lexical + semantic gate, top 4 |
| Validation | citation checks, catalog / profile / skill / academic validators (`mentor_grounding`) |

Root causes of the RAG answer: (1) a 3B model lacks reliable knowledge of AI terminology;
(2) `trialshopy_db` had an empty catalog and **zero** knowledge documents, so retrieval had
nothing to ground the answer; (3) no validator checked acronym expansions.

## Fixes that do not depend on the model

- `app/services/mentor_concepts.py`: 10 reviewed concept explanations (RAG, Jython, Python, OOP,
  lists vs tuples, decorators, LLMs, embeddings, REST, fine-tuning), each tied to a reference page
  checked on 2026-11-23, synced into the knowledge base by `sync_mentor_knowledge`.
- Acronym guard: wrong expansions of 19 known acronyms are removed. If the student asked what an
  acronym means and the answer lacks the correct expansion, it is stated first.
- Attribution guard: "Title" by Author claims are removed unless a retrieved source supports them.
- Current-level guard: "your X level is N" must equal the measured level. It is checked on career
  answers too, which previously had no skill validator.
- Stronger prompt rules on definitions, named books and student levels.

Result on the live local model: "What is RAG?" answers "RAG stands for Retrieval-Augmented
Generation", cited to the concept document and the IBM explainer. The fabricated level and book
attribution were removed from the career answer.

## GPT model comparison (official OpenAI pages, read 2026-11-23)

| Model | Input / cached / output (USD per 1M tokens) | Notes |
|---|---|---|
| `gpt-6-luna` | 0.10 / 0.01 / 0.50 | "most efficient model for focused, high-volume tasks"; knowledge cutoff 18 May 2026; 1.05M context; reasoning model (`reasoning.effort` none to max, default medium); Chat Completions and Responses supported |
| `gpt-6.1-terra` | 1.00 / 0.05 / 5.00 | fast; "clear, natural writing"; cutoff 1 Jun 2026 |
| `gpt-6.2-sol` | 2.00 / 0.10 / 10.00 | balanced intelligence and cost |
| `gpt-6.2-astra` | 8.00 / 0.40 / 40.00 | flagship for complex reasoning and coding |
| `gpt-5.4-mini` | 0.75 / 0.075 / 4.50 | older (cutoff Aug 2025) |
| `gpt-5-mini`, `gpt-5-nano`, `gpt-5.4-nano` | - | **deprecated** (`gpt-5.4-nano` shuts down 1 Apr 2027; its listed replacement is `gpt-6-luna`) |
| `text-embedding-3-small` | 0.02 | 1536 dimensions; not deprecated |

Hindi/Hinglish quality, factual accuracy and latency are not published per model. They must be
measured with `tests/evaluate_mentor_live.py` once a key is configured.

### Recommendation

Use **`gpt-6-luna`** with `MENTOR_REASONING_EFFORT=low`, and keep RAG and every validator.
The reasons:

- **Cost**: a typical Mentor turn is about 4,000 input and 600 output tokens, so roughly
  USD 0.0007 per answer (about 1,400 answers per dollar) before caching.
- **Freshness**: it has the newest knowledge cutoff of the efficient tier and is not deprecated.
- **Escalation path**: if the evaluation shows weak Hindi/Hinglish or tutoring quality, switch to
  `gpt-6.1-terra` (10x the price) by changing only `MENTOR_MODEL` and the price variables.

Embeddings: `text-embedding-3-small`. Switching embeddings re-indexes the knowledge base, since
retrieval only uses chunks whose `embedding_model` matches the configured one.

## What changed in the provider

For `MENTOR_PROVIDER=openai`, requests now:

- omit `temperature` (reasoning models reject it);
- send `reasoning_effort` (`MENTOR_REASONING_EFFORT`, default `low`);
- reserve at least 2,500 `max_completion_tokens`, because reasoning tokens count against that budget;
- keep `store: false`.

Token usage is logged without any prompt text, and stored in each answer's `response_metadata.usage`.
Estimated cost is included when the `MENTOR_PRICE_*` variables are set. The key is read only from
the environment and is never logged or returned.

## Switching over (needs an API key)

1. In `backend/.env`, set:
   `MENTOR_PROVIDER=openai`, `MENTOR_API_KEY=<key>`, `MENTOR_MODEL=gpt-6-luna`,
   `MENTOR_EMBEDDING_MODEL=text-embedding-3-small`, `MENTOR_REASONING_EFFORT=low`,
   `MENTOR_TIMEOUT=60`, `MENTOR_PRICE_INPUT_PER_M=0.10`, `MENTOR_PRICE_CACHED_INPUT_PER_M=0.01`,
   `MENTOR_PRICE_OUTPUT_PER_M=0.50`. Remove `MENTOR_BASE_URL`.
2. Restart the API, then run `python -m app.commands.check_mentor` (makes one real request).
3. Re-index: `python -m app.commands.sync_mentor_knowledge` (70 documents, a few cents).
4. Evaluate: `python -m tests.evaluate_mentor_live report.json --suite all --repeat 2`.

GPT integration has **not** been verified with a real request: no OpenAI key is configured.
