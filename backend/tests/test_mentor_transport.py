"""HTTP contract of the local model providers (Ollama native and local OpenAI-compatible servers)
and the zero-cost policy: only servers on this machine, no API keys, no paid fallback."""
import json
import httpx
import pytest
from fastapi import HTTPException
from app.services import mentor_provider as module

MENTOR_KEYS = ('MENTOR_PROVIDER', 'MENTOR_BASE_URL', 'MENTOR_MODEL', 'MENTOR_EMBEDDING_MODEL', 'MENTOR_API_KEY',
               'MENTOR_EMBEDDING_BASE_URL', 'MENTOR_EMBEDDING_API_KEY', 'MENTOR_TIMEOUT', 'MENTOR_NUM_CTX',
               'MENTOR_KEEP_ALIVE', 'MENTOR_MAX_TOKENS', 'MENTOR_MAX_RETRIES', 'MENTOR_FALLBACK_BASE_URL',
               'MENTOR_FALLBACK_API_KEY', 'MENTOR_FALLBACK_MODEL', 'MENTOR_EMBEDDING_DIMENSIONS',
               'MENTOR_REASONING_EFFORT', 'MENTOR_THINKING')


def mock_http(monkeypatch):
    calls, responses = [], []
    original = httpx.Client

    def handle(request):
        calls.append(request)
        status, body = responses.pop(0)
        if isinstance(body, Exception):
            raise body
        return httpx.Response(status, json=body)
    monkeypatch.setattr(module.httpx, 'Client', lambda **kwargs: original(
        **kwargs, transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(module.time, 'sleep', lambda seconds: None)
    return calls, responses


@pytest.fixture
def ollama(monkeypatch):
    for key in MENTOR_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv('MENTOR_PROVIDER', 'ollama')
    calls, responses = mock_http(monkeypatch)
    yield module.get_provider(), calls, responses
    # Zero-cost policy: nothing in these tests may ever leave this machine.
    assert all(call.url.host in module.LOCAL_HOSTS for call in calls)


def chat(content='A sourced answer [S1]', **overrides):
    return {'model': 'qwen2.5:3b', 'message': {'role': 'assistant', 'content': content}, 'done': True,
            'done_reason': 'stop', 'prompt_eval_count': 120, 'eval_count': 40, 'load_duration': 1_000_000,
            'total_duration': 50_000_000, **overrides}


def test_defaults_need_no_key_or_url_and_use_the_native_api(ollama):
    provider, calls, responses = ollama
    assert (provider.url, provider.model, provider.embedding_model) == (
        'http://localhost:11434', 'qwen2.5:3b', 'nomic-embed-text')
    responses.extend([(200, {'embeddings': [[1., 0.], [0., 1.]]}), (200, chat())])
    assert provider.embed(['first', 'second']) == [[1., 0.], [0., 1.]]
    result = provider.complete([{'role': 'user', 'content': 'Explain'}])
    assert result.text == 'A sourced answer [S1]' and not result.truncated
    assert result.usage == {'model': 'qwen2.5:3b', 'prompt_tokens': 120, 'completion_tokens': 40,
                            'load_ms': 1, 'total_ms': 50}
    assert str(calls[0].url) == 'http://localhost:11434/api/embed'
    embed = json.loads(calls[0].content)
    assert embed == {'model': 'nomic-embed-text', 'input': ['first', 'second'], 'truncate': True, 'keep_alive': '30m'}
    assert str(calls[1].url) == 'http://localhost:11434/api/chat'
    payload = json.loads(calls[1].content)
    assert payload['stream'] is False and payload['keep_alive'] == '30m'
    # The context window is set per request, so long RAG prompts are not cut to the server default.
    assert payload['options'] == {'temperature': 0.3, 'num_predict': 900, 'num_ctx': 8192}
    assert all('authorization' not in call.headers for call in calls)


def test_model_selection_is_configurable(ollama, monkeypatch):
    monkeypatch.setenv('MENTOR_MODEL', 'qwen3:4b-instruct-2507-q4_K_M')
    monkeypatch.setenv('MENTOR_BASE_URL', 'http://127.0.0.1:11434/v1/')  # the OpenAI-style address also works
    monkeypatch.setenv('MENTOR_NUM_CTX', '6144')
    provider, calls, responses = module.get_provider(), ollama[1], ollama[2]
    responses.append((200, chat()))
    provider.complete([])
    assert str(calls[0].url) == 'http://127.0.0.1:11434/api/chat'
    payload = json.loads(calls[0].content)
    assert payload['model'] == 'qwen3:4b-instruct-2507-q4_K_M' and payload['options']['num_ctx'] == 6144


@pytest.mark.parametrize('body', [None, {}, chat(content='   '), chat(content=None), chat(done=False),
                                  chat(done_reason='load'), {'message': 'text'}])
def test_rejects_incomplete_and_malformed_answers(ollama, body):
    provider, _, responses = ollama
    responses.append((200, body))
    with pytest.raises(HTTPException) as error:
        provider.complete([])
    assert error.value.status_code == 502


def test_length_limited_answer_is_returned_as_truncated(ollama):
    provider, _, responses = ollama
    responses.append((200, chat(done_reason='length')))
    assert provider.complete([]).truncated


def test_transient_failures_are_retried_once(ollama):
    provider, calls, responses = ollama
    responses.extend([(503, {}), (200, chat())])
    assert provider.complete([]).text == 'A sourced answer [S1]'
    assert len(calls) == 2


def test_client_errors_are_not_retried(ollama):
    provider, calls, responses = ollama
    responses.append((400, {}))
    with pytest.raises(HTTPException):
        provider.complete([])
    assert len(calls) == 1


def test_missing_model_names_the_pull_command(ollama):
    provider, _, responses = ollama
    responses.append((404, {'error': "model 'qwen2.5:3b' not found"}))
    with pytest.raises(HTTPException) as error:
        provider.complete([])
    assert error.value.status_code == 503 and 'ollama pull qwen2.5:3b' in error.value.detail


def test_offline_ollama_gives_recovery_steps(ollama):
    provider, calls, responses = ollama
    responses.extend([(0, httpx.ConnectError('private detail'))] * 2)
    with pytest.raises(HTTPException) as error:
        provider.embed(['x'])
    assert error.value.status_code == 502 and len(calls) == 2
    assert 'Ollama' in error.value.detail and 'ollama serve' in error.value.detail
    assert 'private detail' not in error.value.detail


def test_timeout_explains_model_loading(ollama):
    provider, calls, responses = ollama
    responses.append((0, httpx.ReadTimeout('private detail')))
    with pytest.raises(HTTPException) as error:
        provider.complete([])
    assert error.value.status_code == 504 and len(calls) == 1
    assert '60 seconds' in error.value.detail and 'MENTOR_TIMEOUT' in error.value.detail


@pytest.mark.parametrize('status', [401, 429, 500, 503])
def test_errors_do_not_expose_upstream_bodies(ollama, status):
    provider, _, responses = ollama
    responses.extend([(status, {'error': 'private upstream detail'})] * 2)
    with pytest.raises(HTTPException) as error:
        provider.embed(['public test'])
    assert error.value.status_code == 502 and 'private upstream' not in error.value.detail


@pytest.mark.parametrize('tags,state', [
    ({'models': [{'name': 'qwen2.5:3b'}, {'name': 'nomic-embed-text:latest'}]}, 'ok'),
    ({'models': [{'name': 'qwen2.5:3b'}]}, 'model_missing'),
    (httpx.ConnectError('down'), 'unreachable'),
    ({'unexpected': True}, 'error'),
])
def test_health_check(ollama, tags, state):
    provider, calls, responses = ollama
    responses.append((200, tags))
    health = provider.health()
    assert health['state'] == state and str(calls[0].url) == 'http://localhost:11434/api/tags'
    if state == 'model_missing':
        assert health['missing'] == ['nomic-embed-text'] and 'ollama pull nomic-embed-text' in health['message']
    if state == 'unreachable':
        assert 'Ollama' in health['message']


def test_status_reports_engine_health_and_wrong_model_documents(client, auth_headers, admin_auth_headers, ollama,
                                                                 db_session, monkeypatch):
    from app.models.mentor import KnowledgeDocument
    _, calls, responses = ollama
    db_session.add(KnowledgeDocument(title='Old model', origin='test', content='Public test', document_type='text',
                                    is_active=True, embedding_model='old-model'))
    db_session.commit()
    responses.append((200, {'models': [{'name': 'qwen2.5:3b'}, {'name': 'nomic-embed-text:latest'}]}))
    status = client.get('/api/v1/mentor/status', headers=auth_headers).json()
    assert status['configured'] and status['ready'] and status['engine'] == 'ok' and status['active_documents'] == 1
    assert status['provider'] == 'ollama' and status['model'] == 'qwen2.5:3b'
    # Documents are optional; documents embedded with another model are not indexed.
    assert status['indexed_documents'] == 0 and 'no knowledge documents are indexed' in status['message']
    responses.append((0, httpx.ConnectError('down')))
    status = client.get('/api/v1/mentor/status', headers=auth_headers).json()
    assert not status['ready'] and status['engine'] == 'unreachable' and 'start Ollama' in status['message']
    assert client.get('/api/v1/mentor/admin/status', headers=auth_headers).status_code == 403
    responses.append((200, {'models': []}))
    assert client.get('/api/v1/mentor/admin/status', headers=admin_auth_headers).json()['engine'] == 'model_missing'
    monkeypatch.setenv('MENTOR_TIMEOUT', 'invalid')
    status = client.get('/api/v1/mentor/status', headers=auth_headers).json()
    assert not status['configured'] and 'configuration is invalid' in status['message']
    # Three health checks plus one residency probe (GET /api/ps) after the healthy check (cold-start state).
    assert len(calls) == 4 and calls[1].method == 'GET' and calls[1].url.path == '/api/ps'


# --------------------------------------------------------------------------- local OpenAI-compatible
@pytest.fixture
def compatible(monkeypatch):
    for key in MENTOR_KEYS:
        monkeypatch.delenv(key, raising=False)
    for key, value in {'MENTOR_PROVIDER': 'openai_compatible', 'MENTOR_BASE_URL': 'http://localhost:1234/v1/',
                       'MENTOR_MODEL': 'local-chat', 'MENTOR_EMBEDDING_MODEL': 'local-embed'}.items():
        monkeypatch.setenv(key, value)
    return mock_http(monkeypatch)


def completion(**overrides):
    return {'choices': [{'finish_reason': 'stop', 'message': {'content': 'A sourced answer [S1]'}, **overrides}]}


def test_compatible_local_server_without_key(compatible):
    calls, responses = compatible
    responses.extend([(200, {'data': [{'index': 1, 'embedding': [0., 1.]}, {'index': 0, 'embedding': [1., 0.]}]}),
                      (200, completion())])
    provider = module.LocalOpenAICompatibleProvider()
    assert provider.embed(['a', 'b']) == [[1., 0.], [0., 1.]]
    assert provider.complete([{'role': 'user', 'content': 'Explain'}]).text == 'A sourced answer [S1]'
    assert str(calls[0].url) == 'http://localhost:1234/v1/embeddings' and 'authorization' not in calls[0].headers
    payload = json.loads(calls[1].content)
    assert str(calls[1].url) == 'http://localhost:1234/v1/chat/completions'
    assert payload == {'model': 'local-chat', 'messages': [{'role': 'user', 'content': 'Explain'}],
                       'temperature': 0.3, 'max_tokens': 900}


@pytest.mark.parametrize('body', [None, {}, {'choices': []}, completion(finish_reason='content_filter'),
                                  completion(message={'content': 'text', 'refusal': 'refused'}),
                                  completion(message={'content': None})])
def test_compatible_rejects_malformed_answers(compatible, body):
    _, responses = compatible
    responses.append((200, body))
    with pytest.raises(HTTPException) as error:
        module.LocalOpenAICompatibleProvider().complete([])
    assert error.value.status_code == 502


# --------------------------------------------------------------------------- zero-cost policy
@pytest.mark.parametrize('url', ['https://api.openai.com/v1', 'https://api.groq.com/openai/v1',
                                 'https://openrouter.ai/api/v1', 'http://remote.example.com/v1',
                                 'http://192.168.1.20:11434'])
@pytest.mark.parametrize('name', ['ollama', 'openai_compatible'])
def test_remote_model_servers_are_refused(monkeypatch, url, name):
    monkeypatch.setenv('MENTOR_PROVIDER', name)
    monkeypatch.setenv('MENTOR_BASE_URL', url)
    with pytest.raises(HTTPException) as error:
        (module.OllamaProvider if name == 'ollama' else module.LocalOpenAICompatibleProvider)()
    assert 'only connects to a model server on this computer' in error.value.detail


@pytest.mark.parametrize('name', ['openai', 'OpenAI', 'groq', 'anthropic', 'gemini', 'openrouter'])
def test_paid_providers_are_refused_even_with_a_key(monkeypatch, name):
    monkeypatch.setenv('MENTOR_PROVIDER', name)
    monkeypatch.setenv('MENTOR_API_KEY', 'sk-test')
    provider, error = module.configuration_status()
    assert provider is None and 'only runs on free models' in error


@pytest.mark.parametrize('value', [None, '', '  '])
def test_unset_provider_switches_the_mentor_off_with_instructions(monkeypatch, value):
    if value is None:
        monkeypatch.delenv('MENTOR_PROVIDER', raising=False)
    else:
        monkeypatch.setenv('MENTOR_PROVIDER', value)
    provider, error = module.configuration_status()
    assert provider is None and 'MENTOR_PROVIDER=ollama' in error


@pytest.mark.parametrize('url', ['', 'ftp://localhost/v1', 'http://user:pass@localhost/v1', 'not a url',
                                 'http://localhost:1234/v1?key=1'])
def test_compatible_rejects_missing_or_malformed_urls(compatible, monkeypatch, url):
    monkeypatch.setenv('MENTOR_BASE_URL', url)
    provider, error = module.configuration_status()
    assert provider is None and error in (module.NOT_CONFIGURED, module.INVALID_CONFIGURATION)


def test_no_openai_key_is_read_anywhere(monkeypatch):
    """Normal operation never needs OPENAI_API_KEY or MENTOR_API_KEY."""
    for key in MENTOR_KEYS + ('OPENAI_API_KEY',):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv('MENTOR_PROVIDER', 'ollama')
    provider, error = module.configuration_status()
    assert error is None and isinstance(provider, module.OllamaProvider)


def test_alternative_local_provider_cannot_be_selected(compatible):
    calls, _ = compatible
    provider, error = module.configuration_status()
    assert provider is None and error == module.INVALID_CONFIGURATION
    assert calls == []
