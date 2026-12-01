"""Behavioral regression checks; beginner snippets execute only fixed, trusted test code."""
import pytest
from fastapi import HTTPException
from app.services.mentor_provider import Completion
from app.services import mentor_provider as transport
from tests.test_mentor import provider, ask, document, conversation


def test_retrieved_resource_is_visible_even_when_model_omits_it(client, auth_headers, admin_auth_headers, provider):
    document(client, admin_auth_headers, title='Learning resource: PostgreSQL: The SQL Language',
             origin='https://www.postgresql.org/docs/current/tutorial-sql.html', content='SQL database queries.')
    provider.reply = 'The catalog includes SQL learning material.'
    body = ask(client, auth_headers, 'Which learning resources does Trialshopy offer for SQL?')
    assert 'PostgreSQL: The SQL Language [S1]' in body['content']
    assert body['citations'][0]['title'] == 'Learning resource: PostgreSQL: The SQL Language'


def test_no_unretrieved_postgresql_is_invented(client, auth_headers, provider):
    provider.reply = 'No matching material is available.'
    body = ask(client, auth_headers, 'Which learning resources does Trialshopy offer for SQL?')
    assert 'PostgreSQL' not in body['content'] and not body['citations']


def test_unfinished_answer_is_rewritten(client, auth_headers, provider, monkeypatch):
    replies = iter([Completion('```python\nprint(', truncated=True), Completion('A loop repeats work.')])
    monkeypatch.setattr(provider, 'complete', lambda messages: next(replies))
    body = ask(client, auth_headers, 'What is a loop?')
    assert body['content'] == 'A loop repeats work.'
    assert body['student_context']['response_metadata']['quality_retry'] == 'unfinished_answer'


def test_repeated_truncation_is_an_error_not_saved_success(client, auth_headers, provider, monkeypatch):
    monkeypatch.setattr(provider, 'complete', lambda messages: Completion('```python\nprint(', truncated=True))
    cid = conversation(client, auth_headers)
    response = client.post(f'/api/v1/mentor/conversations/{cid}/messages', headers=auth_headers,
                           json={'content': 'What is a loop?'})
    assert response.status_code == 502
    assert client.get(f'/api/v1/mentor/conversations/{cid}/messages', headers=auth_headers).json() == []


@pytest.mark.parametrize('snippet,error', [
    ('t = (1, 2)\nt.append(3)', AttributeError),
    ('t = (1, 2)\nt[0] = 3', TypeError),
    ('if 1 = 1:\n    pass', SyntaxError),
])
def test_beginner_exception_distinctions(snippet, error):
    with pytest.raises(error):
        exec(snippet, {})


def test_beginner_mutability_aliasing_and_expected_exercise_output():
    items = [1, 2]
    alias = items
    assert items.append(3) is None
    assert alias == [1, 2, 3]
    point = ([1], 2)
    point[0].append(3)
    assert point == ([1, 3], 2)
    # Practice: keep a tuple unchanged while editing a list copy.
    original = (10, 20)
    edited = list(original)
    edited.append(30)
    assert original == (10, 20) and edited == [10, 20, 30]


def _clocks(monkeypatch):
    from app.core import host_clock
    clock = {'wall': 0.0, 'active': 0.0}
    monkeypatch.setattr(host_clock, 'wall_seconds', lambda: clock['wall'])
    monkeypatch.setattr(host_clock, 'active_seconds', lambda: clock['active'])
    return clock


def test_host_standby_does_not_discard_a_valid_answer_and_is_reported(monkeypatch):
    """Reproduces the 7,451.3 s outlier: 7,426 s of Modern Standby + ~25 s of engine time.
    The answer is valid, so it is kept; the suspension is recorded, not hidden."""
    import httpx
    clock = _clocks(monkeypatch)
    model = transport.OllamaProvider()
    model.start_answer()

    def respond(request):
        clock['wall'] += 7451.3
        clock['active'] += 25.0
        return httpx.Response(200, json={'embeddings': [[1.0]]})
    monkeypatch.setattr(model, '_client', lambda: httpx.Client(transport=httpx.MockTransport(respond)))
    assert model.embed(['test']) == [[1.0]]
    record = model.request_metrics[-1]
    assert record['elapsed_ms'] == 7451300 and record['active_ms'] == 25000
    assert record['host_suspended_ms'] == 7426300


def test_slow_active_engine_time_still_times_out(monkeypatch):
    import httpx
    clock = _clocks(monkeypatch)
    model = transport.OllamaProvider()
    model.start_answer()

    def respond(request):
        clock['wall'] += model.settings.timeout + 1
        clock['active'] += model.settings.timeout + 1
        return httpx.Response(200, json={'embeddings': [[1.0]]})
    monkeypatch.setattr(model, '_client', lambda: httpx.Client(transport=httpx.MockTransport(respond)))
    with pytest.raises(HTTPException) as error:
        model.embed(['test'])
    assert error.value.status_code == 504


def test_keep_awake_is_reentrant_and_releases():
    from app.core import host_clock
    with host_clock.keep_awake():
        with host_clock.keep_awake():
            pass
    assert getattr(host_clock._holders, 'depth', 0) == 0


def test_real_clocks_are_monotonic_and_active_never_exceeds_wall():
    from app.core import host_clock
    watch = host_clock.Stopwatch()
    sum(range(10000))
    assert 0 <= watch.active() <= watch.wall() + 0.05 and watch.suspended() == 0.0


def test_busy_engine_has_bounded_admission(monkeypatch):
    class Busy:
        def acquire(self, timeout):
            assert 0 < timeout <= 5
            return False
    monkeypatch.setattr(transport, '_INFERENCE_SLOT', Busy())
    with pytest.raises(HTTPException) as error:
        transport.OllamaProvider().embed(['test'])
    assert error.value.status_code == 503
    assert error.value.headers['Retry-After'] == '5'


@pytest.mark.parametrize('language', ['hi', 'hinglish'])
def test_reviewed_lessons_have_different_followup_and_actionable_exercise(language):
    from types import SimpleNamespace
    from app.services.mentor_teaching import reviewed_answer
    history = [SimpleNamespace(role='user', content='Python list aur tuple')]
    original = reviewed_answer(history[0].content, [], language)[1]
    simpler = reviewed_answer('dobara samjhao', history, language)[1]
    task = reviewed_answer('practice exercise', history, language)[1]
    assert original != simpler and len(simpler) < len(original)
    assert 'AttributeError' in original and 'TypeError' in original
    assert '(10, 20)' in task and '[10, 20, 30]' in task and '()' in task
    assert 'edited.append' not in task  # no complete solution before the learner tries
    assert reviewed_answer('Explain SQL JOIN', history, language) is None
