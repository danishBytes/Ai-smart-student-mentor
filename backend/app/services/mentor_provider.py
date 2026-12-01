"""Local model provider boundary. Trialshopy runs its AI Mentor on free, local models only.

MENTOR_PROVIDER=ollama             Ollama's native API (recommended; the default in .env.example).
                                   MENTOR_BASE_URL defaults to http://localhost:11434,
                                   MENTOR_MODEL to qwen2.5:3b and MENTOR_EMBEDDING_MODEL to
                                   nomic-embed-text.
Ollama is the only selectable inference provider.
MENTOR_PROVIDER=cloud              Production only (Render cannot run Ollama): a provider's FREE tier
                                   through its OpenAI-compatible API (Google AI Studio, Groq or
                                   Cloudflare Workers AI - host allow-list, see CloudProvider).
MENTOR_PROVIDER unset or empty     The Mentor is switched off and says so.

Zero-cost policy: Ollama URLs must point at this machine (localhost, 127.0.0.1, ::1 or
host.docker.internal). Paid AI APIs (OpenAI, Anthropic, OpenRouter, ...) are refused, and there is
no fallback to a paid provider.

The native Ollama API is used because it lets the application set the context window
(MENTOR_NUM_CTX) and keep-alive per request; Ollama's OpenAI-compatible endpoint cannot, so long
prompts were silently truncated to the server default. Embeddings are identical on both
endpoints, so an index built through /v1 stays valid.
"""
import logging
import math
import os
import time
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol
import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError
from app.core import host_clock

log = logging.getLogger(__name__)

DEFAULT_OLLAMA_URL = 'http://localhost:11434'
DEFAULT_MODEL = 'qwen2.5:3b'
DEFAULT_EMBEDDING_MODEL = 'nomic-embed-text'
LOCAL_HOSTS = {'localhost', '127.0.0.1', '::1', 'host.docker.internal'}
_INFERENCE_SLOT = threading.BoundedSemaphore(1)

# Messages are shown to students (who see the first sentence) and to the administrator running
# the server (who needs the recovery step). They never contain configuration values or secrets
# except model names, which are not sensitive.
NOT_CONFIGURED = ('The AI Mentor is switched off. Administrator: set MENTOR_PROVIDER=ollama in backend/.env and '
                  'restart the backend (free, runs locally; see backend/docs/ollama-mentor-setup.md).')
INVALID_CONFIGURATION = ('The AI Mentor configuration is invalid. Administrator: check the MENTOR_* values in backend/.env '
                         'against backend/.env.example.')
PAID_PROVIDER_REFUSED = ('The AI Mentor only runs on free models. Administrator: set MENTOR_PROVIDER=ollama (local) or '
                         'MENTOR_PROVIDER=cloud (free-tier Gemini/Groq/Cloudflare) in backend/.env; paid AI APIs are not supported.')
REMOTE_URL_REFUSED = ('The AI Mentor only connects to a model server on this computer (localhost). Administrator: point '
                      'MENTOR_BASE_URL at your local Ollama, e.g. http://localhost:11434; hosted AI APIs are not supported.')
UNREACHABLE = ('The AI Mentor is offline because the local AI engine (Ollama) is not running. Administrator: start Ollama '
               '(open the Ollama app, or run "ollama serve"), check it with "ollama list", then try again.')
TIMED_OUT = ('The local AI model did not answer within {seconds:g} seconds. It may still be loading into memory - the '
             'first question after a restart can take one to two minutes. Please try again shortly. Administrator: if '
             'this keeps happening, check model residency, warm-up status and local resource pressure. '
             'The configured MENTOR_TIMEOUT budget was not extended.')
MODEL_MISSING = ('The AI Mentor model "{model}" is not installed in Ollama. Administrator: run "ollama pull {model}", '
                 'then try again.')
FAILED = ('The local AI engine returned an error. Please try again. Administrator: check the Ollama app or '
          '"ollama ps", and restart Ollama if the problem continues.')
INVALID_EMBEDDING = 'The local embedding model returned an invalid response. Please try again.'
INVALID_ANSWER = 'The local AI model returned an empty or invalid answer. Please try again.'


class Settings(BaseModel):
    top_k: int = Field(default=4, ge=1, le=20)
    # Characters of student record + sources + history placed in the prompt (see build_messages).
    max_context: int = Field(default=8000, ge=2000, le=40000)
    # Ollama context window in tokens. It must hold the system prompt, max_context characters,
    # the question and max_tokens of answer; 8192 suits 3-4B models on a 4 GB GPU.
    num_ctx: int = Field(default=8192, ge=2048, le=131072)
    keep_alive: str = Field(default='30m', pattern=r'^-?\d+(\.\d+)?(ms|s|m|h)?$')
    # Retrieval relevance gate (see mentor_service.retrieve). Similarity scales differ per
    # embedding model, so tune MIN/STRONG per model; defaults suit nomic-embed-text.
    min_similarity: float = Field(default=0.5, ge=0, le=1)
    strong_similarity: float = Field(default=0.75, ge=0, le=1)
    relative_margin: float = Field(default=0.1, ge=0, le=1)
    # Minimum cosine similarity between a cited claim and its chunk (semantic citation check).
    citation_similarity: float = Field(default=0.5, ge=0, le=1)
    # Local models load into memory on the first request after a restart; 60 s covers a warm
    # 3B model with room to spare. Raise it for larger models or slow disks.
    timeout: float = Field(default=60, ge=1, le=600)
    max_retries: int = Field(default=1, ge=0, le=3)
    max_tokens: int = Field(default=900, ge=128, le=4000)
    temperature: float = Field(default=0.3, ge=0, le=1.5)
    requests_per_minute: int = Field(default=10, ge=1, le=60)
    max_chunks: int = Field(default=10000, ge=1, le=50000)

    @classmethod
    def environment(cls):
        try:
            return cls(**{k: os.environ['MENTOR_' + k.upper()] for k in cls.model_fields
                          if os.environ.get('MENTOR_' + k.upper(), '').strip()})
        except ValidationError:
            raise HTTPException(503, INVALID_CONFIGURATION) from None


@dataclass
class Completion:
    text: str
    truncated: bool = False
    usage: dict | None = None


def _count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def usage_record(data, model):
    """Token counts and timings for one local completion (numbers and the model name only,
    never prompt or answer text). Local inference is free, so there is no cost field."""
    if not isinstance(data, dict):
        return None
    if 'prompt_eval_count' in data or 'eval_count' in data:  # Ollama native
        return {'model': model, 'prompt_tokens': _count(data.get('prompt_eval_count')),
                'completion_tokens': _count(data.get('eval_count')),
                'load_ms': _count(data.get('load_duration')) // 1_000_000,
                'total_ms': _count(data.get('total_duration')) // 1_000_000}
    usage = data.get('usage')
    if not isinstance(usage, dict):
        return None
    return {'model': model, 'prompt_tokens': _count(usage.get('prompt_tokens')),
            'completion_tokens': _count(usage.get('completion_tokens'))}


class Provider(Protocol):
    """Everything the Mentor needs from a model server: embeddings and plain chat completion."""
    embedding_model: str
    def embed(self, texts: list[str]) -> list[list[float]]: ...
    def complete(self, messages: list[dict]) -> Completion: ...


def vectors(values, count):
    try:
        if len(values) != count or not values:
            raise ValueError()
        size = len(values[0])
        if not 1 <= size <= 8192:
            raise ValueError()
        for v in values:
            if len(v) != size or any(isinstance(x, bool) or not isinstance(x, (float, int)) or not math.isfinite(x) for x in v):
                raise ValueError()
            if not math.isfinite(sum(x*x for x in v)) or sum(x*x for x in v) <= 0:
                raise ValueError()
        return values
    except (TypeError, ValueError, OverflowError):
        raise HTTPException(502, INVALID_EMBEDDING) from None


def base_url(value):
    """Normalized URL of a model server on this machine. Anything else is refused."""
    try:
        url = httpx.URL(value.strip())
    except (httpx.InvalidURL, TypeError, AttributeError):
        raise HTTPException(503, INVALID_CONFIGURATION) from None
    if url.userinfo or url.query or url.fragment or not url.host or url.scheme not in ('https', 'http'):
        raise HTTPException(503, INVALID_CONFIGURATION)
    if url.host not in LOCAL_HOSTS:
        raise HTTPException(503, REMOTE_URL_REFUSED)
    return str(url).rstrip('/')


def _same_model(wanted, installed):
    """Ollama lists 'nomic-embed-text:latest' for a configured 'nomic-embed-text'."""
    def full(name):
        return name if ':' in name.rsplit('/', 1)[-1] else name + ':latest'
    return full(wanted) in {full(name) for name in installed}


class _LocalServer:
    """Shared HTTP handling: bounded retries for transient failures and clear, secret-free errors."""
    model: str
    embedding_model: str
    url: str

    def __init__(self):
        self.settings = Settings.environment()
        self.deadline = None
        self.request_metrics = []

    def start_answer(self):
        # One budget for retrieval, generation, rewrites and citation verification. It is
        # measured in ACTIVE time: time the host spent in sleep/Modern Standby is not engine
        # time (see app.core.host_clock), and is reported separately as host_suspended_ms.
        self.deadline = host_clock.active_seconds() + self.settings.timeout

    def remaining(self):
        remaining = self.settings.timeout if self.deadline is None else self.deadline - host_clock.active_seconds()
        if remaining <= 0:
            raise HTTPException(504, TIMED_OUT.format(seconds=self.settings.timeout))
        return remaining

    def _client(self, timeout=None):
        return httpx.Client(timeout=self.remaining() if timeout is None else timeout, follow_redirects=False,
                            trust_env=False)

    def request(self, path, payload, model=None):
        """POST with bounded retries for connection errors and 5xx. Timeouts are not retried (a
        retry would double an already long wait). Upstream bodies are never surfaced."""
        started = host_clock.active_seconds()
        attempts = self.settings.max_retries + 1
        for attempt in range(attempts):
            last = attempt == attempts - 1
            watch = host_clock.Stopwatch()
            record = {'endpoint': path, 'attempt': attempt + 1,
                      'started_at': datetime.now(timezone.utc).isoformat()}
            self.request_metrics.append(record)
            try:
                if not _INFERENCE_SLOT.acquire(timeout=min(5.0, self.remaining())):
                    raise HTTPException(503, 'The local AI engine is busy. Please retry shortly.',
                                        headers={'Retry-After': '5'})
                try:
                    # Keep the host from idle-sleeping mid-request (the 7,451 s outlier was a
                    # request in flight when the laptop entered Modern Standby).
                    with host_clock.keep_awake(), self._client() as client:
                        response = client.post(self.url + '/' + path, json=payload)
                finally:
                    _INFERENCE_SLOT.release()
                # The budget is active time, so a host suspension alone does not discard a valid
                # answer; genuinely slow engine/network time still fails with 504.
                self.remaining()
                if host_clock.active_seconds() - started > self.settings.timeout:
                    raise HTTPException(504, TIMED_OUT.format(seconds=self.settings.timeout))
                if response.status_code == 404 and model:
                    raise HTTPException(503, MODEL_MISSING.format(model=model))
                if response.status_code == 429 or response.status_code >= 500:
                    if not last:
                        log.warning('Local model server returned %s; retrying', response.status_code)
                        time.sleep(0.5 * 2 ** attempt)
                        continue
                response.raise_for_status()
                return response.json()
            except httpx.TimeoutException:
                raise HTTPException(504, TIMED_OUT.format(seconds=self.settings.timeout)) from None
            except (httpx.ConnectError, httpx.RemoteProtocolError):
                if not last:
                    log.warning('Local model server connection failed; retrying')
                    time.sleep(0.5 * 2 ** attempt)
                    continue
                raise HTTPException(502, UNREACHABLE) from None
            except (httpx.HTTPError, ValueError):
                raise HTTPException(502, FAILED) from None
            finally:
                record['elapsed_ms'] = round(watch.wall() * 1000)
                record['active_ms'] = round(watch.active() * 1000)
                if watch.suspended():
                    record['host_suspended_ms'] = round(watch.suspended() * 1000)
                    log.warning('mentor transport: host was suspended for %.1f s during %s', watch.suspended(), path)
                record['finished_at'] = datetime.now(timezone.utc).isoformat()
                log.info('mentor transport endpoint=%s attempt=%d elapsed_ms=%d started_at=%s',
                         path, attempt + 1, record['elapsed_ms'], record['started_at'])

    def installed_models(self):
        raise NotImplementedError

    def health(self, timeout=3.0):
        """Cheap local check used by the status endpoints: is the server up and are both models
        installed? Returns {'state': 'ok' | 'unreachable' | 'model_missing' | 'error', ...}."""
        try:
            installed = self.installed_models(timeout)
        except (httpx.ConnectError, httpx.TimeoutException, httpx.RemoteProtocolError):
            return {'state': 'unreachable', 'message': UNREACHABLE}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return {'state': 'error', 'message': FAILED}
        if installed is None:  # the server cannot list models; assume they are present
            return {'state': 'ok'}
        missing = [m for m in dict.fromkeys((self.model, self.embedding_model)) if not _same_model(m, installed)]
        if missing:
            return {'state': 'model_missing', 'missing': missing, 'message': MODEL_MISSING.format(model=missing[0])}
        return {'state': 'ok'}


class OllamaProvider(_LocalServer):
    """Ollama's native /api/chat and /api/embed endpoints."""
    kind = 'ollama'

    def __init__(self):
        super().__init__()
        self.url = base_url(os.getenv('MENTOR_BASE_URL') or DEFAULT_OLLAMA_URL)
        # Users often copy the OpenAI-style address; the native API lives at the server root.
        if self.url.endswith('/v1'):
            self.url = self.url[:-3]
        self.model = os.getenv('MENTOR_MODEL') or DEFAULT_MODEL
        self.embedding_model = os.getenv('MENTOR_EMBEDDING_MODEL') or DEFAULT_EMBEDDING_MODEL

    def installed_models(self, timeout=3.0):
        with self._client(timeout) as client:
            response = client.get(self.url + '/api/tags')
        response.raise_for_status()
        return [row['name'] for row in response.json()['models']]

    def loaded_models(self, timeout=2.0):
        """Models currently resident in the engine (GET /api/ps)."""
        with self._client(timeout) as client:
            response = client.get(self.url + '/api/ps')
        response.raise_for_status()
        return [row.get('name') or row.get('model') for row in response.json().get('models') or []]

    def load_models(self, timeout):
        """Load both models without generating text (empty prompt / one short embedding). Used only by the
        background warm-up, never inside an answer budget."""
        with self._client(timeout) as client:
            client.post(self.url + '/api/embed', json={'model': self.embedding_model, 'input': ['warm-up'],
                                                       'keep_alive': self.settings.keep_alive}).raise_for_status()
            # Match the answer context allocation; otherwise the first chat reloads the runner.
            client.post(self.url + '/api/generate', json={'model': self.model, 'prompt': '', 'stream': False,
                                                        'options': {'num_ctx': self.settings.num_ctx},
                                                        'keep_alive': self.settings.keep_alive}).raise_for_status()

    def embed(self, texts):
        data = self.request('api/embed', {'model': self.embedding_model, 'input': texts, 'truncate': True,
                                          'keep_alive': self.settings.keep_alive}, model=self.embedding_model)
        try:
            return vectors(data['embeddings'], len(texts))
        except (KeyError, TypeError):
            raise HTTPException(502, INVALID_EMBEDDING) from None

    def complete(self, messages, max_tokens=None):
        """Plain-text chat completion. max_tokens caps this call below MENTOR_MAX_TOKENS (budgeted retries). Citations are inline [S#] markers validated by the server,
        which small local models produce far more reliably than a JSON envelope."""
        settings = self.settings
        limit = min(max_tokens or settings.max_tokens, settings.max_tokens)
        estimate = sum(len(m.get('content') or '') for m in messages) / 3 + limit
        if estimate > settings.num_ctx:
            # Ollama silently drops the start of an over-long prompt - the system prompt first.
            log.warning('Mentor prompt may exceed MENTOR_NUM_CTX=%d (estimated %d tokens); lower MENTOR_MAX_CONTEXT '
                        'or raise MENTOR_NUM_CTX', settings.num_ctx, estimate)
        payload = {'model': self.model, 'messages': messages, 'stream': False, 'keep_alive': settings.keep_alive,
                   'options': {'temperature': settings.temperature, 'num_predict': limit,
                               'num_ctx': settings.num_ctx}}
        data = self.request('api/chat', payload, model=self.model)
        usage = usage_record(data, self.model)
        if usage:
            log.info('mentor usage model=%s prompt=%d completion=%d load_ms=%d total_ms=%d', usage['model'],
                     usage['prompt_tokens'], usage['completion_tokens'], usage['load_ms'], usage['total_ms'])
            if usage['prompt_tokens'] + settings.max_tokens >= settings.num_ctx:
                log.warning('Mentor prompt filled the context window (%d tokens); Ollama may have truncated it',
                            usage['prompt_tokens'])
        try:
            if not data.get('done', True) or data.get('done_reason', 'stop') not in ('stop', 'length'):
                raise ValueError()
            text = data['message']['content']
            if not isinstance(text, str) or not text.strip():
                raise ValueError()
            return Completion(text=text, truncated=data.get('done_reason') == 'length', usage=usage)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise HTTPException(502, INVALID_ANSWER) from None


class LocalOpenAICompatibleProvider(_LocalServer):
    """A local server implementing the OpenAI chat-completions and embeddings APIs (LM Studio,
    llama.cpp server, vLLM, or Ollama's /v1). Optional MENTOR_API_KEY for servers that demand
    a placeholder token; it is sent only to the local server."""
    kind = 'openai_compatible'

    def __init__(self):
        super().__init__()
        if not os.getenv('MENTOR_BASE_URL'):
            raise HTTPException(503, NOT_CONFIGURED)
        self.url = base_url(os.environ['MENTOR_BASE_URL'])
        self.key = os.getenv('MENTOR_API_KEY') or None
        self.model = os.getenv('MENTOR_MODEL') or DEFAULT_MODEL
        self.embedding_model = os.getenv('MENTOR_EMBEDDING_MODEL') or DEFAULT_EMBEDDING_MODEL

    def _client(self, timeout=None):
        headers = {'Authorization': 'Bearer ' + self.key} if self.key else {}
        return httpx.Client(timeout=self.settings.timeout if timeout is None else timeout, follow_redirects=False,
                            headers=headers)

    def installed_models(self, timeout=3.0):
        with self._client(timeout) as client:
            response = client.get(self.url + '/models')
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return [row['id'] for row in response.json()['data']]

    def embed(self, texts):
        data = self.request('embeddings', {'model': self.embedding_model, 'input': texts}, model=self.embedding_model)
        try:
            rows = sorted(data['data'], key=lambda row: row['index'])
            if [r['index'] for r in rows] != list(range(len(texts))):
                raise ValueError()
            return vectors([r['embedding'] for r in rows], len(texts))
        except (KeyError, TypeError, ValueError):
            raise HTTPException(502, INVALID_EMBEDDING) from None

    def complete(self, messages, max_tokens=None):
        payload = {'model': self.model, 'messages': messages, 'temperature': self.settings.temperature,
                   'max_tokens': min(max_tokens or self.settings.max_tokens, self.settings.max_tokens)}
        data = self.request('chat/completions', payload, model=self.model)
        usage = usage_record(data, self.model)
        try:
            choice = data['choices'][0]
            reason = choice.get('finish_reason')
            message = choice['message']
            if message.get('refusal') or reason not in ('stop', 'length'):
                raise ValueError()
            text = message['content']
            if not isinstance(text, str) or not text.strip():
                raise ValueError()
            return Completion(text=text, truncated=reason == 'length', usage=usage)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            raise HTTPException(502, INVALID_ANSWER) from None


# ----------------------------------------------------------------------------- free cloud tier
# Production (Render Free) cannot run Ollama, so MENTOR_PROVIDER=cloud talks to the OpenAI-compatible
# endpoint of a provider that has a no-card FREE tier. Only these hosts are accepted; a paid-only API
# (OpenAI, Anthropic, OpenRouter, ...) is refused even with a key. The free tier stays free only while
# the provider account has NO billing method attached - see DEPLOYMENT_SETTINGS.md.
FREE_CLOUD_HOSTS = {
    'generativelanguage.googleapis.com',  # Google AI Studio (Gemini) .../v1beta/openai
    'api.groq.com',                       # Groq .../openai/v1 (chat only, no embeddings)
    'api.cloudflare.com',                 # Cloudflare Workers AI .../accounts/<id>/ai/v1
}
# What each free-tier vendor's own terms say about prompts (checked 2026-12-01; see DEPLOYMENT_SETTINGS.md section 7).
# Shown to students before they use the Mentor and used to enforce adults-only terms.
#   trains_on_content: the vendor may use free-tier prompts/answers to improve its products (incl. human review).
#   adults_only:       the vendor forbids use in apps likely to be accessed by people under 18.
CLOUD_PROCESSORS = {
    'generativelanguage.googleapis.com': {
        'name': 'Google (Gemini API, free tier)', 'location': 'Google data centres (country not fixed)',
        'trains_on_content': True, 'adults_only': True, 'terms_url': 'https://aistudio.google.com/docs/terms'},
    'api.groq.com': {
        'name': 'Groq', 'location': 'United States',
        'trains_on_content': False, 'adults_only': False,
        'terms_url': 'https://console.groq.com/docs/legal/services-agreement'},
    'api.cloudflare.com': {
        'name': 'Cloudflare Workers AI', 'location': "Cloudflare's global network",
        'trains_on_content': False, 'adults_only': False,
        'terms_url': 'https://developers.cloudflare.com/workers-ai/platform/data-usage/'},
}
ADULTS_ONLY_REFUSED = ('The AI Mentor on this site uses an AI service whose terms allow only adults (18 or older). '
                       'If you are 18 or older, set your age range in your profile to continue. Everything else in '
                       'Trialshopy works without the Mentor.')
CLOUD_NOT_CONFIGURED = ('The AI Mentor cloud configuration is incomplete. Administrator: set MENTOR_BASE_URL, MENTOR_API_KEY, '
                        'MENTOR_MODEL and MENTOR_EMBEDDING_MODEL (see DEPLOYMENT_SETTINGS.md).')
CLOUD_HOST_REFUSED = ('The AI Mentor only uses free-tier cloud AI (Google AI Studio, Groq or Cloudflare Workers AI). '
                      'Administrator: point MENTOR_BASE_URL at one of them; paid AI APIs are not supported.')
CLOUD_RATE_LIMITED = ('The AI Mentor has reached its free usage limit for the moment. Please try again in a minute.')
CLOUD_MODEL_MISSING = ('The AI Mentor model "{model}" is not available from the cloud provider. Administrator: check '
                       'MENTOR_MODEL / MENTOR_EMBEDDING_MODEL.')
CLOUD_UNREACHABLE = 'The AI Mentor service could not be reached. Please try again shortly.'
CLOUD_FAILED = 'The AI Mentor service returned an error. Please try again.'
CLOUD_TIMED_OUT = 'The AI Mentor did not answer within {seconds:g} seconds. Please try again.'
_CLOUD_SLOTS = threading.BoundedSemaphore(4)


def cloud_url(value):
    """Normalized HTTPS URL of an allow-listed free-tier provider."""
    try:
        url = httpx.URL((value or '').strip())
    except (httpx.InvalidURL, TypeError, AttributeError):
        raise HTTPException(503, INVALID_CONFIGURATION) from None
    if url.userinfo or url.query or url.fragment or not url.host or url.scheme != 'https':
        raise HTTPException(503, INVALID_CONFIGURATION)
    if url.host not in FREE_CLOUD_HOSTS:
        raise HTTPException(503, CLOUD_HOST_REFUSED)
    return str(url).rstrip('/')


def _secret(name):
    """Env value with stray whitespace/quotes removed (a pasted newline breaks Authorization)."""
    return (os.getenv(name) or '').strip().strip('"\'').strip()


class _Endpoint:
    def __init__(self, url, key, model):
        self.url, self.key, self.model = url, key, model


class CloudProvider(LocalOpenAICompatibleProvider):
    """Free-tier hosted model through the OpenAI-compatible API, with an optional chat fallback
    (MENTOR_FALLBACK_*) used when the primary is rate-limited or down. Embeddings may come from a
    different free provider (MENTOR_EMBEDDING_BASE_URL / MENTOR_EMBEDDING_API_KEY), because Groq has
    none. There is no fallback for embeddings: the knowledge index is tied to one embedding model."""
    kind = 'cloud'

    def __init__(self):
        _LocalServer.__init__(self)
        url, key = _secret('MENTOR_BASE_URL'), _secret('MENTOR_API_KEY')
        model, embedding_model = _secret('MENTOR_MODEL'), _secret('MENTOR_EMBEDDING_MODEL')
        if not (url and key and model and embedding_model):
            raise HTTPException(503, CLOUD_NOT_CONFIGURED)
        self.chat = _Endpoint(cloud_url(url), key, model)
        self.embedding = _Endpoint(cloud_url(_secret('MENTOR_EMBEDDING_BASE_URL') or url),
                                   _secret('MENTOR_EMBEDDING_API_KEY') or key, embedding_model)
        dimensions = _secret('MENTOR_EMBEDDING_DIMENSIONS')
        try:
            self.dimensions = int(dimensions) if dimensions else None
        except ValueError:
            raise HTTPException(503, INVALID_CONFIGURATION) from None
        self.reasoning_effort = _secret('MENTOR_REASONING_EFFORT') or None
        # Hybrid "thinking" models (e.g. Cloudflare @cf/google/gemma-4-26b-a4b-it) reason by default: the hidden
        # reasoning eats max_tokens (empty answer, finish=length) and multiplies free-quota use. Cloudflare ignores
        # reasoning_effort for these models; only chat_template_kwargs.enable_thinking=false turns it off.
        thinking = _secret('MENTOR_THINKING').lower()
        if thinking not in ('', 'default', 'disabled'):
            raise HTTPException(503, INVALID_CONFIGURATION)
        self.disable_thinking = thinking == 'disabled'
        fb_url, fb_key, fb_model = (_secret('MENTOR_FALLBACK_BASE_URL'), _secret('MENTOR_FALLBACK_API_KEY'),
                                    _secret('MENTOR_FALLBACK_MODEL'))
        self.fallback = _Endpoint(cloud_url(fb_url), fb_key, fb_model) if fb_url and fb_key and fb_model else None
        self.url, self.key, self.model, self.embedding_model = self.chat.url, key, model, embedding_model
        self._active = self.chat

    def processors(self):
        """Vendors that receive student prompts (chat, fallback) or text to embed, with their data terms."""
        found = {}
        for role, endpoint in (('answers', self.chat), ('search index', self.embedding), ('backup answers', self.fallback)):
            if endpoint is None:
                continue
            host = httpx.URL(endpoint.url).host
            entry = found.setdefault(host, {**CLOUD_PROCESSORS[host], 'host': host, 'roles': []})
            entry['roles'].append(role)
        return list(found.values())

    @property
    def adults_only(self):
        return any(p['adults_only'] for p in self.processors())

    def _client(self, timeout=None):
        return httpx.Client(timeout=self.remaining() if timeout is None else timeout, follow_redirects=False,
                            trust_env=False, headers={'Authorization': 'Bearer ' + self._active.key})

    def request(self, path, payload, model=None):
        """Same retry/budget handling as the local transport, but with cloud wording, a wider
        concurrency limit and 429 reported as "free limit reached" instead of a generic failure."""
        endpoint = self._active
        attempts = self.settings.max_retries + 1
        for attempt in range(attempts):
            last = attempt == attempts - 1
            watch = host_clock.Stopwatch()
            try:
                if not _CLOUD_SLOTS.acquire(timeout=min(10.0, self.remaining())):
                    raise HTTPException(503, CLOUD_RATE_LIMITED, headers={'Retry-After': '10'})
                try:
                    with self._client() as client:
                        response = client.post(endpoint.url + '/' + path, json=payload)
                finally:
                    _CLOUD_SLOTS.release()
                if response.status_code == 404 and model:
                    raise HTTPException(503, CLOUD_MODEL_MISSING.format(model=model))
                if response.status_code == 429 or response.status_code >= 500:
                    if not last:
                        log.warning('Cloud model endpoint returned %s; retrying', response.status_code)
                        time.sleep(min(1.0 * 2 ** attempt, max(0.0, self.remaining() - 1)))
                        continue
                    if response.status_code == 429:
                        raise HTTPException(503, CLOUD_RATE_LIMITED, headers={'Retry-After': '60'})
                    raise HTTPException(502, CLOUD_FAILED)
                # Gemini answers an invalid key with 400 "API key not valid", not 401.
                if response.status_code in (401, 403) or (response.status_code == 400 and
                                                          b'api key' in response.content.lower()):
                    log.error('Cloud model endpoint rejected the API key (HTTP %s) for host %s',
                              response.status_code, httpx.URL(endpoint.url).host)
                    raise HTTPException(503, INVALID_CONFIGURATION)
                if response.status_code >= 400:
                    log.error('Cloud model endpoint returned HTTP %s for %s', response.status_code, path)
                response.raise_for_status()
                return response.json()
            except httpx.TimeoutException:
                raise HTTPException(504, CLOUD_TIMED_OUT.format(seconds=self.settings.timeout)) from None
            except (httpx.ConnectError, httpx.RemoteProtocolError):
                if not last:
                    time.sleep(0.5)
                    continue
                raise HTTPException(502, CLOUD_UNREACHABLE) from None
            except (httpx.HTTPError, ValueError):
                raise HTTPException(502, CLOUD_FAILED) from None
            finally:
                log.info('mentor transport host=%s endpoint=%s attempt=%d elapsed_ms=%d',
                         httpx.URL(endpoint.url).host, path, attempt + 1, round(watch.wall() * 1000))

    def installed_models(self, timeout=3.0):
        return None  # listing models costs quota on some providers; the first real call reports problems

    def health(self, timeout=3.0):
        return {'state': 'ok'}

    def embed(self, texts):
        self._active = self.embedding
        payload = {'model': self.embedding.model, 'input': texts}
        if self.dimensions:
            payload['dimensions'] = self.dimensions
        try:
            data = self.request('embeddings', payload, model=self.embedding.model)
        finally:
            self._active = self.chat
        try:
            rows = sorted(data['data'], key=lambda row: row['index'])
            if [r['index'] for r in rows] != list(range(len(texts))):
                raise ValueError()
            return vectors([r['embedding'] for r in rows], len(texts))
        except (KeyError, TypeError, ValueError):
            raise HTTPException(502, INVALID_EMBEDDING) from None

    def _complete_on(self, endpoint, messages, max_tokens):
        self._active = endpoint
        payload = {'model': endpoint.model, 'messages': messages, 'temperature': self.settings.temperature,
                   'max_tokens': min(max_tokens or self.settings.max_tokens, self.settings.max_tokens)}
        if self.reasoning_effort and endpoint is self.chat:
            payload['reasoning_effort'] = self.reasoning_effort
        if self.disable_thinking and endpoint is self.chat:
            payload['chat_template_kwargs'] = {'enable_thinking': False}
        try:
            data = self.request('chat/completions', payload, model=endpoint.model)
        finally:
            self._active = self.chat
        usage = usage_record(data, endpoint.model)
        try:
            choice = data['choices'][0]
            reason = choice.get('finish_reason')
            message = choice['message']
            if message.get('refusal') or reason not in ('stop', 'length'):
                raise ValueError()
            text = message['content']
            if not isinstance(text, str) or not text.strip():
                raise ValueError()
            return Completion(text=text, truncated=reason == 'length', usage=usage)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            raise HTTPException(502, INVALID_ANSWER) from None

    def complete(self, messages, max_tokens=None):
        try:
            return self._complete_on(self.chat, messages, max_tokens)
        except HTTPException as error:
            if self.fallback is None or error.status_code not in (502, 503) or error.detail == INVALID_CONFIGURATION:
                raise
            log.warning('Primary cloud model unavailable (%s); using the fallback model', error.status_code)
            return self._complete_on(self.fallback, messages, max_tokens)


# Provider names that would send data to a paid or hosted API. They are refused by name so an
# old .env fails loudly instead of silently disabling the Mentor. Free-tier hosts are reached only
# through MENTOR_PROVIDER=cloud and its host allow-list.
PAID_PROVIDERS = {'openai', 'azure', 'azure_openai', 'anthropic', 'gemini', 'google', 'groq', 'openrouter',
                  'together', 'mistral', 'cohere'}


def get_provider() -> Provider:
    name = (os.getenv('MENTOR_PROVIDER') or '').strip().lower()
    if name == 'ollama':
        return OllamaProvider()
    if name == 'cloud':
        return CloudProvider()
    if name in PAID_PROVIDERS:
        raise HTTPException(503, PAID_PROVIDER_REFUSED)
    if name:
        raise HTTPException(503, INVALID_CONFIGURATION)
    raise HTTPException(503, NOT_CONFIGURED)


def data_processing(provider):
    """Where Mentor prompts go, for the in-product disclosure. Never includes secrets or URLs with keys."""
    if provider is None:
        return {'mode': 'none', 'processors': [], 'trains_on_content': False, 'adults_only': False}
    if getattr(provider, 'kind', None) != 'cloud':
        return {'mode': 'local', 'processors': [], 'trains_on_content': False, 'adults_only': False}
    processors = [{k: p[k] for k in ('name', 'location', 'trains_on_content', 'adults_only', 'terms_url', 'roles')}
                  for p in provider.processors()]
    return {'mode': 'cloud', 'processors': processors,
            'trains_on_content': any(p['trains_on_content'] for p in processors),
            'adults_only': any(p['adults_only'] for p in processors)}


def configuration_status():
    """Validate the configuration locally, without contacting any server."""
    try:
        provider = get_provider()
        return provider, None
    except HTTPException as error:
        return None, error.detail
