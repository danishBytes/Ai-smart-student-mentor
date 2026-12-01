"""Small injectable provider boundary. No provider is enabled by default.

MENTOR_PROVIDER=openai             OpenAI (MENTOR_API_KEY required)
MENTOR_PROVIDER=openai_compatible  Any OpenAI-compatible server (MENTOR_BASE_URL required,
                                   MENTOR_API_KEY optional for local servers)
Both need MENTOR_MODEL and MENTOR_EMBEDDING_MODEL. Optional MENTOR_EMBEDDING_BASE_URL and
MENTOR_EMBEDDING_API_KEY send embeddings to a separate OpenAI-compatible endpoint.
"""
import math
import os
from typing import Protocol
import httpx
from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError
from app.schemas.mentor import ProviderAnswer


class Settings(BaseModel):
    top_k: int = Field(default=5, ge=1, le=20)
    max_context: int = Field(default=16000, ge=2000, le=40000)
    min_similarity: float = Field(default=0.4, ge=0, le=1)
    timeout: float = Field(default=20, ge=1, le=60)
    requests_per_minute: int = Field(default=10, ge=1, le=60)
    max_chunks: int = Field(default=10000, ge=1, le=50000)

    @classmethod
    def environment(cls):
        try:
            return cls(**{k: os.environ['MENTOR_' + k.upper()] for k in cls.model_fields
                          if 'MENTOR_' + k.upper() in os.environ})
        except ValidationError:
            raise HTTPException(503, 'Mentor configuration is invalid') from None


class Provider(Protocol):
    embedding_model: str
    def embed(self, texts: list[str]) -> list[list[float]]: ...
    def answer(self, messages: list[dict]) -> ProviderAnswer: ...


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
        raise HTTPException(502, 'Invalid embedding response') from None


OPENAI_URL = 'https://api.openai.com/v1'
LOCAL_HOSTS = {'localhost', '127.0.0.1', '::1', 'host.docker.internal'}


def base_url(value):
    """Return a normalized API base URL. Plain HTTP is accepted only for local model servers."""
    try:
        url = httpx.URL(value.strip())
    except (httpx.InvalidURL, TypeError, AttributeError):
        raise HTTPException(503, 'Mentor configuration is invalid') from None
    if url.userinfo or url.query or url.fragment or not url.host or url.scheme not in ('https', 'http') \
            or (url.scheme == 'http' and url.host not in LOCAL_HOSTS):
        raise HTTPException(503, 'Mentor configuration is invalid')
    return str(url).rstrip('/')


class OpenAIProvider:
    """OpenAI, or any server implementing the OpenAI chat-completions and embeddings APIs
    (for example Ollama, LM Studio, vLLM, Groq, OpenRouter or Together).

    Embeddings may come from a different endpoint than chat, because several chat
    providers do not offer an embeddings API.
    """
    def __init__(self, compatible=False):
        self.compatible = compatible
        self.model = os.getenv('MENTOR_MODEL')
        self.embedding_model = os.getenv('MENTOR_EMBEDDING_MODEL', '')
        self.settings = Settings.environment()
        if compatible:
            if not os.getenv('MENTOR_BASE_URL'):
                raise HTTPException(503, 'Mentor provider is not configured')
            self.url = base_url(os.environ['MENTOR_BASE_URL'])
            # Local servers such as Ollama do not require a key.
            self.key = os.getenv('MENTOR_API_KEY') or None
        else:
            self.url = OPENAI_URL
            self.key = os.getenv('MENTOR_API_KEY')
            if not self.key:
                raise HTTPException(503, 'Mentor provider is not configured')
        self.embedding_url = base_url(os.environ['MENTOR_EMBEDDING_BASE_URL']) \
            if os.getenv('MENTOR_EMBEDDING_BASE_URL') else self.url
        self.embedding_key = os.getenv('MENTOR_EMBEDDING_API_KEY') or (
            self.key if self.embedding_url == self.url else None)
        if not all((self.model, self.embedding_model)):
            raise HTTPException(503, 'Mentor provider is not configured')

    def request(self, path, payload, url=None, key=None):
        if url is None:
            url, key = self.url, self.key
        headers = {'Authorization': 'Bearer ' + key} if key else {}
        try:
            with httpx.Client(timeout=self.settings.timeout, follow_redirects=False) as client:
                response = client.post((url or self.url) + '/' + path, headers=headers, json=payload)
                response.raise_for_status()
                return response.json()
        except httpx.TimeoutException:
            raise HTTPException(504, 'Mentor provider timed out') from None
        except (httpx.HTTPError, ValueError):
            raise HTTPException(502, 'Mentor provider unavailable') from None

    def embed(self, texts):
        data = self.request('embeddings', {'model': self.embedding_model, 'input': texts},
                            self.embedding_url, self.embedding_key)
        try:
            rows = sorted(data['data'], key=lambda row: row['index'])
            if [r['index'] for r in rows] != list(range(len(texts))):
                raise ValueError()
            return vectors([r['embedding'] for r in rows], len(texts))
        except (KeyError, TypeError, ValueError):
            raise HTTPException(502, 'Invalid embedding response') from None

    def answer(self, messages):
        payload = {'model': self.model, 'messages': messages, 'response_format': {'type': 'json_object'}}
        # OpenAI-only fields are omitted for compatible servers, which commonly reject them.
        payload.update({'max_tokens': 2000} if self.compatible else {'max_completion_tokens': 2000, 'store': False})
        data = self.request('chat/completions', payload)
        try:
            choice = data['choices'][0]
            if choice.get('finish_reason') != 'stop' or choice['message'].get('refusal'):
                raise ValueError()
            return ProviderAnswer.model_validate_json(choice['message']['content'])
        except (KeyError, IndexError, TypeError, ValueError):
            raise HTTPException(502, 'Invalid mentor response') from None


def get_provider() -> Provider:
    name = os.getenv('MENTOR_PROVIDER')
    if name == 'openai':
        return OpenAIProvider()
    if name == 'openai_compatible':
        return OpenAIProvider(compatible=True)
    raise HTTPException(503, 'Mentor provider is not configured')


def configuration_status():
    """Validate locally without making paid calls or returning configuration values."""
    try:
        provider = get_provider()
        return provider, None
    except HTTPException as error:
        return None, error.detail
