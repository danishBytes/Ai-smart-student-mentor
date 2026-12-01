"""Prompt and retrieval aids for small local models (qwen2.5:3b by default)."""
from types import SimpleNamespace
import pytest
from app.services import mentor_service
from app.services.mentor_intent import classify

HISTORY = [SimpleNamespace(role='user', content='What is a REST API?'),
           SimpleNamespace(role='assistant', content='A REST API is ...')]


@pytest.mark.parametrize('question', ['Explain that again with an example', 'What about GraphQL?',
                                      'I did not understand', 'samjha nahi, dobara samjhao', 'फिर से समझाइए',
                                      'Can you show me a code example of it?'])
def test_follow_ups_search_with_the_previous_question(question):
    assert mentor_service.retrieval_query(question, HISTORY) == 'What is a REST API?\n' + question


@pytest.mark.parametrize('question', ['Why is Python slow?', 'What is recursion?',
                                      'How do I use it in Django with authentication tokens?'])
def test_questions_with_their_own_topic_are_searched_as_asked(question):
    assert mentor_service.retrieval_query(question, HISTORY) == question


def test_follow_up_without_history_is_unchanged():
    assert mentor_service.retrieval_query('What about GraphQL?', []) == 'What about GraphQL?'


SETTINGS = SimpleNamespace(max_context=8000)
SOURCE = {'label': 'S1', 'title': 'Python Tutorial', 'origin': 'https://docs.python.org/3/tutorial/',
          'text': 'The official Python tutorial.'}


@pytest.mark.parametrize('language,expected', [(None, None), ('hinglish', 'English letters only'),
                                               ('hi', 'Devanagari')])
def test_prompt_ends_with_a_short_final_check(language, expected):
    question = 'What is recursion?'
    prompt = mentor_service.build_messages(question, classify(question), None, [], [], SETTINGS,
                                           language=language)[-1]['content']
    last = prompt.rsplit('\n\n', 1)[-1]
    assert last.startswith('FINAL CHECK') and 'Do not invent' in last and '[S#]' not in last
    assert prompt.index('STUDENT QUESTION') < prompt.index('FINAL CHECK')
    if expected:
        assert expected in last
    else:
        assert 'Hindi' not in last and 'Hinglish' not in last


def test_final_check_mentions_citations_only_when_sources_are_supplied():
    question = 'What does the Python tutorial cover?'
    prompt = mentor_service.build_messages(question, classify(question), None, [SOURCE], [], SETTINGS)[-1]['content']
    assert '[S#]' in prompt.rsplit('\n\n', 1)[-1]


def test_default_prompt_budget_fits_the_default_context_window():
    """System prompt + full context budget + answer must fit MENTOR_NUM_CTX (about 3 characters
    per token for English, a conservative estimate)."""
    from app.services.mentor_provider import Settings
    settings = Settings()
    prompt_chars = len(mentor_service.SYSTEM) + settings.max_context + 4000 + 1500  # + question, history, guidance
    assert prompt_chars / 3 + settings.max_tokens < settings.num_ctx
