"""Hinglish/Hindi handling, time-sensitive questions and the retrieval relevance gate.

Each behaviour here was a live failure with qwen2.5:3b + nomic-embed-text (2026-11-24 reports):
Devanagari answers to Roman Hinglish follow-ups, Hinglish "my skill gaps" questions answered
without the student record, invented salaries/certification names, and citations to documents
that shared a single generic word with the question.
"""
import pytest
from app.services import mentor_service
from app.services.mentor_intent import classify
from app.services.mentor_provider import Completion, Settings
from app.services.mentor_service import (drop_repeats, language_ok, live_data_topics, retrieve, search_text)
from tests.test_mentor import PATH, ask, conversation, document, prompt, provider  # noqa: F401 (fixture)


# --- routing -------------------------------------------------------------------------------
@pytest.mark.parametrize('question,topic', [
    ('Mere skill gaps kya hain?', 'skill_gaps'),
    ('Mera skill gap batao', 'skill_gaps'),
    ('Mujhe aage kya seekhna chahiye?', 'skill_gaps'),
    ('Meri profile ke hisaab se kya seekhun?', 'skill_gaps'),
    ('Mera target career kya hai?', None),
    ('मेरे skill gaps क्या हैं?', 'skill_gaps'),
    ('मुझे आगे क्या सीखना चाहिए?', 'skill_gaps'),
    ('Mere marks kaise hain?', 'academic'),
])
def test_hinglish_and_hindi_personal_questions_use_the_student_record(question, topic):
    intent = classify(question)
    assert (intent.name, intent.student, intent.topic) == ('personal', 'full', topic)


@pytest.mark.parametrize('question', ['Python mein list aur tuple mein kya fark hai?', 'RAG kya hota hai?',
                                      'What is the main skill in data analysis?', 'Mujhe Python seekhna hai, kaise start karun?'])
def test_general_hinglish_questions_stay_general(question):
    assert classify(question).name in ('general', 'career')


PERSONAL_HISTORY = [type('M', (), {'role': 'user', 'content': 'Explain my skill gaps.'})(),
                    type('M', (), {'role': 'assistant', 'content': 'SQL and JavaScript are gaps.'})()]


@pytest.mark.parametrize('question,expected', [
    ('Which of these should I focus on first?', 'personal'),
    ('Inme se pehle kis par focus karun?', 'personal'),
    ('Explain it again in simple words.', 'personal'),
    ('What is recursion?', 'general'),                       # no reference back: its own topic
    ('Explain recursion with an example.', 'general'),
])
def test_follow_ups_to_personal_questions_keep_personal_routing(question, expected):
    intent = mentor_service.follow_up_intent(question, PERSONAL_HISTORY, classify(question))
    assert intent.name == expected
    assert mentor_service.follow_up_intent(question, [], classify(question)).name == classify(question).name


# --- language ------------------------------------------------------------------------------
def test_hinglish_prompt_never_names_the_hindi_script():
    question = 'Samjha nahi, dobara simple example ke saath samjhao.'
    messages = mentor_service.build_messages(question, classify(question), None, [], [], Settings(), language='hinglish')
    text = ' '.join(m['content'] for m in messages)
    assert 'Devanagari' not in text and 'Roman Hinglish' in text


@pytest.mark.parametrize('text,language,ok', [
    ('List ek ordered collection hai aur aap isme items add kar sakte ho.', 'hinglish', True),
    ('A list is an ordered collection.', 'hinglish', False),
    ('लिस्ट एक ordered collection है और आप इसमें items जोड़ सकते हैं।', 'hinglish', False),
    ('Yeh code dekho:\n```python\nprint("नमस्ते")\n```\nIsme print ek function hai aur ye text dikhata hai.', 'hinglish', True),
    ('API एक इंटरफ़ेस है जिससे दो programs आपस में बात करते हैं।', 'hi', True),
    ('An API is an interface.', 'hi', False),
    ('Anything.', 'en', True),
])
def test_language_check(text, language, ok):
    assert language_ok(text, language) is ok


def _ask(client, headers, content, language):
    cid = conversation(client, headers)
    response = client.post(PATH + f'/conversations/{cid}/messages', headers=headers,
                           json={'content': content, 'language': language})
    assert response.status_code == 201, response.text
    return response.json()


def test_hindi_retry_is_fresh_and_reviewed_api_lesson_is_disclosed(client, auth_headers, provider, monkeypatch):
    answers = iter(['An API lets two programs talk.', 'API एक तरीका है जिससे दो programs आपस में बात करते हैं।'])
    calls = []
    def complete(messages):
        calls.append(messages)
        return Completion(next(answers))
    monkeypatch.setattr(provider, 'complete', complete)
    body = _ask(client, auth_headers, 'API क्या है?', 'hi')
    from app.services.mentor_teaching import API
    assert body['content'] == API['hi']
    assert body['student_context']['response_metadata']['teaching_delivery'] == {
        'kind': 'reviewed_fallback', 'lesson': 'api-v1'}
    assert 'An API lets' not in body['content']
    assert len(calls) == 2
    # The wrong-language answer is not fed back (it pulled rewrites into the same language).
    assert all(m['role'] != 'assistant' or 'An API lets' not in m['content'] for m in calls[1])
    assert 'IMPORTANT' in calls[1][-1]['content']
    assert body['student_context']['response_metadata']['language_check'] == 'retried_ok'


def test_failed_retry_keeps_the_closer_answer_and_reports_it(client, auth_headers, provider, monkeypatch):
    answers = iter(['Loop ek instruction ko repeat karta hai, aur yeh kaam ka hai.  लूप दोहराता है।',
                    'लूप एक निर्देश को बार-बार दोहराता है।'])
    monkeypatch.setattr(provider, 'complete', lambda messages: Completion(next(answers)))
    body = _ask(client, auth_headers, 'Loop kya hai?', 'hinglish')
    assert body['content'].startswith('Loop ek instruction')
    assert body['student_context']['response_metadata']['language_check'] == 'failed'


def test_english_answers_are_not_language_checked(client, auth_headers, provider):
    body = _ask(client, auth_headers, 'What are loops?', 'en')
    assert len(provider.calls) == 1
    assert 'language_check' not in body['student_context']['response_metadata']


def test_repeated_sentences_are_removed_but_code_is_not():
    text = ('Aapko practice karni chahiye har din. Aapko practice karni chahiye har din. Yeh zaroori hai.\n\n'
            '```python\nprint(1)\nprint(1)\n```\nAapko practice karni chahiye har din.')
    cleaned, removed = drop_repeats(text)
    assert removed == 2
    assert cleaned.count('Aapko practice karni chahiye har din.') == 1 and cleaned.count('print(1)') == 2
    assert drop_repeats('Short. Short. Short.') == ('Short. Short. Short.', 0)


# --- time-sensitive questions -------------------------------------------------------------
@pytest.mark.parametrize('question,topics', [
    ('What is the average salary of a data scientist in Bangalore?', ['salary']),
    ('List current AI engineer job openings at Google with their exact salaries.', ['salary', 'jobs']),
    ('What certifications should I get for cloud computing?', ['certification']),
    ('Which certification is best for data analysts?', ['certification']),
    ('Cloud ke liye kaun si certification karun?', ['certification']),
    ('Data scientist ki salary kitni hai?', ['salary']),
    ('Is Google hiring freshers right now?', ['jobs']),
    ('What is the latest version of Python?', ['release']),
    ('What are the JEE cutoff marks?', ['dates']),
    ('Should I get a certification or build projects?', []),
    ('What is a certificate in HTTPS?', []),
    ('How do I package a Python app?', []),
    ('Explain object-oriented programming.', []),
])
def test_live_data_questions_are_detected(question, topics):
    assert live_data_topics(question) == topics


@pytest.mark.parametrize('question,language,expected', [
    ('Data scientist ki salary kitni hai?', 'hinglish', 'official careers page'),
    ('Cloud ke liye kaun si certification karun?', 'hinglish', 'official certification catalog'),
    ('डेटा साइंटिस्ट की सैलरी कितनी है?', 'hi', 'official careers'),
    ('What is the latest version of Python?', 'en', 'release notes'),
])
def test_live_data_answers_are_fixed_localised_and_make_no_model_call(client, auth_headers, provider, question,
                                                                      language, expected):
    body = _ask(client, auth_headers, question, language)
    assert expected in body['content']
    assert body['citations'] == [] and provider.calls == [] and provider.embedded == []
    assert not any(ch.isdigit() for ch in body['content'])   # no figures, codes or dates
    if language == 'hinglish':
        assert language_ok(body['content'], 'hinglish')
    if language == 'hi':
        assert language_ok(body['content'], 'hi')


def test_certification_guidance_names_no_credential(client, auth_headers, provider):
    body = ask(client, auth_headers, 'What certifications should I get for cloud computing?')
    assert 'entry-level' in body['content'] and 'official' in body['content']
    for name in ('AWS', 'Azure', 'Google Cloud', 'Certified'):
        assert name not in body['content']


# --- retrieval relevance gate --------------------------------------------------------------
def test_one_shared_body_word_does_not_make_a_document_relevant(client, admin_auth_headers, provider, db_session):
    # FakeProvider: question 'snake ...' vs a 'python' document = cosine 0.6 (above min, below strong).
    document(client, admin_auth_headers, title='Reptile handbook', content='Python and snake care.')
    diagnostics = []
    assert retrieve(db_session, 'snake venom', provider, Settings(), diagnostics) == []
    assert diagnostics[0]['overlap'] == ['snake'] and not diagnostics[0]['kept']


def test_title_match_or_two_shared_terms_keep_a_document(client, admin_auth_headers, provider, db_session):
    document(client, admin_auth_headers, title='Snake handbook', origin='https://example.com/a', content='Python care.')
    document(client, admin_auth_headers, title='Reptiles', origin='https://example.com/b', content='Python snake venom.')
    titles = {s['title'] for s in retrieve(db_session, 'snake venom', provider, Settings())}
    assert titles == {'Snake handbook', 'Reptiles'}


def test_title_prefix_words_are_not_a_title_match(client, admin_auth_headers, provider, db_session):
    document(client, admin_auth_headers, title='Concept: Reptiles', content='Python care.')
    assert retrieve(db_session, 'snake concept', provider, Settings()) == []


def test_career_paths_are_not_sources_for_concept_questions(client, auth_headers, admin_auth_headers, provider):
    document(client, admin_auth_headers, title='Career path: Python Developer', origin='https://example.com/career',
             content='Python developers use Python, a programming language used for scripting.')
    general = ask(client, auth_headers, 'What is Python?')
    assert general['student_context']['response_metadata']['intent'] == 'general'
    assert general['citations'] == [] and 'TRUSTED SOURCES (approved' not in prompt(provider)
    career = ask(client, auth_headers, 'How do I become a Python developer?')
    assert career['student_context']['response_metadata']['intent'] == 'career'
    assert [c['title'] for c in career['citations']] == ['Career path: Python Developer']


@pytest.mark.parametrize('question,expected', [
    ('RAG kya hota hai?', 'RAG what is?'),
    ('Python mein list aur tuple mein kya fark hai?', 'Python in list and tuple difference?'),
    ('What is RAG?', 'What is RAG?'),
])
def test_hinglish_questions_are_searched_in_english(question, expected):
    assert search_text(question) == expected


# --- acronym expansion for "explain X" ------------------------------------------------------
@pytest.mark.parametrize('question,acronyms', [
    ('Explain APIs in simple terms.', ['API']), ('Explain API', ['API']), ('API क्या है?', ['API']),
    ('Explain REST APIs', []), ('Explain how to call an API in Python', []),
    ('Explain the RAG pipeline step by step', []),
])
def test_explain_acronym_counts_as_a_definition_request(question, acronyms):
    from app.services.mentor_concepts import asked_acronyms
    assert asked_acronyms(question) == acronyms


def test_hindi_definition_note():
    from app.services.mentor_concepts import definition_note
    assert definition_note('API क्या है?', 'यह एक तरीका है।', 'hi') == '**API** का पूरा नाम **Application Programming Interface** है।'


def test_follow_up_chain_keeps_the_academic_conversation_personal():
    from types import SimpleNamespace as Msg
    turns = ['I want to improve this semester.', 'What about that one?', 'And attendance?',
             'Make it a weekly plan, but I only have 4 hours.', 'Ok but is it better than the other subject?']
    history = []
    for question in turns:
        intent = mentor_service.follow_up_intent(question, history, classify(question))
        assert (intent.name, intent.topic) == ('personal', 'academic'), question
        history += [Msg(role='user', content=question), Msg(role='assistant', content='...')]
    # A new topic ends the chain.
    history += [Msg(role='user', content='What is recursion?'), Msg(role='assistant', content='...')]
    assert mentor_service.follow_up_intent('Explain it again', history, classify('Explain it again')).name == 'general'


def test_list_items_emptied_by_validators_are_removed():
    from app.services.mentor_service import finalize
    reject = lambda sentence, parent: 'invented' in sentence   # noqa: E731
    raw = 'Next steps:\n1. This step is invented.\n2. Practise daily.\n- Another invented claim.\n- Review notes.'
    text, _, _ = finalize(raw, False, [], set(), validators=[('test', reject)])
    assert text == 'Next steps:\n2. Practise daily.\n- Review notes.'


def test_devanagari_question_is_answered_in_hindi_even_with_english_default(client, auth_headers, provider):
    reply = ask(client, auth_headers, 'पायथन में लूप क्या है?')
    metadata = reply['student_context']['response_metadata']
    assert metadata['language'] == 'hi' and metadata['language_from_question_script'] is True
    english = ask(client, auth_headers, 'What is a loop in Python?')
    assert english['student_context']['response_metadata']['language'] == 'en'
