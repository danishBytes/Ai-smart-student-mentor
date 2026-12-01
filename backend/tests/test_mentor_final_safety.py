"""Adversarial regressions for completion review; no evaluation thresholds are changed."""
import pytest

from app.services import mentor_code_check as checker, mentor_language_quality as language
from tests.test_mentor import provider  # noqa: F401


@pytest.mark.parametrize('code', [
    'class Custom:\n    def append(self, x):\n        return x\nx = Custom()\nr = x.append(3)',
    'def f():\n    yield 1\nr = f()',
    'def f():\n    raise ValueError("bad")\nr = f()',
    'def f():\n    print(undefined)\nr = f()',
    'items = [1]\nitems = Custom()\nr = items.append(3)',
])
def test_no_unsupported_none_facts(code):
    assert checker.check(code).facts == []


def test_disabled_execution_does_not_certify_runtime_values(monkeypatch):
    monkeypatch.setenv('MENTOR_CODE_EXECUTION', 'disabled')
    assert checker.check('items = [1]\nr = items.append(3)').facts == []


def test_multi_tenant_cannot_enable_restricted_execution(monkeypatch):
    monkeypatch.setenv('MULTI_TENANT', 'true')
    monkeypatch.setenv('MENTOR_CODE_EXECUTION', 'restricted')
    assert checker.execution_mode()[0] == 'disabled'


def test_huge_range_claims_do_not_allocate_the_range():
    assert language.range_checker([])('range(1000000000000) runs many times.') is False
    assert '0 ... 999999999999' in language.range_note([(0, 1000000000000)])


def test_percentage_exercise_requires_a_denominator():
    text = '**Task:** Convert marks to percentages.\n**Expected output:**\n```text\n80\n```\nEdge case: zero.'
    assert 'percentage denominator is unspecified' in checker.practice_gaps(text)


def test_solved_starter_is_neutralized_when_execution_is_disabled(monkeypatch):
    from tests.test_mentor_remaining_fixes import SOLVED_PRACTICE
    monkeypatch.setenv('MENTOR_CODE_EXECUTION', 'disabled')
    text, changed = checker.neutralize_starter(SOLVED_PRACTICE)
    assert changed and 'print(m * 2)' not in text


def test_nonprinting_solution_and_extra_solution_block_are_rejected(monkeypatch):
    monkeypatch.setenv('MENTOR_CODE_EXECUTION', 'disabled')
    text = '**Task:** Return a sum.\n```python\ndef total(xs):\n    return sum(xs)\n```'
    assert checker.practice_problems(text)
    assert 'multiple Python blocks may expose a solution' in checker.practice_gaps(text + '\n```python\nprint(3)\n```')


def test_unfenced_invalid_control_flow_is_checked():
    text = 'My code has an error:\nfor i in range(3):\n    if i = 2:\n        print(i)\nWhy?'
    results = checker.learner_results(text)
    assert len(results) == 1 and not results[0].compiled and results[0].exception == 'SyntaxError'


def test_a_claimed_fixed_syntax_example_is_not_an_intentional_error():
    text = 'Here is the corrected code:\n```python\nif x = 2:\n    print(x)\n```'
    assert checker.problems(text, 'Please fix my SyntaxError')


@pytest.mark.parametrize('lang', ['en', 'hi', 'hinglish'])
def test_prepared_fallback_examples_are_runnable_and_exercises_unsolved(lang):
    from app.services import mentor_safe_lessons as lessons
    for concept in ('loop', 'recursion', 'variable'):
        for again in (False, True):
            text = lessons.concept_example(concept, lang, again)
            assert checker.problems(text) == []
            assert all(r.executed and not r.exception for r, _ in checker.answer_results(text))
    for question in ('dictionary exercise', 'loop exercise'):
        text = lessons.practice(question, lang)
        assert checker.practice_gaps(text) == [] and checker.practice_problems(text) == []
        assert checker.check(checker.python_blocks(text)[0]).stdout == ''
    text = lessons.requested_function('Write a function to sum a list', 'Use sum.', lang)
    assert checker.check(checker.python_blocks(text)[0]).stdout == '12\n'


def test_warmup_matches_chat_context_and_loads_embedding_first(monkeypatch):
    import json
    from app.services import mentor_provider
    from tests.test_mentor_transport import mock_http
    monkeypatch.setenv('MENTOR_PROVIDER', 'ollama')
    calls, responses = mock_http(monkeypatch)
    responses.extend([(200, {}), (200, {})])
    provider = mentor_provider.get_provider()
    provider.load_models(30)
    assert calls[0].url.path == '/api/embed' and calls[1].url.path == '/api/generate'
    assert json.loads(calls[1].content)['options']['num_ctx'] == provider.settings.num_ctx


def test_production_readiness_does_not_accept_unknown_schema(client, monkeypatch):
    monkeypatch.setenv('APP_ENV', 'production')
    response = client.get('/health/ready')
    assert response.json()['checks']['schema'] == 'unknown'
    assert response.status_code == 503


def test_python_attempt_routes_to_review_with_compile_evidence(client, auth_headers, provider, monkeypatch):
    from tests.test_mentor_quality_phase import scripted, send
    calls = scripted(provider, monkeypatch, 'Use == for comparison, not = for assignment.')
    response, _ = send(client, auth_headers, 'My Python code gives a SyntaxError:\nfor i in range(3):\n    if i = 2:\n        print(i)\nWhy?')
    assert response.status_code == 201
    metadata = response.json()['student_context']['response_metadata']
    assert metadata['teaching_mode'] == 'review'
    assert metadata['learner_code'][0]['exception'] == 'SyntaxError'
    assert 'does not compile' in calls[0][-1]['content']


def test_admin_list_handles_staff_without_email(client, db_session, super_admin_user, super_admin_auth_headers):
    super_admin_user.email = None
    db_session.commit()
    response = client.get('/api/v1/admin/users', headers=super_admin_auth_headers)
    assert response.status_code == 200
    assert response.json()[0]['email'] is None
