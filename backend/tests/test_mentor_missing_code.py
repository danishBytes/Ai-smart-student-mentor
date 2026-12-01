"""Regression tests: questions about the learner's own code when no code was shared.

25 Nov 2026 quality verification, manual FAIL: the exact standalone question
"My code prints 5 and then None. Why?" (no code) was answered with an invented `calculate_average`
program, a false claim that it printed 5 and None, and a made-up float/string cause. Root cause:
"my code" switched on attempt-review mode, whose instructions tell the model to trace the learner's
code line by line, although there was none; the model filled the gap with fiction.
"""
from types import SimpleNamespace

import pytest

from app.services import mentor_code_check as code_check
from app.services import mentor_missing_code as missing
from tests.test_mentor import provider, conversation, PATH  # noqa: F401 (fixture)
from tests.test_mentor_quality_phase import scripted, send, meta

EXACT = 'My code prints 5 and then None. Why?'


def turn(role, content):
    return SimpleNamespace(role=role, content=content)


class ModelMustNotBeCalled(AssertionError):
    pass


# --- detection ---------------------------------------------------------------------------
STANDALONE = [
    EXACT,
    'my code prints 5 and then none why',
    'My function returns None. Why?',
    'Why does my program print None after the answer?',
    'My code gives a NameError, what is wrong?',
    'I get a TypeError when I run my code. Why?',
    "My loop never ends. What's wrong?",
    'My code is not working, please fix it.',
    'Can you check my code?',
    'Is my solution correct?',
    'Why does it print None?',
    'I wrote a function but it shows the wrong output.',
    'How do I fix my code? It prints None.',
    'Mera code 5 aur phir None print karta hai. Kyun?',
    'Mera program error de raha hai, kya galat hai?',
    'Maine ek function likha par output galat aa raha hai.',
    'मेरा कोड 5 और फिर None print करता है। क्यों?',
    'मेरे code में error आ रहा है, क्या गलत है?',
]


@pytest.mark.parametrize('question', STANDALONE)
def test_standalone_questions_about_unseen_code_are_detected(question):
    assert missing.is_missing_code(question)


NOT_MISSING = [
    # The code is in the message: fenced, pasted as plain lines, or inline.
    EXACT + '\n```python\ndef add(a, b):\n    print(a + b)\n\nprint(add(2, 3))\n```',
    'My code prints 5 and then None. Why?\n\ndef add(a, b):\n    print(a + b)\nprint(add(2, 3))',
    'My code prints None, why?\nresult = add(2, 3)',
    'Why does my code `print(nums.sort())` show None?',
    # Conceptual questions do not refer to the learner's own program.
    'Why does print() return None?',
    'What is None in Python?',
    'Why does a function without return give None?',
    'What is a NameError?',
    'Loop kya hai?',
    # General how-to advice about one's own code does not need the code.
    'How can I make my code faster?',
    'How do I debug my code?',
    'What are some tips to make my code more readable?',
    # Not about code at all.
    'What should I learn next?',
    'Give me a practice exercise on lists.',
]


@pytest.mark.parametrize('question', NOT_MISSING)
def test_questions_with_code_or_without_a_code_reference_are_not_flagged(question):
    assert not missing.is_missing_code(question)


def test_code_shared_in_a_recent_turn_counts_as_present():
    history = [turn('user', 'Here is my program:\n```python\ndef add(a, b):\n    print(a + b)\n\nprint(add(2, 3))\n```'),
               turn('assistant', 'It defines add and calls it.')]
    assert not missing.is_missing_code('Why does it print None?', history)
    # ...but not code from long ago.
    old = history + [turn('user', 'What is a loop?'), turn('assistant', 'A loop repeats.'),
                     turn('user', 'What is a list?'), turn('assistant', 'A list holds items.'),
                     turn('user', 'What is a tuple?'), turn('assistant', 'A tuple is fixed.')]
    assert missing.is_missing_code('Why does my code print None?', old)


@pytest.mark.parametrize('question, kind', [
    (EXACT, 'value_then_none'),
    ('Mera code 5 aur phir None print karta hai', 'value_then_none'),
    ('मेरा कोड 5 और फिर None print करता है', 'value_then_none'),
    ('my code prints 5, None', 'value_then_none'),
    ('My function returns None', 'none'),
    ('my function returns none', 'none'),
    ('My code gives a NameError', 'exception:NameError'),
    ('My code is not working', None),
    ('None of my loops work', None),
])
def test_symptom_classification(question, kind):
    assert missing.symptom(question) == kind


# --- the reply ---------------------------------------------------------------------------
@pytest.mark.parametrize('code, output', [
    (missing.VALUE_THEN_NONE_EXAMPLE, missing.VALUE_THEN_NONE_OUTPUT),
    (missing.VALUE_THEN_NONE_FIX, missing.VALUE_THEN_NONE_FIX_OUTPUT),
    (missing.IN_PLACE_EXAMPLE, missing.IN_PLACE_OUTPUT),
])
def test_illustrative_examples_really_print_what_the_reply_says(code, output):
    (block,) = code_check.python_blocks(code)
    result = code_check.check(block)
    assert result.compiled and result.exception is None
    if result.executed:  # MENTOR_CODE_EXECUTION may be disabled on some machines
        assert result.stdout == output


@pytest.mark.parametrize('language', ['en', 'hinglish', 'hi'])
@pytest.mark.parametrize('question', [EXACT, 'My function returns None', 'My code gives a KeyError', 'My code is broken'])
def test_reply_admits_the_code_is_missing_and_asks_for_it(language, question):
    text, kind = missing.answer(question, language)
    assert text.startswith(missing.TEXT[language]['intro'])
    assert text.endswith(missing.TEXT[language]['ask'])
    assert text.count('```') % 2 == 0
    # Never a claim about an invented learner program.
    for invented in ('calculate_average', 'your function', 'your code prints', 'your code returns'):
        assert invented not in text.lower()
    if kind == 'value_then_none':
        assert missing.TEXT[language]['example'] in text and '5\nNone' in text
    if kind and kind.startswith('exception:'):
        assert 'KeyError' in text


def test_every_exception_has_a_meaning_in_every_language():
    names = set(missing.EXCEPTION.pattern.strip('\\b()').split('|'))
    for language in ('en', 'hinglish', 'hi'):
        assert set(missing.EXCEPTION_MEANING[language]) == names


# --- end to end (fake model) -------------------------------------------------------------
@pytest.mark.parametrize('language, question', [
    ('en', EXACT),
    ('hinglish', 'Mera code 5 aur phir None print karta hai. Kyun?'),
    ('hi', 'मेरा कोड 5 और फिर None print करता है। क्यों?'),
    ('en', 'My code gives wrong results'),     # "my ... results" alone would route as personal
])
def test_exact_standalone_question_is_answered_without_the_model(client, auth_headers, provider, monkeypatch,
                                                                 language, question):
    calls = scripted(provider, monkeypatch, ModelMustNotBeCalled('the model must not be asked'))
    response, _ = send(client, auth_headers, question, language=language)
    assert response.status_code == 201, response.text
    body = response.json()
    assert calls == []
    assert body['content'].startswith(missing.TEXT[language]['intro'])
    assert body['citations'] == []
    data = meta(body)
    assert data['knowledge'] == ['needs_learner_code'] and data['teaching_mode'] == 'review'
    assert data['intent'] == 'general'
    assert data['missing_learner_code']['symptom'] == missing.symptom(question)


def test_question_with_fenced_code_still_goes_to_the_reviewing_model(client, auth_headers, provider, monkeypatch):
    calls = scripted(provider, monkeypatch, '**What happens:** add prints 5 and returns None.\n\n'
                                            '**Hint:** return the sum.')
    question = EXACT + '\n```python\ndef add(a, b):\n    print(a + b)\n\nprint(add(2, 3))\n```'
    response, _ = send(client, auth_headers, question)
    assert response.status_code == 201, response.text
    assert len(calls) == 1 and 'missing_learner_code' not in meta(response.json())
    assert meta(response.json())['teaching_mode'] == 'review'


def test_code_sent_after_the_request_is_reviewed_against_the_earlier_report(client, auth_headers, provider, monkeypatch):
    calls = scripted(provider, monkeypatch, '**What happens:** `add(2, 3)` prints 5 and returns None.\n\n'
                                            '**The bug:** no return.\n\n**Hint:** return the sum.')
    first, cid = send(client, auth_headers, EXACT)
    assert first.status_code == 201 and calls == []
    code = 'Here it is:\n```python\ndef add(a, b):\n    print(a + b)\n\nresult = add(2, 3)\nprint(result)\n```'
    second, _ = send(client, auth_headers, code, cid)
    assert second.status_code == 201, second.text
    prompt = calls[0][-1]['content']
    assert 'EARLIER REPORT FROM THE LEARNER' in prompt and EXACT in prompt
    assert 'ATTEMPT REVIEW FORMAT' in prompt and '`add` has no `return` statement' in prompt
    data = meta(second.json())
    assert data['teaching_mode'] == 'review' and data['earlier_report'] is True
    assert data['learner_code'][0]['facts'] == ['no_return']


def test_follow_up_about_code_from_the_previous_turn_uses_that_code(client, auth_headers, provider, monkeypatch):
    calls = scripted(provider, monkeypatch, 'It defines add.', '**What happens:** add prints 5 and returns None.\n\n'
                                                                '**Hint:** return the sum.')
    _, cid = send(client, auth_headers, 'Here is my program:\n```python\ndef add(a, b):\n    print(a + b)\n\n'
                                        'result = add(2, 3)\nprint(result)\n```')
    second, _ = send(client, auth_headers, 'My code prints 5 and then None. Why?', cid)
    assert second.status_code == 201, second.text
    data = meta(second.json())
    assert 'missing_learner_code' not in data and data['teaching_mode'] == 'review'
    assert data['learner_code'][0]['facts'] == ['no_return']
    assert '`add` has no `return` statement' in calls[-1][-1]['content']


def test_pending_report_needs_the_request_directly_before():
    request, _ = missing.answer(EXACT, 'en')
    code = '```python\nprint(1)\n```'
    assert missing.pending_report(code, [turn('user', EXACT), turn('assistant', request)]) == EXACT
    assert missing.pending_report('no code here', [turn('user', EXACT), turn('assistant', request)]) is None
    assert missing.pending_report(code, [turn('user', EXACT), turn('assistant', request),
                                         turn('user', 'What is a loop?'), turn('assistant', 'A loop repeats.')]) is None
