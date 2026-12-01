"""Beginner Python facts (executed against the interpreter), the exception-claim validator,
answer-cleanup heuristics and practice-task structure. Only fixed, trusted snippets are executed."""
import builtins
import pytest
from app.services import mentor_python_facts as facts
from app.services import mentor_service as service
from app.services import mentor_teaching as teaching


@pytest.mark.parametrize('rule', facts.RULES, ids=lambda r: r.key)
def test_every_fact_matches_the_real_interpreter(rule):
    expected = getattr(builtins, rule.right)
    with pytest.raises(expected):
        exec(rule.snippet, {})


@pytest.mark.parametrize('rule', facts.RULES, ids=lambda r: r.key)
def test_every_correction_names_the_real_exception_in_every_language(rule):
    for language in ('en', 'hinglish', 'hi'):
        assert rule.right in rule.note[language]


@pytest.mark.parametrize('snippet,error', [
    ('items = [1, 2]\nitems = items.append(3)\nitems.append(4)', AttributeError),  # append returned None
    ('nums = [1, 2]\nnums[2]', IndexError),
    ('total = "Total: " + 5', TypeError),
    ('age = int("twenty")', ValueError),
    ('scores = {"a": 1}\nscores["b"]', KeyError),
    ('print(undefined_name)', NameError),
    ('1 / 0', ZeroDivisionError),
])
def test_beginner_error_programs(snippet, error):
    with pytest.raises(error):
        exec(snippet, {'print': lambda *a: None})


def test_beginner_programs_with_expected_output():
    out = []
    env = {'print': lambda *a: out.append(' '.join(map(str, a)))}
    exec('original = (10, 20)\nedited = list(original)\nedited.append(30)\nprint(original)\nprint(edited)', env)
    exec('point = ([1], 2)\npoint[0].append(3)\nprint(point)', env)
    exec('for i in range(3):\n    print(i * i)', env)
    exec('def add(a, b):\n    print(a + b)\nprint(add(2, 3))', env)   # prints 5 then None: no return
    assert out == ['(10, 20)', '[10, 20, 30]', '([1, 3], 2)', '0', '1', '4', '5', 'None']


@pytest.mark.parametrize('sentence,key', [
    ("tuple.append(3) raises TypeError: 'tuple' object does not support item assignment.", 'tuple-method'),
    ('Calling append on a tuple gives a TypeError because tuples are immutable.', 'tuple-method'),
    ('Tuple par t.append(3) karne se TypeError aata hai.', 'tuple-method'),
    ('Writing t[0] = 3 on a tuple raises AttributeError.', 'tuple-item-assignment'),
    ('Accessing a missing key in a dictionary raises IndexError.', 'dict-missing-key'),
    ('int("abc") raises a TypeError because abc is not a number.', 'int-parse'),
])
def test_wrong_exception_claims_are_rejected(sentence, key):
    found = []
    assert facts.checker(found)(sentence) is True
    assert [r.key for r in found] == [key]


@pytest.mark.parametrize('sentence', [
    "t.append(3) raises AttributeError because a tuple has no append method.",
    "t[0] = 3 raises TypeError: 'tuple' object does not support item assignment.",
    'Tuples have no append method, and t[0] = 3 raises TypeError.',   # ambiguous: both operations
    'A list supports append; a tuple does not.',
    'Accessing a missing key in a dictionary raises KeyError.',
    'Point ke 0 index ki value change karne se TypeError aata hai.',
])
def test_correct_or_unrelated_sentences_are_kept(sentence):
    assert facts.checker([])(sentence) is False


def test_pipeline_replaces_a_wrong_tuple_explanation(monkeypatch):
    from app.services import mentor_grounding as grounding
    found = []
    text, removed = grounding.drop_sentences(
        'Tuples are immutable. Calling t.append(3) raises TypeError because tuples cannot change.',
        facts.checker(found))
    assert removed == 1 and 'TypeError because' not in text and 'immutable' in text
    assert 'AttributeError' in facts.correction(found, 'en')


def test_word_loops_collapse_but_hindi_reduplication_stays():
    text, count = service.collapse_word_runs('Aapko aapko aapko Python practice karna hai. Alag alag examples dekho. धीरे धीरे सीखो.')
    assert text.startswith('Aapko Python') and 'Alag alag' in text and 'धीरे धीरे' in text and count == 1
    assert service.collapse_word_runs('```python\nx x x\n```')[1] == 0


def test_near_repeats_are_dropped_but_different_skills_are_kept():
    loop = ('Aapko Python aur SQL ke liye practice karna hoga aur 4 level ke liye reassess karna hoga. '
            'Jaise aapko Python aur SQL ke liye practice karna hoga, 4 level ke liye reassess karna hoga.')
    assert service.drop_near_repeats(loop)[1] == 1
    skills = 'Practice Python every day with small exercises to reach level 4. Practice SQL every day with small exercises to reach level 4.'
    assert service.drop_near_repeats(skills)[1] == 0


def test_parallel_catalog_bullets_for_different_skills_are_kept():
    # Regression (live eval 2026-11-24 19:13): the SQL bullet was dropped as a "near repeat" of the
    # JavaScript bullet because the skill name is the first word of the line.
    answer = ('The Web Developer career path on Trialshopy requires the following skills:\n\n'
              '- JavaScript (Software development): level 4 of 5, importance weight 0.50\n'
              '- SQL (Software development): level 4 of 5, importance weight 0.50\n'
              '- Python (Software development): level 4 of 5, importance weight 0.50\n'
              '1. React (Web development): level 3 of 5, importance weight 0.25\n'
              '2. Python (Web development): level 3 of 5, importance weight 0.25')
    text, removed = service.drop_near_repeats(answer)
    assert removed == 0 and text == answer
    assert service.drop_near_repeats('SQL is required at level 4 of 5 for this career path. '
                                     'JavaScript is required at level 4 of 5 for this career path.')[1] == 0
    # A genuinely duplicated bullet (same item, reworded) is still removed.
    dup = ('- SQL (Software development): level 4 of 5, importance weight 0.50\n'
           '- SQL (Software development) at level 4 of 5, importance weight 0.50')
    assert service.drop_near_repeats(dup)[1] == 1


def test_follow_up_that_repeats_the_previous_answer_is_detected():
    first = ('List mutable hai, aap list mein items add kar sakte ho, remove kar sakte ho ya change kar sakte ho. '
             'Tuple immutable hai, aap tuple mein items change nahi kar sakte ya remove nahi kar sakte.')
    again = ('Iska matlab hai ki list mutable hai, aap list mein items add kar sakte ho, remove kar sakte ho ya change kar sakte ho. '
             'Tuple immutable hai, aap tuple mein items change nahi kar sakte, remove nahi kar sakte.')
    fresh = 'Socho ek shopping list: usme naya item likh sakte ho. Tuple ek printed ticket jaisa hai jise badal nahi sakte.'
    assert service.repeated_share(again, first) >= 0.4
    assert service.repeated_share(fresh, first) == 0.0
    assert any('repeats the previous answer' in p for p in service.quality_problems(again, None, first))


def test_dangling_label_is_removed():
    assert service.drop_dangling_label('Use == to compare.\n\nReference:') == ('Use == to compare.', 1)
    assert service.drop_dangling_label('Steps:\n1. Do it.')[1] == 0


@pytest.mark.parametrize('question,mode', [
    ('Give me a practice exercise on Python dictionaries.', 'practice'),
    ('Loops par ek practice question do.', 'practice'),
    ('मुझे एक अभ्यास दीजिए', 'practice'),
    ('What are Python best practices?', None),
    ('My code prints None, why?\n```python\nx = [1].append(2)\nprint(x)\n```', 'review'),
    ('Mera code hai: items = items.append(3). Galti samjhao.', 'review'),
    ('What is a loop?', None),
])
def test_teaching_mode_detection(question, mode):
    assert teaching.teaching_mode(question) == mode


def test_practice_structure_is_checked():
    complete = ('**Task:** Count words.\n\n**Starter code:**\n```python\ntext = "a b a"\n# your code here\n```\n'
                '**Expected output:**\n```text\n{\'a\': 2, \'b\': 1}\n```\n**Edge case:** "" gives {}.\n**Hint:** use a dict.')
    assert teaching.format_problems(complete, 'practice') == []
    assert set(teaching.format_problems('Write a loop that prints 1 to 5.', 'practice')) == {
        'no starter code block', 'no expected output', 'no hint', 'no edge case'}
    assert 'reveals a solution' in teaching.format_problems(complete + '\n**Solution:**\n```python\nx\n```', 'practice')
    assert teaching.format_problems('I ran your code and it works.', 'review') == ['no hint', 'claims execution']
