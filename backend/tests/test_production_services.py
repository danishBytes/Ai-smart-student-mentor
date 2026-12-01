"""Hosted-deployment integrations: free-tier cloud Mentor provider, Brevo SMTP hardening and Supabase
Storage for academic documents. All HTTP/SMTP is mocked; nothing leaves this machine."""
import json
import smtplib
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi import HTTPException

from app.services import email_service, learner_service
from app.services import mentor_provider as module
from tests.test_mentor_transport import MENTOR_KEYS, mock_http

GEMINI = 'https://generativelanguage.googleapis.com/v1beta/openai'
GROQ = 'https://api.groq.com/openai/v1'


def completion(text='A sourced answer [S1]', reason='stop'):
    return {'choices': [{'finish_reason': reason, 'message': {'content': text}}],
            'usage': {'prompt_tokens': 10, 'completion_tokens': 5}}


@pytest.fixture
def cloud(monkeypatch):
    for key in MENTOR_KEYS:
        monkeypatch.delenv(key, raising=False)
    for key, value in {'MENTOR_PROVIDER': 'cloud', 'MENTOR_BASE_URL': GEMINI + '/', 'MENTOR_API_KEY': ' key-1\n',
                       'MENTOR_MODEL': 'gemini-2.5-flash-lite', 'MENTOR_EMBEDDING_MODEL': 'gemini-embedding-001'}.items():
        monkeypatch.setenv(key, value)
    calls, responses = mock_http(monkeypatch)
    yield calls, responses
    assert all(call.url.host in module.FREE_CLOUD_HOSTS for call in calls)


def with_groq_fallback(monkeypatch):
    monkeypatch.setenv('MENTOR_FALLBACK_BASE_URL', GROQ)
    monkeypatch.setenv('MENTOR_FALLBACK_API_KEY', 'key-2')
    monkeypatch.setenv('MENTOR_FALLBACK_MODEL', 'openai/gpt-oss-20b')


# ------------------------------------------------------------------------------ cloud Mentor
def test_cloud_provider_uses_openai_compatible_endpoints_with_a_clean_key(cloud):
    calls, responses = cloud
    responses.extend([(200, {'data': [{'index': 0, 'embedding': [1., 0.]}]}), (200, completion())])
    provider = module.get_provider()
    assert provider.kind == 'cloud' and provider.health() == {'state': 'ok'}
    assert provider.embed(['q']) == [[1., 0.]]
    assert provider.complete([{'role': 'user', 'content': 'Explain'}]).text == 'A sourced answer [S1]'
    assert str(calls[0].url) == GEMINI + '/embeddings' and str(calls[1].url) == GEMINI + '/chat/completions'
    assert calls[0].headers['authorization'] == 'Bearer key-1'
    assert json.loads(calls[1].content)['model'] == 'gemini-2.5-flash-lite'


def test_cloud_rate_limit_falls_back_to_second_free_provider(cloud, monkeypatch):
    calls, responses = cloud
    with_groq_fallback(monkeypatch)
    responses.extend([(429, {}), (429, {}), (200, completion('fallback answer'))])
    assert module.get_provider().complete([{'role': 'user', 'content': 'hi'}]).text == 'fallback answer'
    assert calls[-1].url.host == 'api.groq.com' and calls[-1].headers['authorization'] == 'Bearer key-2'
    assert json.loads(calls[-1].content)['model'] == 'openai/gpt-oss-20b'


def test_thinking_disabled_only_on_primary_chat_not_fallback_or_embeddings(cloud, monkeypatch):
    calls, responses = cloud
    with_groq_fallback(monkeypatch)
    monkeypatch.setenv('MENTOR_THINKING', 'Disabled')
    responses.extend([(200, {'data': [{'index': 0, 'embedding': [1., 0.]}]}), (200, completion()),
                      (429, {}), (429, {}), (200, completion('fallback answer'))])
    provider = module.get_provider()
    provider.embed(['q'])
    provider.complete([{'role': 'user', 'content': 'hi'}])
    provider.complete([{'role': 'user', 'content': 'hi'}])
    bodies = [json.loads(call.content) for call in calls]
    assert 'chat_template_kwargs' not in bodies[0]
    assert bodies[1]['chat_template_kwargs'] == {'enable_thinking': False}
    assert calls[-1].url.host == 'api.groq.com' and 'chat_template_kwargs' not in bodies[-1]


def test_thinking_default_sends_nothing_and_bad_value_is_refused(cloud, monkeypatch):
    calls, responses = cloud
    responses.append((200, completion()))
    module.get_provider().complete([{'role': 'user', 'content': 'hi'}])
    assert 'chat_template_kwargs' not in json.loads(calls[0].content)
    monkeypatch.setenv('MENTOR_THINKING', 'off')
    provider, error = module.configuration_status()
    assert provider is None and error == module.INVALID_CONFIGURATION


def test_cloud_rate_limit_without_fallback_is_a_clear_503(cloud):
    _, responses = cloud
    responses.extend([(429, {}), (429, {})])
    with pytest.raises(HTTPException) as error:
        module.get_provider().complete([])
    assert error.value.status_code == 503 and 'free usage limit' in error.value.detail


def test_cloud_bad_key_is_reported_as_configuration_not_retried_on_fallback(cloud, monkeypatch):
    calls, responses = cloud
    with_groq_fallback(monkeypatch)
    responses.append((401, {}))
    with pytest.raises(HTTPException) as error:
        module.get_provider().complete([])
    assert error.value.detail == module.INVALID_CONFIGURATION and len(calls) == 1


def test_gemini_invalid_key_400_is_a_configuration_error(cloud):
    _, responses = cloud
    responses.append((400, [{'error': {'code': 400, 'message': 'API key not valid. Please pass a valid API key.'}}]))
    with pytest.raises(HTTPException) as error:
        module.get_provider().embed(['q'])
    assert error.value.detail == module.INVALID_CONFIGURATION


def test_separate_embedding_provider_and_dimensions(cloud, monkeypatch):
    calls, responses = cloud
    monkeypatch.setenv('MENTOR_BASE_URL', GROQ)
    monkeypatch.setenv('MENTOR_EMBEDDING_BASE_URL', GEMINI)
    monkeypatch.setenv('MENTOR_EMBEDDING_API_KEY', 'key-3')
    monkeypatch.setenv('MENTOR_EMBEDDING_DIMENSIONS', '768')
    responses.append((200, {'data': [{'index': 0, 'embedding': [0.5, 0.5]}]}))
    module.get_provider().embed(['q'])
    assert calls[0].url.host == 'generativelanguage.googleapis.com'
    assert calls[0].headers['authorization'] == 'Bearer key-3'
    assert json.loads(calls[0].content)['dimensions'] == 768


@pytest.mark.parametrize('url', ['https://api.openai.com/v1', 'https://openrouter.ai/api/v1',
                                 'https://api.anthropic.com/v1', 'http://generativelanguage.googleapis.com/v1beta/openai'])
def test_cloud_refuses_paid_or_insecure_hosts(cloud, monkeypatch, url):
    monkeypatch.setenv('MENTOR_BASE_URL', url)
    provider, error = module.configuration_status()
    assert provider is None and error in (module.CLOUD_HOST_REFUSED, module.INVALID_CONFIGURATION)


def test_cloud_needs_key_and_models(cloud, monkeypatch):
    monkeypatch.delenv('MENTOR_API_KEY')
    provider, error = module.configuration_status()
    assert provider is None and error == module.CLOUD_NOT_CONFIGURED


# ------------------------------------------------------------------------------ SMTP
BREVO = {'SMTP_HOST': 'smtp-relay.brevo.com', 'SMTP_PORT': '2525', 'SMTP_USERNAME': '9a1b2c001@smtp-brevo.com',
         'SMTP_PASSWORD': 'xsmtpsib-' + 'a' * 81, 'SMTP_FROM_EMAIL': 'sender@example.com'}


@pytest.fixture
def brevo(monkeypatch):
    for key, value in BREVO.items():
        monkeypatch.setenv(key, value)
    smtp = MagicMock()
    monkeypatch.setattr(email_service.smtplib, 'SMTP', smtp)
    return smtp


def test_pasted_whitespace_and_quotes_are_stripped_before_login(brevo, monkeypatch):
    monkeypatch.setenv('SMTP_PASSWORD', '  "' + BREVO['SMTP_PASSWORD'] + '"\n')
    monkeypatch.setenv('SMTP_USERNAME', BREVO['SMTP_USERNAME'] + ' \r\n')
    assert email_service.send_otp_email('student@example.com', '123456')
    brevo.assert_called_once_with('smtp-relay.brevo.com', 2525, timeout=15)
    server = brevo.return_value.__enter__.return_value
    server.starttls.assert_called_once()
    server.login.assert_called_once_with(BREVO['SMTP_USERNAME'], BREVO['SMTP_PASSWORD'])


def test_auth_failure_logs_a_secret_free_diagnosis(brevo, monkeypatch, caplog):
    monkeypatch.setenv('SMTP_PASSWORD', 'xkeysib-secretvalue')
    monkeypatch.setenv('SMTP_USERNAME', 'owner@gmail.com')
    brevo.return_value.__enter__.return_value.login.side_effect = smtplib.SMTPAuthenticationError(535, b'5.7.8 failed')
    with pytest.raises(RuntimeError, match='Unable to send password reset email'):
        email_service.send_password_reset_email('student@example.com', '123456')
    text = caplog.text
    assert 'code=535' in text and 'API key' in text and 'SMTP login' in text
    assert 'secretvalue' not in text and 'owner@gmail.com' not in text


def test_port_465_uses_implicit_tls(brevo, monkeypatch):
    monkeypatch.setenv('SMTP_PORT', '465')
    ssl = MagicMock()
    monkeypatch.setattr(email_service.smtplib, 'SMTP_SSL', ssl)
    email_service.send_plain_email('a@example.com', 'Subject', 'Body')
    ssl.assert_called_once()
    brevo.assert_not_called()
    ssl.return_value.__enter__.return_value.starttls.assert_not_called()


# ------------------------------------------------------------------------------ Supabase Storage
@pytest.fixture
def supabase(monkeypatch):
    monkeypatch.setenv('ACADEMIC_STORAGE', 'supabase')
    monkeypatch.setenv('SUPABASE_URL', 'https://proj.supabase.co/')
    monkeypatch.setenv('SUPABASE_SERVICE_KEY', 'sb_secret_x\n')
    monkeypatch.setenv('SUPABASE_STORAGE_BUCKET', 'academic-documents')
    store, calls = {}, []
    original = httpx.Client

    def handle(request):
        calls.append(request)
        assert request.headers['apikey'] == 'sb_secret_x'
        assert 'authorization' not in request.headers  # an sb_secret key is not a JWT
        key = request.url.path.rsplit('/', 1)[-1]
        if request.method == 'POST':
            store[key] = request.content
            return httpx.Response(200, json={'Key': key})
        if request.method == 'GET':
            if key in store:
                return httpx.Response(200, content=store[key])
            return httpx.Response(400, json={'statusCode': '404', 'error': 'not_found', 'message': 'Object not found'})
        if request.method == 'DELETE':
            for prefix in json.loads(request.content)['prefixes']:
                store.pop(prefix, None)
            return httpx.Response(200, json=[])
        return httpx.Response(405)
    monkeypatch.setattr(learner_service.httpx, 'Client',
                        lambda **kw: original(**kw, transport=httpx.MockTransport(handle)))
    return store, calls


def test_supabase_storage_round_trip(supabase):
    store, calls = supabase
    learner_service.put_object('abc', b'%PDF-1', 'application/pdf')
    assert str(calls[0].url) == 'https://proj.supabase.co/storage/v1/object/academic-documents/abc'
    assert calls[0].headers['content-type'] == 'application/pdf' and calls[0].headers['x-upsert'] == 'false'
    assert learner_service.get_object('abc') == b'%PDF-1'
    learner_service.delete_object('abc')
    assert calls[-1].method == 'DELETE' and str(calls[-1].url) == 'https://proj.supabase.co/storage/v1/object/academic-documents'
    assert learner_service.get_object('abc') is None and store == {}


def test_supabase_headers_by_key_format():
    assert learner_service.supabase_headers('sb_secret_abc') == {'apikey': 'sb_secret_abc'}
    legacy = 'eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZV9yb2xlIn0.sig'
    assert learner_service.supabase_headers(legacy) == {'apikey': legacy, 'Authorization': 'Bearer ' + legacy}


def test_supabase_rejection_is_logged_with_code_not_key(monkeypatch, caplog):
    monkeypatch.setenv('ACADEMIC_STORAGE', 'supabase')
    monkeypatch.setenv('SUPABASE_URL', 'https://proj.supabase.co')
    monkeypatch.setenv('SUPABASE_SERVICE_KEY', 'sb_secret_x')
    original = httpx.Client
    rejected = httpx.Response(400, json={'statusCode': '403', 'error': 'Unauthorized', 'message': 'Invalid Compact JWS'})
    monkeypatch.setattr(learner_service.httpx, 'Client',
                        lambda **kw: original(**kw, transport=httpx.MockTransport(lambda r: rejected)))
    with pytest.raises(HTTPException) as error:
        learner_service.put_object('k', b'x', 'application/pdf')
    assert error.value.status_code == 503
    assert 'HTTP 400 Unauthorized Invalid Compact JWS' in caplog.text and 'sb_secret_x' not in caplog.text


def test_supabase_outage_is_a_clean_503(monkeypatch):
    monkeypatch.setenv('ACADEMIC_STORAGE', 'supabase')
    monkeypatch.delenv('SUPABASE_URL', raising=False)
    with pytest.raises(HTTPException) as error:
        learner_service.put_object('k', b'x', 'application/pdf')
    assert error.value.status_code == 503
    learner_service.delete_object('k')  # best effort, never raises


def test_document_upload_and_download_through_supabase(client, auth_headers, supabase):
    from tests.test_learners_and_staff import PDF, college, upload
    store, _ = supabase
    college(client, auth_headers)
    created = upload(client, auth_headers)
    assert created.status_code == 201, created.text
    assert list(store.values()) == [PDF]
    doc = created.json()['id']
    got = client.get(f'/api/v1/users/me/academic-documents/{doc}/file', headers=auth_headers)
    assert got.status_code == 200 and got.content == PDF
    assert client.delete(f'/api/v1/users/me/academic-documents/{doc}', headers=auth_headers).status_code == 204
    assert store == {}


# ------------------------------------------------------------------------------ data-processing disclosure
CLOUDFLARE = 'https://api.cloudflare.com/client/v4/accounts/acc123/ai/v1'


def test_gemini_disclosure_names_vendor_training_and_adults_only(cloud, monkeypatch):
    with_groq_fallback(monkeypatch)
    info = module.data_processing(module.get_provider())
    assert info['mode'] == 'cloud' and info['trains_on_content'] and info['adults_only']
    by_name = {p['name']: p for p in info['processors']}
    assert by_name['Google (Gemini API, free tier)']['roles'] == ['answers', 'search index']
    assert by_name['Groq']['roles'] == ['backup answers'] and not by_name['Groq']['trains_on_content']
    assert 'key-1' not in json.dumps(info) and 'key-2' not in json.dumps(info)  # no secrets in the payload


def test_cloudflare_disclosure_is_no_training_and_not_adults_only(cloud, monkeypatch):
    monkeypatch.setenv('MENTOR_BASE_URL', CLOUDFLARE)
    monkeypatch.setenv('MENTOR_MODEL', '@cf/meta/llama-3.1-8b-instruct')
    monkeypatch.setenv('MENTOR_EMBEDDING_MODEL', '@cf/baai/bge-base-en-v1.5')
    info = module.data_processing(module.get_provider())
    assert info == {'mode': 'cloud', 'trains_on_content': False, 'adults_only': False, 'processors': [{
        'name': 'Cloudflare Workers AI', 'location': "Cloudflare's global network", 'trains_on_content': False,
        'adults_only': False, 'terms_url': 'https://developers.cloudflare.com/workers-ai/platform/data-usage/',
        'roles': ['answers', 'search index']}]}


def test_local_and_unconfigured_disclosure():
    assert module.data_processing(None)['mode'] == 'none'
    assert module.data_processing(MagicMock(kind='ollama'))['mode'] == 'local'


def test_adults_only_provider_blocks_unknown_age_before_any_outbound_call(client, auth_headers, cloud):
    calls, _ = cloud
    status = client.get('/api/v1/mentor/status', headers=auth_headers).json()
    assert status['ready'] is False and status['age_restricted'] is True
    assert status['message'] == module.ADULTS_ONLY_REFUSED and status['data_processing']['adults_only']
    conversation = client.post('/api/v1/mentor/conversations', headers=auth_headers, json={'title': 't'}).json()
    sent = client.post(f"/api/v1/mentor/conversations/{conversation['id']}/messages", headers=auth_headers,
                       json={'content': 'My marks are low, what should I do?'})
    assert sent.status_code == 403 and sent.json()['detail'] == module.ADULTS_ONLY_REFUSED
    assert calls == []  # the question never left the server


def test_adults_only_provider_allows_confirmed_adult(client, auth_headers, cloud, db_session, test_user):
    from app.api.v1.mentor import require_provider_terms
    from tests.test_learners_and_staff import college
    college(client, auth_headers)
    require_provider_terms(db_session, test_user.id, module.get_provider())  # no exception
    status = client.get('/api/v1/mentor/status', headers=auth_headers).json()
    assert status['age_restricted'] is False


def test_non_adults_only_provider_does_not_gate_minors(client, auth_headers, cloud, monkeypatch, db_session, test_user):
    from app.api.v1.mentor import require_provider_terms
    monkeypatch.setenv('MENTOR_BASE_URL', CLOUDFLARE)
    require_provider_terms(db_session, test_user.id, module.get_provider())
    assert client.get('/api/v1/mentor/status', headers=auth_headers).json()['age_restricted'] is False


@pytest.mark.parametrize('env, flag, expected', [
    ('production', None, False), ('prod', '', False), ('production', 'true', True),
    ('production', 'TRUE ', True), ('development', None, True), (None, None, True)])
def test_api_docs_hidden_in_production_unless_opted_in(monkeypatch, env, flag, expected):
    from app.main import _api_docs_enabled
    for key, value in (('APP_ENV', env), ('ENABLE_API_DOCS', flag)):
        if value is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, value)
    assert _api_docs_enabled() is expected
