"""Regression tests for the failures confirmed in the 24 Nov 2026 local evaluation (19:13 IST run).

1. Result 13: "Mere skill gaps kya hain?" -> 504 after 61.9 s (extra model calls overran the budget).
2. Result 14: follow-up "Inme se pehle kis par focus karun?" routed as general.
3. Result 24: "Samjha nahi, aur simple tarike se dobara samjhao." repeated the previous answer.
4. Result 29: review of `result = add(2, 3)` claimed `result` is 5 although the learner saw None.
5. Manual review: Hindi example raised NameError; Hinglish loop example raised IndentationError;
   practice-dict starter code was a full program contradicting its expected output.
"""
import json
import pytest
from fastapi import HTTPException
from types import SimpleNamespace

from app.services import mentor_code_check as code_check
from app.services import mentor_service as service
from app.services import mentor_teaching
from app.services.mentor_intent import classify
from app.services.mentor_provider import Completion
from app.services.mentor_service import follow_up_intent, salvage
from app.models.student_profile import StudentProfile
from tests.test_mentor import provider, ask, conversation, PATH  # noqa: F401 (fixture)
from tests.test_skill_gaps import catalog, complete  # noqa: F401 (fixture)


def scripted(provider, monkeypatch, *replies):
    """Replace the fake model with scripted replies (Completion or Exception); records every prompt."""
    queue, calls = list(replies), []

    def fake(messages):
        calls.append(messages)
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return item if isinstance(item, Completion) else Completion(item)
    monkeypatch.setattr(provider, 'complete', fake)
    return calls


def send(client, headers, content, cid=None, language=None):
    cid = cid or conversation(client, headers)
    body = {'content': content} | ({'language': language} if language else {})
    return client.post(PATH + f'/conversations/{cid}/messages', headers=headers, json=body), cid


def meta(body):
    return body['student_context']['response_metadata']


# --- 1. timeout ---------------------------------------------------------------------------
TIMEOUT = HTTPException(504, 'The local AI model did not answer within 60 seconds.')


def test_failed_extra_call_keeps_the_usable_first_answer(client, auth_headers, provider, monkeypatch):
    """The language retry overruns the budget (504). Before: the whole turn failed with 504."""
    calls = scripted(provider, monkeypatch, 'A loop repeats instructions for each item.', TIMEOUT)
    response, _ = send(client, auth_headers, 'Loop kya hai?', language='hinglish')
    assert response.status_code == 201, response.text
    content = response.json()['content']
    assert content.startswith('A loop repeats instructions for each item.\n\n')
    assert content.endswith('Chaho toh dobara poochho._')   # the language failure is disclosed
    data = meta(response.json())
    assert data['language_check'] == 'failed'
    assert data['follow_up_calls'] == [{'kind': 'language', 'failed': 504}]
    assert len(calls) == 2


def test_skill_gap_question_degrades_to_verified_summary_when_model_times_out(
        client, auth_headers, db_session, test_user, catalog, provider, monkeypatch):
    data, career, _ = catalog
    complete(db_session, test_user, data)
    db_session.commit()
    scripted(provider, monkeypatch, TIMEOUT)
    response, _ = send(client, auth_headers, 'Mere skill gaps kya hain?', language='hinglish')
    assert response.status_code == 201, response.text
    body = response.json()
    assert career.name in body['content'] and 'verified results' in body['content']
    assert meta(body)['degraded'] == 'model_timeout' and meta(body)['knowledge'] == ['student_record']


def test_general_question_still_reports_a_first_call_timeout(client, auth_headers, provider, monkeypatch):
    scripted(provider, monkeypatch, TIMEOUT)
    response, _ = send(client, auth_headers, 'What is a loop?')
    assert response.status_code == 504


class Budget:
    """A provider double with an answer budget and a token cap parameter, like the real providers."""
    def __init__(self, left, reply='Short complete answer.'):
        self.left, self.reply, self.caps = left, reply, []

    def remaining(self):
        return self.left

    def complete(self, messages, max_tokens=None):
        self.caps.append(max_tokens)
        return Completion(self.reply)


def test_extra_call_is_skipped_without_time_and_capped_by_measured_speed():
    metadata = {}
    assert service.follow_up_call(Budget(8), [], metadata, 'quality_rewrite', rate=30) is None
    assert metadata['follow_up_calls'] == [{'kind': 'quality_rewrite', 'skipped': 'answer time budget'}]
    fast = Budget(24)
    assert service.follow_up_call(fast, [], metadata, 'language', rate=30, cap=900).text
    assert fast.caps == [600]            # (24 s - 4 s overhead) * 30 tokens/s, below the 900 cap
    assert service.follow_up_call(Budget(20), [], metadata, 'language', rate=5) is None  # 80 tokens: too few


def test_cut_off_loop_is_salvaged_but_cut_off_code_never_is(client, auth_headers, provider, monkeypatch):
    looping = ('Python ek language hai jo simple hoti hai. Aap isse web apps aur scripts bana sakte ho. '
               'Iske libraries bahut kaam aati hain aur seekhna aasaan hai. Aur phir aap aap aap')
    scripted(provider, monkeypatch, Completion(looping, truncated=True), Completion('```python\nprint(', truncated=True))
    response, _ = send(client, auth_headers, 'Python kya hai aur kaise kaam aata hai?', language='hinglish')
    assert response.status_code == 201, response.text
    text = response.json()['content']
    assert 'aasaan hai.' in text and 'aap aap' not in text and 'print(' not in text
    assert 'length limit' in text and meta(response.json())['salvaged'] is True
    assert salvage('```python\nfor i in range(3):\n    print(') is None


def test_real_providers_accept_a_per_call_token_cap(monkeypatch):
    from app.services import mentor_provider as transport
    sent = {}
    model = transport.OllamaProvider()
    monkeypatch.setattr(model, 'request', lambda path, payload, model=None: sent.update(payload) or
                        {'message': {'content': 'ok'}, 'done': True, 'done_reason': 'stop'})
    model.complete([{'role': 'user', 'content': 'hi'}], max_tokens=300)
    assert sent['options']['num_predict'] == 300
    model.complete([{'role': 'user', 'content': 'hi'}], max_tokens=99999)
    assert sent['options']['num_predict'] == model.settings.max_tokens   # never above MENTOR_MAX_TOKENS


# --- 2. follow-up routing -----------------------------------------------------------------
@pytest.mark.parametrize('question', ['Inme se pehle kis par focus karun?', 'Pehle kya seekhun?',
                                      'Mujhe kis skill par dhyan dun?', 'Konsi cheez pehle padhun?'])
def test_hinglish_first_person_priority_questions_are_personal(question):
    intent = classify(question)
    assert (intent.name, intent.topic) == ('personal', 'skill_gaps')


@pytest.mark.parametrize('question', ['Python mein for loop kya hota hai?', 'Focus kaise improve karte hain?',
                                      'List aur tuple mein kya fark hai?'])
def test_general_hinglish_questions_stay_general(question):
    assert classify(question).name == 'general'


def test_follow_up_after_a_failed_turn_keeps_personal_routing():
    """The timed-out turn was not stored, so the follow-up had no history to chain to."""
    intent = follow_up_intent('Inme se pehle kis par focus karun?', [], classify('Inme se pehle kis par focus karun?'))
    assert intent.name == 'personal'
    history = [SimpleNamespace(role='user', content='Mere skill gaps kya hain?'),
               SimpleNamespace(role='assistant', content='...')]
    question = 'Which of these should I focus on first?'
    assert follow_up_intent(question, history, classify(question)).name == 'personal'


# --- 3. explain again ---------------------------------------------------------------------
FIRST = ('Python mein for loop ek kaam ko baar baar karta hai. Example dekho:\n\n```python\nfor i in range(5):\n'
         '    print(i)\n```\n\nYeh 0 se 4 tak numbers print karta hai.')


def test_reexplanation_withholds_previous_answer_and_asks_for_a_new_example(client, auth_headers, provider, monkeypatch):
    calls = scripted(provider, monkeypatch, FIRST)
    _, cid = send(client, auth_headers, 'Python mein for loop kya hota hai?', language='hinglish')
    calls = scripted(provider, monkeypatch, 'Socho aap 3 dost ko ek ek chocolate de rahe ho. Har dost ke liye ek kaam '
                                            'hota hai, yahi loop hai.\n\n```python\nfriends = ["Asha", "Ravi"]\n'
                                            'for name in friends:\n    print(name)\n```\n\nIsme kitni baar print hoga?')
    response, _ = send(client, auth_headers, 'Samjha nahi, aur simple tarike se dobara samjhao.', cid, 'hinglish')
    assert response.status_code == 201, response.text
    sent = json.dumps(calls[0], ensure_ascii=False)
    assert 'baar baar karta hai' not in sent                      # the previous answer is not shown again
    assert 'RE-EXPLANATION REQUIRED' in sent and 'everyday analogy' in sent
    assert 'for i in range(5):' in calls[0][-1]['content']         # named only as the example to avoid
    assert meta(response.json())['reexplain'] is True


def test_a_repeat_still_triggers_a_rewrite_with_the_new_example_rule(client, auth_headers, provider, monkeypatch):
    scripted(provider, monkeypatch, FIRST)
    _, cid = send(client, auth_headers, 'Python mein for loop kya hota hai?', language='hinglish')
    fresh = ('Socho aap har dost ko ek chocolate dete ho; har dost ke liye wahi kaam hota hai.\n\n```python\n'
             'for fruit in ["aam", "kela"]:\n    print(fruit)\n```\n\nPehle aam print hota hai, phir kela. Kitne naam print honge?')
    calls = scripted(provider, monkeypatch, FIRST, fresh)
    response, _ = send(client, auth_headers, 'Samjha nahi, dobara samjhao.', cid, 'hinglish')
    assert response.json()['content'].startswith('Socho aap')
    assert 'repeats the previous answer' in calls[1][-1]['content']
    assert meta(response.json())['quality_check']['rewrite_used'] is True


def test_a_normal_follow_up_keeps_the_previous_answer_in_history():
    assert not mentor_teaching.is_reexplain('Ek practice question bhi do.')
    assert mentor_teaching.is_reexplain('उदाहरण के साथ फिर से समझाइए।')
    assert mentor_teaching.is_reexplain("I didn't understand, explain it more simply")


# --- 4. review-return ---------------------------------------------------------------------
REVIEW = ('My code prints 5 and then None. Why?\n```python\ndef add(a, b):\n    print(a + b)\n\n'
          'result = add(2, 3)\nprint(result)\n```')
WRONG_REVIEW = ('**What happens:** `a` is 2 and `b` is 3, so `print(a + b)` prints 5.\n'
                '- `result` is assigned the value `5` because `a + b` is `5`.\n- `print(result)` prints `5`.\n\n'
                '**The bug:** none.\n\n**Hint:** Look at the function again.\n\n**Try again:** Run it and paste the output.')


def test_review_gets_the_real_output_and_the_wrong_claims_are_corrected(client, auth_headers, provider, monkeypatch):
    calls = scripted(provider, monkeypatch, WRONG_REVIEW)
    response, _ = send(client, auth_headers, REVIEW)
    assert response.status_code == 201, response.text
    prompt = calls[0][-1]['content']
    assert '```text\n5\nNone\n```' in prompt and '`add` has no `return` statement' in prompt
    text = response.json()['content']
    assert 'assigned the value `5`' not in text and 'prints `5`' not in text.split('Verified')[0]
    assert 'Verified: `add` has no `return` statement' in text and 'return a + b' in text
    data = meta(response.json())
    assert data['learner_code'] == [{'compiled': True, 'executed': True, 'skipped': None, 'exception': None,
                                     'facts': ['no_return']}]
    assert data['validation']['sentences_removed']['learner_code_claims'] == 2


def test_a_correct_review_is_left_alone(client, auth_headers, provider, monkeypatch):
    right = ('**What happens:** `add(2, 3)` prints 5 and returns None, so `result` is None.\n\n**The bug:** `add` '
             'has no `return`.\n\n**Hint:** Return the sum instead of printing it.\n\n**Try again:** Paste the new output.')
    scripted(provider, monkeypatch, right)
    response, _ = send(client, auth_headers, REVIEW)
    assert response.json()['content'] == right


def test_learner_code_that_raises_is_reported_with_its_real_exception():
    results = code_check.learner_results('Why does this fail?\n```python\nt = (1, 2)\nt.append(3)\n```')
    prompt = code_check.learner_prompt(results)
    assert "AttributeError: 'tuple' object has no attribute 'append' (line 2)" in prompt


# --- 5. generated code is compiled and run ------------------------------------------------
INDENT = 'Loop dekho:\n\n```python\nfor i in range(5):\nprint(i)\n```\n\nYeh 0 se 4 print karta hai.'
NAME = 'Variable ek naam hai.\n\n```python\n# umar = 20\nprint(umar)\n```\n\nYeh 20 print karta hai.'
FIXED = 'Loop dekho:\n\n```python\nfor i in range(3):\n    print(i)\n```\n\nYeh 0, 1, 2 print karta hai.'


@pytest.mark.parametrize('broken,error', [(INDENT, 'IndentationError'), (NAME, 'NameError')])
def test_broken_example_triggers_a_rewrite(client, auth_headers, provider, monkeypatch, broken, error):
    calls = scripted(provider, monkeypatch, broken, FIXED)
    response, _ = send(client, auth_headers, 'Python loop example do')
    assert response.json()['content'] == FIXED
    assert error in calls[1][-1]['content'] and 'code check' in calls[1][-1]['content']


def test_example_still_broken_after_rewrite_is_disclosed(client, auth_headers, provider, monkeypatch):
    scripted(provider, monkeypatch, INDENT, INDENT)
    response, _ = send(client, auth_headers, 'Python loop example do', language='hinglish')
    text = response.json()['content']
    assert 'Automatic check' in text and 'IndentationError' in text


def test_intentional_error_examples_are_not_flagged():
    answer = 'This raises AttributeError:\n```python\nt = (1, 2)\nt.append(3)\n```'
    assert code_check.problems(answer) == []


def test_examples_spanning_two_blocks_are_run_together():
    answer = '```python\nnames = ["a"]\n```\nThen:\n```python\nfor n in names:\n    print(n)\n```'
    assert code_check.problems(answer) == []


def test_shared_context_is_used_even_when_missing_names_are_caught():
    answer = ('```python\nvalue = 7\n```\n```python\ntry:\n    print(value)\n'
              'except NameError:\n    print("missing")\n```')
    results = code_check.answer_results(answer)
    assert results[1][0].stdout == '7\n'
    assert results[1][1] is None


def test_learner_blocks_share_context_too():
    results = code_check.learner_results('```python\nvalue = 7\n```\n```python\nprint(value)\n```')
    assert results[1].executed and results[1].exception is None
    assert results[1].stdout == '7\n'


def test_intentional_exception_does_not_poison_later_context():
    answer = ('This raises ZeroDivisionError:\n```python\n1 / 0\n```\n'
              '```python\nvalue = 7\n```\n```python\nprint(value)\n```')
    results = code_check.answer_results(answer)
    assert all(problem is None for _, problem in results)
    assert results[-1][0].stdout == '7\n'


@pytest.mark.parametrize('code,reason', [
    ('import os\nos.remove("x")', 'uses Import'),
    ('print(().__class__.__mro__)', 'uses a private attribute'),
    ('open("secret.txt").read()', 'uses open'),
    ('eval("1+1")', 'uses eval'),
    ('name = input()', 'needs input'),
    ('print("{0.__class__}".format(1))', 'uses a dunder string'),
    ('x = 10 ** 100', 'uses exponentiation'),
])
def test_unsafe_code_is_compiled_but_never_executed(code, reason):
    result = code_check.check(code)
    assert result.compiled and not result.executed and result.skipped == reason


def test_runaway_and_memory_hungry_code_is_stopped():
    assert code_check.check('while True:\n    pass').exception == 'Timeout'
    big = code_check.check("x = 'a' * 500000 * 1000\nprint(len(x))")      # 500 MB > 256 MB cap
    assert big.executed and big.exception == 'MemoryError' and big.stdout == ''
    assert code_check.check("x = 'a' * 50000 * 1000\nprint(len(x))").stdout.strip() == '50000000'


def test_execution_can_be_disabled(monkeypatch):
    monkeypatch.setenv('MENTOR_CODE_EXECUTION', 'disabled')
    result = code_check.check('print(1)')
    assert result.compiled and not result.executed and result.skipped == 'execution disabled'


def test_practice_starter_that_contradicts_expected_output_is_a_problem():
    contradictory = ('**Task:** Print the grade.\n**Starter code:**\n```python\ngrades = {"a": 90}\nprint(grades["a"])\n```\n'
                     '**Expected output:**\n```text\n80\n```\n**Hint:** use the key.')
    good = ('**Task:** Print the grade.\n**Starter code:**\n```python\ngrades = {"a": 90}\n# your code here\n```\n'
            '**Expected output:**\n```text\n90\n```\n**Hint:** use the key.')
    assert any('contradicts' in p for p in code_check.problems(contradictory, mode='practice'))
    assert code_check.problems(good, mode='practice') == []


# --- language readability -----------------------------------------------------------------
def test_language_instructions_carry_no_sentence_opener_to_copy():
    for text in (*service.LANGUAGES.values(), *service.REMINDER_LANGUAGE.values(), *service.LANGUAGE_RETRY.values()):
        assert 'iska matlab' not in text.lower()
    assert 'short' in service.LANGUAGES['hinglish'] and 'English word instead of inventing' in service.LANGUAGES['hi']
