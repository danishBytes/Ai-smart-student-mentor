"""Regression tests for the remaining work items of the 25 Nov 2026 quality verification
(backend/docs/mentor-quality-verification-2026-11-25.md, "Remaining work"; item 1 is in
test_mentor_missing_code.py).

3. First-priority advice: explicit, consistent with the deterministic ranking; unknown skills are not weaknesses.
"""
import pytest

from app.services import mentor_grounding as g
from tests.test_mentor_grounding import REPORT, skill
from tests.test_mentor import provider, ask, conversation, PATH  # noqa: F401 (fixture)
from tests.test_skill_gaps import catalog, complete  # noqa: F401 (fixture)


# --- 3. first priority ------------------------------------------------------------------------
def test_summary_names_the_rank_one_gap_as_the_first_priority_in_every_language():
    en = g.skill_gap_summary(REPORT)
    assert '**First priority:** SQL.' in en and 'priority 1' in en
    assert 'JavaScript is not measured yet: unknown is not a weakness' in en
    assert '**Pehli priority:** SQL.' in g.skill_gap_summary(REPORT, 'hinglish')
    assert '**पहली प्राथमिकता:** SQL' in g.skill_gap_summary(REPORT, 'hi')
    # The skill bullets are unchanged and still come first.
    assert [l.split('**')[1] for l in en.splitlines() if l.startswith('- **')] == ['SQL', 'Python', 'JavaScript']


def test_without_gaps_the_first_step_is_an_assessment_and_without_unknowns_there_is_none():
    report = {**REPORT, 'skills': [skill('Git', 'requirement_met', measured=4, gap=0),
                                   skill('Docker', 'no_assessment_evidence')]}
    line = g.first_priority_line(report)
    assert line.startswith('**First step:** take an assessment that covers Docker.') and 'not a weakness' in line
    met = {**REPORT, 'skills': [skill('Git', 'requirement_met', measured=4, gap=0)]}
    assert g.first_priority_line(met) is None and g.priority_checker(met) is None
    assert g.first_priority_line({'status': 'missing_profile'}) is None


@pytest.mark.parametrize('sentence', [
    'Start with Python because it matters most.',
    'Your first priority should be Python.',
    'Sabse pehle Python par focus karo.',
    'Focus on Python first, then SQL.',
    'Start with JavaScript, since you have not measured it.',
])
def test_a_different_first_priority_is_rejected(sentence):
    assert g.drop_sentences(sentence, g.priority_checker(REPORT))[1] == 1


@pytest.mark.parametrize('sentence', [
    'Start with SQL because it has the largest gap.',
    'Focus on SQL first, then Python.',
    'Pehle SQL par focus karo, phir Python.',
    'Practise Python and SQL every day.',               # no first-priority claim
    'Python is not the first priority; SQL is.',
])
def test_the_ranked_first_priority_and_neutral_advice_are_kept(sentence):
    assert g.drop_sentences(sentence, g.priority_checker(REPORT))[1] == 0


def test_unknown_skill_under_a_weaknesses_heading_is_removed_even_if_labelled_unknown():
    text = ('**Strengths:**\n- None measured yet.\n\n**Weaknesses:**\n- SQL: measured level 1, target 4.\n'
            '- JavaScript: your level is unknown.\n\nJavaScript is not a weakness; it is unmeasured.')
    out, removed = g.drop_sentences(text, g.unknown_weakness_checker(REPORT))
    assert removed == 1 and 'JavaScript: your level is unknown' not in out
    assert 'SQL: measured level 1' in out and 'JavaScript is not a weakness' in out


def test_label_lines_do_not_leak_into_unrelated_paragraph_checks():
    # The heading context ends at the next label; a later "Next steps:" list is not under "Weaknesses:".
    text = '**Weaknesses:**\n- SQL needs work.\n\n**Next steps:**\n- Take the JavaScript assessment.'
    assert g.drop_sentences(text, g.unknown_weakness_checker(REPORT))[1] == 0


def test_pipeline_states_first_priority_and_removes_contradicting_advice(
        client, auth_headers, db_session, test_user, catalog, provider):
    data, _, _ = catalog
    complete(db_session, test_user, data)
    result = ask(client, auth_headers, 'Explain my skill gaps using my actual assessment data.')
    report = result['student_context']['skill_gaps']
    first = min((s for s in report['skills'] if s['status'] == 'skill_gap'), key=lambda s: s['priority_rank'])
    other = next(s for s in report['skills'] if s['status'] == 'skill_gap' and s is not first)
    provider.reply = (f'- Start with {other["skill_name"]} because it matters most.\n'
                      f'- Practise {first["skill_name"]} with small daily exercises.\n'
                      '**Weaknesses:**\n- Unassessed: level unknown.')
    result = ask(client, auth_headers, 'Which of my skills should I focus on first?')
    text, meta = result['content'], result['student_context']['response_metadata']
    assert f'**First priority:** {first["skill_name"]}.' in text
    assert f'Start with {other["skill_name"]}' not in text and 'Unassessed: level unknown' not in text
    assert f'Practise {first["skill_name"]}' in text
    assert meta['validation']['sentences_removed']['priority_claims'] == 1
    assert meta['validation']['sentences_removed']['unknown_weakness_claims'] == 1
    assert f'ranks {first["skill_name"]} as the FIRST priority' in provider.calls[-1][-1]['content']


# --- 4. solved / contradictory / underspecified practice starters -------------------------------
from app.services import mentor_code_check as code_check  # noqa: E402
from app.services import mentor_teaching  # noqa: E402
from tests.test_mentor_quality_phase import scripted, send, meta  # noqa: E402

SOLVED_PRACTICE = '''**Task:** print each mark doubled.

**Starter code:**
```python
marks = [10, 20]
for m in marks:
    print(m * 2)
# your code here
```

**Expected output:**
```text
20
40
```

**Edge case:** `marks = []` prints nothing.
**Hint:** use a loop. Send me your code and output.'''


def test_a_starter_that_prints_the_expected_output_is_a_solution_even_with_a_placeholder():
    assert code_check.practice_problems(SOLVED_PRACTICE) == [
        'the starter code already prints the expected output (it is a solution, not a starter)']


@pytest.mark.parametrize('language,placeholder', [('en', '# your code here'), ('hinglish', '# yahan apna code likho')])
def test_solved_starter_is_reduced_to_its_data_and_disclosed(language, placeholder):
    text, changed = code_check.neutralize_starter(SOLVED_PRACTICE, language)
    assert changed
    starter = code_check.python_blocks(text)[0]
    assert starter == f'marks = [10, 20]\n{placeholder}\n'
    assert 'print(m * 2)' not in text and code_check.practice_problems(text) == []
    assert 'Automatic check' in text and '**Expected output:**' in text and '**Edge case:**' in text


def test_a_genuine_starter_is_left_alone():
    genuine = SOLVED_PRACTICE.replace('for m in marks:\n    print(m * 2)\n', '')
    assert code_check.neutralize_starter(genuine) == (genuine, False)
    assert code_check.practice_gaps(genuine) == []


def test_underspecified_practice_is_detected():
    no_edge = SOLVED_PRACTICE.replace('**Edge case:** `marks = []` prints nothing.\n', '')
    assert code_check.practice_gaps(no_edge) == ['no edge case']
    assert 'no edge case' in mentor_teaching.format_problems(no_edge, 'practice')
    empty = SOLVED_PRACTICE.replace('20\n40\n', '')
    assert 'empty expected output' in code_check.practice_gaps(empty)
    assert 'no expected output block' in code_check.practice_gaps('**Task:** x\n```python\nx = 1\n```')


def test_pipeline_never_publishes_a_solved_starter_after_a_failed_rewrite(client, auth_headers, provider, monkeypatch):
    calls = scripted(provider, monkeypatch, SOLVED_PRACTICE)          # the rewrite returns the same solution
    response, _ = send(client, auth_headers, 'Give me a practice exercise on loops.')
    assert response.status_code == 201, response.text
    body = response.json()
    assert len(calls) == 2 and 'already prints the expected output' in calls[1][-1]['content']
    assert 'print(m * 2)' not in body['content'] and 'marks = [10, 20]' in body['content']
    assert meta(body)['practice_starter_neutralized'] is True and 'practice_gaps' not in meta(body)


def test_pipeline_discloses_an_incomplete_exercise(client, auth_headers, provider, monkeypatch):
    incomplete = '**Task:** sum a list.\n```python\nnums = [1, 2]\n# your code here\n```\n**Hint:** use sum. Send your code.'
    scripted(provider, monkeypatch, incomplete)
    response, _ = send(client, auth_headers, 'Give me a practice exercise on lists.')
    body = response.json()
    assert 'this exercise is incomplete (no expected output block, no edge case)' in body['content']
    assert meta(body)['practice_gaps'] == ['no expected output block', 'no edge case']


# --- 5. checker limits ---------------------------------------------------------------------------
import subprocess  # noqa: E402
import time  # noqa: E402

SYNTAX_DEMO = 'A missing colon causes SyntaxError:\n```python\nif x > 3\n    print(x)\n```\nAdd the colon after the condition.'


def test_intentional_syntax_error_demonstration_is_not_a_problem():
    assert code_check.problems(SYNTAX_DEMO, 'What is a SyntaxError in Python?') == []
    hinglish = 'Indentation galat hai:\n```python\nfor i in range(3):\nprint(i)\n```'
    assert code_check.problems(hinglish, 'IndentationError kya hota hai?') == []
    commented = 'See:\n```python\nprint("hi"  # error: missing bracket\n```'
    assert code_check.problems(commented, 'Show me a bracket mistake') == []


def test_unintended_compile_error_is_still_a_problem_and_disclosed():
    broken = 'Loop example:\n```python\nfor i in range(3):\nprint(i)\n```'
    assert code_check.problems(broken, 'Loop kya hai?')[0].startswith('a code example does not compile: IndentationError')
    note = code_check.remaining_note(broken, 'Loop kya hai?', 'en')
    assert 'does not compile' in note and 'IndentationError' in note


def test_infinite_loop_is_reported_as_running_after_start_not_as_a_slow_start():
    started = time.monotonic()
    result = code_check.check('n = 0\nwhile True:\n    n += 1')
    assert result.executed and result.exception == 'Timeout' and 'after starting' in result.message
    assert time.monotonic() - started < code_check.TIMEOUT_SECONDS + code_check.STARTUP_ALLOWANCE
    problem = code_check.problems('```python\nn = 0\nwhile True:\n    n += 1\n```')[0]
    assert 'still running 3 s after it started' in problem


def test_an_interpreter_that_cannot_start_in_time_is_not_called_an_infinite_loop(monkeypatch):
    def slow_start(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs['timeout'], output='', stderr='')
    monkeypatch.setattr(code_check.subprocess, 'run', slow_start)
    code = 'total = 1 + 2\nprint(total)  # unique-busy-probe'
    result = code_check.check(code)
    assert not result.executed and result.skipped == 'checker busy' and result.exception is None
    assert code_check.problems(f'```python\n{code}\n```') == []
    monkeypatch.undo()
    assert code_check.check(code).stdout == '3\n'          # the busy result was not cached


@pytest.mark.parametrize('answer,expected', [
    ('```python\nx = 2\nprint(x * 3)  # 5\n```', "the comment on line 2 says '5' but that line prints '6'"),
    ('```python\nprint(len("abc"))\n```\n\n**Output:**\n```text\n4\n```', "the stated output '4' differs from the real output '3'"),
])
def test_stated_output_that_contradicts_the_real_output_is_a_problem(answer, expected):
    assert code_check.problems(answer, 'Explain len') == [expected]
    assert 'Automatic check' in code_check.remaining_note(answer, 'Explain len', 'en')


@pytest.mark.parametrize('answer', [
    '```python\nx = 2\nprint(x * 3)  # 6\n```',
    '```python\nprint(len("abc"))\n```\n\nOutput:\n```text\n3\n```',
    '```python\nnames = ["a"]\nprint(names)  # prints the list\n```',      # prose comment, not a value
    '```python\nfor i in range(2):\n    print(i)  # 0\n```',              # loop: mapping uncertain, not compared
])
def test_correct_or_uncomparable_output_claims_are_not_problems(answer):
    assert code_check.problems(answer, 'Explain') == []


def test_practice_expected_output_is_not_compared_with_the_starter():
    practice = SOLVED_PRACTICE.replace('for m in marks:\n    print(m * 2)\n', '')
    assert code_check.problems(practice, 'practice', mode='practice') == []


def test_unfenced_learner_code_is_extracted_and_checked():
    message = 'my code is wrong, append does nothing?\nnums = [1, 2]\nnums = nums.append(3)\nprint(nums)\nwhy None'
    assert code_check.unfenced_code(message) == 'nums = [1, 2]\nnums = nums.append(3)\nprint(nums)\n'
    assert code_check.learner_source(message) == 'unfenced'
    [result] = code_check.learner_results(message)
    assert result.executed and result.stdout == 'None\n'
    assert [f['kind'] for f in result.facts] == ['in_place_none']
    assert code_check.unfenced_code('I wrote a loop but it is wrong. Why?') is None
    assert code_check.learner_source('no code here') is None


def test_shadowed_or_redefined_functions_get_no_static_fact():
    plain = code_check.check('def add(a, b):\n    print(a + b)\nresult = add(2, 3)\nprint(result)')
    assert [f['kind'] for f in plain.facts] == ['no_return']
    shadowed = code_check.check('def add(a, b):\n    print(a + b)\nadd = lambda a, b: a + b\nresult = add(2, 3)')
    assert shadowed.facts == []
    twice = code_check.check('def f():\n    print(1)\ndef f():\n    return 2\nr = f()')
    assert twice.facts == []


def test_review_discloses_unfenced_extraction_and_missing_code(client, auth_headers, provider, monkeypatch):
    scripted(provider, monkeypatch, '**What happens:** append returns None.\n**Hint:** call it on its own line.\n'
                                    '**Try again:** rerun it.')
    response, _ = send(client, auth_headers, 'My code is wrong:\nnums = [1, 2]\nnums = nums.append(3)\nprint(nums)')
    body = response.json()
    assert meta(body)['learner_code_source'] == 'unfenced'
    assert 'extracted the Python lines' in body['content'] and '```' not in body['content'].split('**Try again:**')[1]
    assert meta(body)['learner_code'][0]['executed'] is True


# --- 6. cold model availability -------------------------------------------------------------------
from fastapi import HTTPException  # noqa: E402
from app.api.v1 import mentor as mentor_api  # noqa: E402
from app.services import mentor_warmup  # noqa: E402


class Residency:
    """Adds engine residency to the fake provider: `loaded` lists the models the engine has in memory."""
    def __init__(self, fake, loaded):
        fake.model = 'qwen2.5:3b'
        fake.loaded_models = lambda timeout=2.0: loaded
        fake.health = lambda timeout=3.0: {'state': 'ok'}
        fake.load_models = lambda timeout: None


@pytest.fixture
def warm_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(mentor_warmup, 'start', lambda provider: calls.append(provider) or True)
    return calls


def test_status_reports_a_cold_model_and_starts_loading_it(client, auth_headers, provider, warm_calls, monkeypatch):
    Residency(provider, ['nomic-embed-text:latest'])
    monkeypatch.setattr(mentor_api, 'configuration_status', lambda: (provider, None))
    monkeypatch.setitem(mentor_warmup._state, 'warming', True)
    body = client.get(PATH + '/status', headers=auth_headers).json()
    assert body['model_state'] == 'loading' and 'cold start' in body['message'] and body['ready'] is True
    assert warm_calls == [provider]


def test_status_reports_a_loaded_model(client, auth_headers, provider, warm_calls, monkeypatch):
    Residency(provider, ['qwen2.5:3b', 'nomic-embed-text:latest'])
    monkeypatch.setattr(mentor_api, 'configuration_status', lambda: (provider, None))
    body = client.get(PATH + '/status', headers=auth_headers).json()
    assert body['model_state'] == 'loaded' and 'cold' not in body['message'] and warm_calls == []


def test_timeout_during_a_cold_load_is_an_explicit_503_with_retry_after(
        client, auth_headers, provider, warm_calls, monkeypatch):
    Residency(provider, [])
    scripted(provider, monkeypatch, HTTPException(504, 'The local AI model did not answer within 60 seconds.'))
    response, _ = send(client, auth_headers, 'What is a variable?')
    assert response.status_code == 503 and response.headers['Retry-After'] == str(mentor_warmup.RETRY_AFTER)
    assert 'still loading (cold start)' in response.json()['detail'] and warm_calls == [provider]


def test_timeout_on_a_warm_model_is_still_a_504(client, auth_headers, provider, warm_calls, monkeypatch):
    Residency(provider, ['qwen2.5:3b'])
    scripted(provider, monkeypatch, HTTPException(504, 'The local AI model did not answer within 60 seconds.'))
    response, _ = send(client, auth_headers, 'What is a variable?')
    assert response.status_code == 504 and warm_calls == []


def test_a_successful_cold_answer_is_marked_and_the_budget_is_unchanged(client, auth_headers, provider, warm_calls,
                                                                         monkeypatch):
    Residency(provider, [])
    scripted(provider, monkeypatch, 'A variable is a name for a value.')
    response, _ = send(client, auth_headers, 'What is a variable?')
    assert response.status_code == 201 and meta(response.json())['cold_start'] is True
    # The accepted answer budget is not raised to absorb cold loads (backend/.env and .env.example: 60 s).
    import pathlib as _p
    for name in ('.env.example',):
        assert 'MENTOR_TIMEOUT=60' in (_p.Path(__file__).resolve().parents[1] / name).read_text(encoding='utf-8')
    assert 'TIMEOUT' not in [n for n in dir(mentor_warmup) if n.startswith('MENTOR')]


def test_warm_up_runs_once_at_a_time_and_records_failures(monkeypatch):
    import threading
    gate, finished = threading.Event(), threading.Event()

    class Slow:
        def load_models(self, timeout):
            gate.wait(5)
            finished.set()
            raise OSError('engine down')
    monkeypatch.setitem(mentor_warmup._state, 'warming', False)
    slow = Slow()
    assert mentor_warmup.start(slow) is True and mentor_warmup.start(slow) is False
    gate.set()
    assert finished.wait(5)
    for _ in range(50):
        if not mentor_warmup.state()['warming']:
            break
        time.sleep(0.05)
    assert mentor_warmup.state()['warming'] is False and mentor_warmup.state()['last_error'] == 'OSError'
    assert mentor_warmup.start(object()) is False                  # cannot load models


def test_warm_up_can_be_disabled(monkeypatch):
    monkeypatch.setenv('MENTOR_WARMUP', 'disabled')
    assert mentor_warmup.startup() is False


def test_residency_is_unknown_when_the_engine_cannot_say(provider):
    assert mentor_warmup.resident(provider) is None                 # no /api/ps on this provider

    def broken(timeout=2.0):
        raise OSError('down')
    provider.model, provider.loaded_models = 'qwen2.5:3b', broken
    assert mentor_warmup.resident(provider) is None


# --- 7. execution hardening -------------------------------------------------------------------------
@pytest.mark.parametrize('env,mode', [
    ({}, 'disabled'),                                                            # unset environment fails closed
    ({'APP_ENV': 'development'}, 'restricted'),
    ({'MENTOR_CODE_EXECUTION': 'disabled'}, 'disabled'),
    ({'APP_ENV': 'production'}, 'disabled'),                                     # production default: off
    ({'APP_ENV': 'production', 'MENTOR_CODE_EXECUTION': 'restricted'}, 'disabled'),   # no acknowledgement
    ({'APP_ENV': 'production', 'MENTOR_CODE_EXECUTION_ACK': code_check.PRODUCTION_ACK}, 'disabled'),
    ({'APP_ENV': 'production', 'MENTOR_CODE_EXECUTION': 'restricted',
      'MENTOR_CODE_EXECUTION_ACK': code_check.PRODUCTION_ACK}, 'disabled'),
    ({'APP_ENV': 'production', 'MENTOR_CODE_EXECUTION': 'disabled',
      'MENTOR_CODE_EXECUTION_ACK': code_check.PRODUCTION_ACK}, 'disabled'),
])
def test_execution_mode_is_off_in_production_even_when_acknowledged(monkeypatch, env, mode):
    for name in ('APP_ENV', 'MENTOR_CODE_EXECUTION', 'MENTOR_CODE_EXECUTION_ACK'):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert code_check.execution_mode()[0] == mode


def test_production_default_compiles_but_never_runs(monkeypatch):
    monkeypatch.delenv('MENTOR_CODE_EXECUTION', raising=False)
    monkeypatch.setenv('APP_ENV', 'production')
    result = code_check.check('print(40 + 2)  # production-probe')
    assert result.compiled and not result.executed and result.skipped == 'execution disabled'
    bad = code_check.check('for i in range(3):\nprint(i)')
    assert not bad.compiled and bad.exception == 'IndentationError'          # static checks still apply


def test_readiness_reports_the_execution_mode_without_secrets(client, monkeypatch):
    monkeypatch.setenv('APP_ENV', 'production')
    monkeypatch.delenv('MENTOR_CODE_EXECUTION', raising=False)
    body = client.get('/health/ready').json()
    assert body['checks']['mentor_code_execution'] == 'disabled'


def test_output_is_capped_while_it_is_produced():
    started = time.monotonic()
    result = code_check.check('while True:\n    print("x" * 100)')
    assert result.executed and result.exception == 'OutputLimitExceeded'
    assert len(result.stdout) <= code_check.MAX_OUTPUT and time.monotonic() - started < code_check.TIMEOUT_SECONDS


def test_concurrent_checks_are_capped_and_overflow_is_reported_busy(monkeypatch):
    import threading
    monkeypatch.setattr(code_check, '_SLOTS', threading.BoundedSemaphore(1))
    monkeypatch.setattr(code_check, 'SLOT_WAIT_SECONDS', 0.05)
    code_check._SLOTS.acquire()                       # another request holds the only slot
    try:
        result = code_check.check('print(7 * 6)  # slot-probe')
        assert not result.executed and result.skipped == 'checker busy'
    finally:
        code_check._SLOTS.release()
    assert code_check.check('print(7 * 6)  # slot-probe').stdout == '42\n'


# --- 2. Hindi/Hinglish teaching defects observed on 25 Nov ------------------------------------------
from app.services import mentor_language_quality as lq  # noqa: E402


@pytest.mark.parametrize('sentence', [
    'Yahan `range(3)` 0 se 3 tak values deta hai.',                    # the observed off-by-one
    '`range(3)` ki values 0, 1, 2, 3 hoti hain.',
    'The loop over range(5) goes up to 5.',
    '`range(1, 4)` 1 से 4 तक गिनता है।',
])
def test_range_end_claims_are_removed_and_corrected(sentence):
    found = []
    assert g.drop_sentences(sentence, lq.range_checker(found))[1] == 1
    note = lq.range_note(found, 'hinglish')
    assert 'shamil nahi hota' in note and ('0, 1, 2' in note or '1, 2, 3' in note or '0, 1, 2, 3, 4' in note)


@pytest.mark.parametrize('sentence', [
    '`range(3)` 0 se 2 tak values deta hai.',
    '`range(3)` 3 se pehle ruk jaata hai.',
    'The loop over range(5) runs 5 times.',
    '`range(3)` loop 3 baar chalata hai.',
    'range(10) stops before 10, so the last value is 9.',
])
def test_correct_range_explanations_are_kept(sentence):
    assert g.drop_sentences(sentence, lq.range_checker([]))[1] == 0


def test_circular_definition_and_missing_core_idea_are_problems():
    circular = 'For loop ek loop hota hai jo loop karta hai. Example dekho.'
    assert lq.problems(circular, 'loop') == [
        'circular definition (the first sentence defines "loop" with the same word; say what it does)',
        'the explanation misses the core idea of loop']
    registry = 'Recursion में functions को एक registry में दर्ज किया जाता है।'
    assert lq.problems(registry, 'recursion') == ['the explanation misses the core idea of recursion']
    good = 'Recursion में function खुद को छोटे input के साथ call करता है। Base case पर यह रुकता है।'
    assert lq.problems(good, 'recursion') == []
    assert lq.problems('Loop ek kaam ko baar-baar chalata hai.', 'loop') == []


def test_concept_detection_is_single_topic_and_follows_a_re_explanation():
    assert lq.concept_for('Recursion kya hai?') == 'recursion'
    assert lq.concept_for('Python mein for loop kya hota hai?') == 'loop'
    assert lq.concept_for('List aur dictionary mein kya fark hai?') is None          # two concepts: no claim
    assert lq.concept_for('Write a loop that sums a list') is None                    # not a concept question
    history = [type('M', (), {'role': 'user', 'content': 'Loop kya hai?'})()]
    assert lq.concept_for('Samjha nahi, dobara samjhao.', history) == 'loop'


def test_core_note_is_added_only_when_the_idea_is_still_missing():
    assert lq.core_note('Recursion ek registry hai.', 'recursion', 'hi').startswith('मुख्य बात: recursion में function खुद को')
    assert lq.core_note('A function that calls itself.', 'recursion', 'en') is None
    assert lq.language_note('hinglish', 'failed').startswith('_Note: is baar') and lq.language_note('hinglish', 'ok') is None


def test_pipeline_rewrites_a_circular_definition_and_keeps_the_better_rewrite(client, auth_headers, provider, monkeypatch):
    calls = scripted(provider, monkeypatch, 'For loop ek loop hota hai jo loop karta hai. Bas itna samjho.',
                     'Loop ek kaam ko baar-baar chalata hai, har item ke liye ek baar. Isse code chhota rehta hai.')
    response, _ = send(client, auth_headers, 'Python mein for loop kya hota hai?', language='hinglish')
    body = response.json()
    assert len(calls) == 2 and 'circular definition' in calls[1][-1]['content']
    assert body['content'].startswith('Loop ek kaam ko baar-baar') and meta(body)['concept'] == 'loop'
    assert meta(body)['quality_check']['rewrite_used'] is True


def test_pipeline_adds_the_core_idea_and_range_fact_when_the_rewrite_fails(client, auth_headers, provider, monkeypatch):
    wrong = 'Recursion mein functions ek registry mein record hote hain. Yahan `range(3)` 0 se 3 tak chalta hai. Aage padho.'
    scripted(provider, monkeypatch, wrong)
    response, _ = send(client, auth_headers, 'Recursion kya hai?', language='hinglish')
    body = response.json()
    checks = meta(body)['validation']
    assert body['content'].startswith('Core idea: recursion mein function khud ko')
    assert '0 se 3 tak' not in body['content'] and 'Verified: `range(3)` se 0, 1, 2 milte hain' in body['content']
    assert checks['sentences_removed']['range_claims'] == 1 and checks['core_idea_note'] == 'recursion'
