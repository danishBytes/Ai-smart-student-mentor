# AI Mentor with Ollama (free, local, no API key)

Trialshopy's AI Mentor runs **entirely on your own computer** through [Ollama](https://ollama.com).
The chat model and the embedding model are free, open models; no API key, account or paid
service is involved, and student questions never leave the machine.

Zero-cost policy, enforced in `app/services/mentor_provider.py`:

- `MENTOR_PROVIDER=ollama` (native Ollama API) is the only selectable provider.
- Every model URL must be on this computer (`localhost`, `127.0.0.1`, `::1`, `host.docker.internal`).
  Hosted AI APIs (OpenAI, Groq, OpenRouter, Gemini, ...) are refused by name and by URL.
- `OPENAI_API_KEY` / `MENTOR_API_KEY` are never needed.
- There is **no fallback** to a paid provider. If Ollama is down, students see a clear message
  and the administrator gets the recovery step (see Troubleshooting).

## 1. Install Ollama (Windows)

```powershell
winget install Ollama.Ollama        # or the installer from ollama.com/download
ollama --version
```

The installer starts a background server on `http://localhost:11434` (tray icon).

## 2. Pull the models

```powershell
ollama pull qwen2.5:3b          # chat model, about 1.9 GB
ollama pull nomic-embed-text    # embeddings, about 0.3 GB
```

## 3. Configure the backend (`backend/.env`)

```env
MENTOR_PROVIDER=ollama
MENTOR_BASE_URL=http://localhost:11434
MENTOR_MODEL=qwen2.5:3b
MENTOR_EMBEDDING_MODEL=nomic-embed-text
MENTOR_TIMEOUT=60          # includes model loading on the first question after a restart
MENTOR_NUM_CTX=8192        # context window requested from Ollama on every call
MENTOR_KEEP_ALIVE=30m      # keeps the models loaded between questions
MENTOR_MAX_CONTEXT=8000    # characters of record + sources + history per prompt
```

Restart uvicorn afterwards (`--reload` watches `.py` files, not `.env`).

Why the native API: Ollama's OpenAI-compatible `/v1` endpoint cannot set the context window per
request, so prompts longer than the server default (often 2-4k tokens) were **silently
truncated** - usually cutting the system prompt with its grounding rules. The native `/api/chat`
call sends `num_ctx`, `num_predict`, `temperature` and `keep_alive` every time, and the backend
logs a warning if a prompt approaches the window. Embeddings from `/api/embed` are bit-identical
to `/v1/embeddings` (verified 2026-11-23), so an existing index stays valid.

The older `MENTOR_PROVIDER=openai_compatible` setting is rejected. Use the native Ollama configuration above.

## 4. Verify (no database writes)

```powershell
cd backend
..\backend-venv\Scripts\python.exe -m app.commands.check_mentor
```

It first checks that Ollama is running and both models are installed, then sends one embeddings
request and two chat requests with synthetic text. Expected last line:
`Live embeddings, general generation, cited generation and citation validation passed.`

The student-facing equivalent is `GET /api/v1/mentor/status`: it reports `engine` =
`ok` | `unreachable` | `model_missing` | `error` | `not_configured`, and the AI Mentor page shows
the recovery message with a *Check again* button when the engine is not ready.

## 5. Index knowledge (database write)

Retrieval only searches `mentor_documents` whose `embedding_model` matches
`MENTOR_EMBEDDING_MODEL`.

- **Catalog sync**: turns every active career and learning resource into a Markdown document from
  catalog facts only. Idempotent; re-indexes after an embedding-model change.
  ```powershell
  ..\backend-venv\Scripts\python.exe -m app.commands.sync_mentor_knowledge --dry-run   # preview only
  ..\backend-venv\Scripts\python.exe -m app.commands.sync_mentor_knowledge             # embed + save
  ```
  Or *Admin → Mentor documents → Preview / Sync catalog to Mentor*.
- **Admin documents**: add approved material in *Admin → Mentor documents* and mark it active.

Changing only the **chat** model (`MENTOR_MODEL`) needs no re-indexing.

## 6. Troubleshooting

| Student sees | Cause | Fix |
| --- | --- | --- |
| "The AI Mentor is offline because the local AI engine (Ollama) is not running" | Ollama server stopped | Open the Ollama app (or `ollama serve`), check `ollama list`, then *Check again* |
| "The AI Mentor model "…" is not installed in Ollama" | Model not pulled / typo in `.env` | `ollama pull <model>` |
| "The local AI model did not answer within 60 seconds" | Cold start: model loading from disk, or a model too big for the GPU | Wait and retry; keep `MENTOR_KEEP_ALIVE=30m`; raise `MENTOR_TIMEOUT`; use a smaller model |
| "The AI Mentor is switched off" | `MENTOR_PROVIDER` empty | Set `MENTOR_PROVIDER=ollama` and restart the backend |
| "The AI Mentor only runs on free local models" | `.env` still names a paid provider (e.g. `openai`) | Set `MENTOR_PROVIDER=ollama` |

Warm the model before a demo: `ollama run qwen2.5:3b "hi"` (the first load on the RTX 2050
takes 10 s to 2 min depending on disk cache).

## 7. Choosing a stronger free model (hardware check)

Measured on this machine on 2026-11-23:

| Component | Value |
| --- | --- |
| CPU | Intel Core i5-1240P (12 cores / 16 threads) |
| RAM | 15.7 GB total (about 2 GB free with the usual apps open) |
| GPU | NVIDIA GeForce RTX 2050, **4 GB VRAM** (plus Intel Iris Xe) |
| Disk free | C: 21 GB, D: 100 GB, E: 84 GB |
| Loaded now | qwen2.5:3b 2.3 GB at 8k context + nomic-embed-text 0.3 GB, both 100% GPU |

Rule of thumb: the model file + KV cache for an 8k context + the embedding model must fit in
about 3.8 GB of VRAM. Anything larger spills layers to the CPU and becomes several times slower,
which on this laptop pushes answers past the timeout.

| Model (Ollama tag) | Download | Fits 4 GB with 8k ctx? | Expected effect |
| --- | --- | --- | --- |
| `qwen2.5:3b` (current) | 1.9 GB | Yes, with room to spare | Baseline. Good English and code; Hindi prose unreliable |
| `qwen3:4b-instruct-2507-q4_K_M` | ~2.5 GB | Yes, tight (~3.5 GB loaded) | **Best candidate.** Newer generation, stronger reasoning, code and multilingual (119 languages). Non-thinking instruct variant, so no hidden reasoning delay |
| `gemma3:4b` | 3.3 GB | Borderline; likely partial CPU offload at 8k | Good multilingual; probably slower here |
| `phi4-mini` (3.8B) | ~2.5 GB | Yes, tight | Strong English reasoning; weaker Hindi |
| `qwen2.5:7b` / `llama3.1:8b` | 4.7-4.9 GB | **No** - partly CPU | Better answers but likely 2-4x slower and timeouts |

Upgrading is a configuration change only (after measuring - see below):

```powershell
ollama pull qwen3:4b-instruct-2507-q4_K_M     # check the exact tag and size on ollama.com/library/qwen3 first
# backend/.env:  MENTOR_MODEL=qwen3:4b-instruct-2507-q4_K_M
..\backend-venv\Scripts\python.exe -m app.commands.check_mentor
..\backend-venv\Scripts\python.exe -m tests.evaluate_mentor_live report.json --suite all --repeat 2
```

Keep `qwen2.5:3b` installed until the new model passes the evaluation at least as well; switching
back is one line in `.env`. Do not change `MENTOR_EMBEDDING_MODEL` at the same time (that needs a
re-index and recalibrated similarity thresholds).

## One-step setup

After installing Ollama, `scripts/setup-ollama.ps1` (run from `backend/`) pulls the models, sets
`OLLAMA_CONTEXT_LENGTH`/`OLLAMA_KEEP_ALIVE` as server-wide defaults, appends the `MENTOR_*` lines
above to `.env` if missing, runs `check_mentor`, and previews the catalog sync.
