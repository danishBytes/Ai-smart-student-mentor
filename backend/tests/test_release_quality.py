"""Regressions from the November 27 release review."""
import pytest
from app.services import mentor_grounding as grounding, mentor_language_quality as language
from app.services import mentor_code_check as checker
from tests.test_mentor_grounding import REPORT
from tests.test_mentor import provider  # noqa: F401
from tests.test_mentor_quality_phase import scripted, send


@pytest.mark.parametrize('sentence', [
    'Python abhi assess nahi hua hai.',
    'Python ka assessment abhi nahi hua hai.',
    'Python अभी मापा नहीं गया है।',
])
def test_assessed_skill_cannot_be_called_unassessed(sentence):
    assert grounding.skill_checker(REPORT)(sentence, '')


def test_unknown_skill_still_can_be_described_as_unassessed():
    assert not grounding.skill_checker(REPORT)('JavaScript abhi assess nahi hua hai.', '')


def test_broken_loop_is_replaced_instead_of_published(client, auth_headers, provider, monkeypatch):
    scripted(provider, monkeypatch, 'A loop repeats instructions.\n```python\nfor i in range(3):\nprint(i)\n```')
    response, _ = send(client, auth_headers, 'Explain a for loop')
    assert response.status_code == 201
    answer = response.json()['content']
    assert '\nprint(i)' not in answer
    assert checker.python_blocks(answer)
    assert checker.problems(answer) == []


def test_variable_translation_keeps_the_actual_concept_name():
    assert language.core_note('यह एक नाम है जिसमें मान रखते हैं।', 'variable', 'hi')


def test_dictionary_order_misstatement_is_replaced():
    assert language.core_note('A dictionary stores key-value pairs and is unordered.', 'dictionary')
