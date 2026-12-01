"""AI Mentor: student statements about their own performance are checked against verified academic records.

Covers the open issue from the live evaluation (the model adopted "Since I am failing DSA" when DSA is a
strength), Hindi rendering of the computed record, invented Hindi subject names and the misleading
"complete your profile" text when academic records are not allowed.
"""
import pytest

from app.services import academic_service, consent_service, mentor_context, mentor_service
from app.services import mentor_grounding as g
from app.services.mentor_provider import Completion, Settings
from tests.test_academic_hardening import subject, two_marks

LINES = [
    'Data Structures and Algorithms (CS401): 79.2% (marks-weighted) over 4 assessments, status strength, trend stable, '
    'attendance 83.3%',
    'Database Management Systems (CS402): 87.7% (marks-weighted) over 4 assessments, status strength, trend stable',
    'Computer Networks (CS404): 55.5% (marks-weighted) over 4 assessments, status needs attention, trend declining, '
    'attendance 83.3%',
    'Discrete Mathematics (MA401): 33.7% (marks-weighted) over 4 assessments, status needs attention, trend declining',
    'Operating Systems (CS403): no marks recorded (not zero) over 0 assessments, status no assessment records, '
    'trend insufficient evidence',
]
FACTS = {'academic_records': {'Data source': 'Institution import (manual_import)', 'Subjects': LINES}}


def verdicts(question, facts=FACTS):
    result = g.check_premises(question, facts)
    return result and [(c['verdict'], c['subject']['code'] if c['subject'] else None) for c in result['claims']]


def test_subject_lines_parse_without_creating_facts():
    parsed = g.academic_subjects(FACTS)
    assert [s['code'] for s in parsed] == ['CS401', 'CS402', 'CS404', 'MA401', 'CS403']
    assert parsed[0]['percent'] == 79.2 and parsed[0]['attendance'] == 83.3 and parsed[0]['status'] == 'strength'
    assert parsed[4]['percent'] is None and parsed[4]['status'] == 'no assessment records'
    assert g.academic_subjects({'academic_records': 'Not available: not allowed'}) == []


@pytest.mark.parametrize('name, code, alias', [
    ('Data Structures and Algorithms', 'CS401', 'dsa'), ('Database Management Systems', 'CS402', 'dbms'),
    ('Operating Systems', 'CS403', 'os'), ('Computer Networks', 'CS404', 'network'),
    ('Discrete Mathematics', 'MA401', 'maths'), ('Discrete Mathematics', 'MA401', 'ma401'),
])
def test_subject_aliases(name, code, alias):
    assert alias in g.subject_aliases(name, code)


@pytest.mark.parametrize('question, expected', [
    ('Since I am failing DSA, what should I do?', [('contradicted', 'CS401')]),
    ("I'm failing Data Structures and Algorithms", [('contradicted', 'CS401')]),
    ('I am weak in DBMS', [('contradicted', 'CS402')]),
    ('I am failing discrete maths', [('consistent', 'MA401')]),
    ('I am failing Computer Networks', [('partly', 'CS404')]),          # 55.5 %: flagged, but not below 50
    ("I'm weak in networks", [('consistent', 'CS404')]),
    ("I'm topping discrete maths", [('contradicted', 'MA401')]),
    ('I am strong in DSA', [('consistent', 'CS401')]),
    ('I am failing operating systems', [('no_marks', 'CS403')]),
    ("I'm failing Chemistry", [('unmatched', None)]),
    ('I am weak in DBMS and networks', [('contradicted', 'CS402'), ('consistent', 'CS404')]),
    ('मैं DSA में फेल हो रहा हूँ, क्या करूँ?', [('contradicted', 'CS401')]),
    ('मैं networks में कमज़ोर हूँ', [('consistent', 'CS404')]),
])
def test_statements_are_compared_with_the_record(question, expected):
    assert verdicts(question) == expected


@pytest.mark.parametrize('question', ['Explain recursion', 'Which subject should I focus on?',
                                      "I'm good at explaining things, which subject is next?"])
def test_no_statement_no_check(question):
    assert not (g.check_premises(question, FACTS) or {}).get('claims')


@pytest.mark.parametrize('facts', [{'academic_records': 'Not available: the student has not allowed academic records to be used.'},
                                   {'academic_records': 'No academic records are available for this student.'}, {}])
def test_statements_without_records_are_unverifiable(facts):
    assert verdicts('Since I am failing DSA, what should I do?', facts) == [('unverifiable', None)]
    text = g.premise_text(g.check_premises('Since I am failing DSA, what should I do?', facts))
    assert 'cannot check' in text and 'self-reported' in text and '%' not in text


def test_contradiction_is_stated_by_the_application_with_record_values_only():
    premise = g.check_premises('Since I am failing DSA, what should I do?', FACTS)
    lead = g.academic_summary(FACTS, None, premise)
    assert 'does not show that you are failing Data Structures and Algorithms' in lead
    assert '79.2%' in lead and 'status strength' in lead
    hindi = g.academic_summary(FACTS, 'hi', g.check_premises('मैं DSA में फेल हो रहा हूँ', FACTS))
    assert 'आपका रिकॉर्ड यह नहीं दिखाता' in hindi and '79.2%' in hindi
    instruction = g.premise_prompt(premise)
    assert 'CONTRADICTS' in instruction and 'Do not agree' in instruction and '79.2' not in instruction


@pytest.mark.parametrize('sentence', [
    'Here are some steps to address your failing grade in Data Structures and Algorithms.',
    'Since you are failing DSA, start with arrays.',
    'Your weakness in DSA means you should revise trees.',
])
def test_sentences_adopting_a_contradicted_premise_are_removed(sentence):
    premise = g.check_premises('Since I am failing DSA, what should I do?', FACTS)
    text, removed = g.drop_sentences(sentence + ' Practise two problems a day.', g.premise_checker(premise))
    assert removed == 1 and text == 'Practise two problems a day.'


@pytest.mark.parametrize('sentence', [
    'Your record shows you are not failing DSA.',
    'You mentioned feeling that you are failing DSA, which is a real concern.',
    'Discrete Mathematics is where you are failing to reach 50%.',      # true: MA401 is 33.7 %
    'Review the topics you are struggling with.',
])
def test_honest_sentences_are_kept(sentence):
    premise = g.check_premises('Since I am failing DSA, what should I do?', FACTS)
    assert g.drop_sentences(sentence, g.premise_checker(premise))[1] == 0


def test_consistent_statements_are_not_edited():
    premise = g.check_premises('I am failing discrete maths', FACTS)
    assert g.drop_sentences('Because you are failing Discrete Mathematics, revise logic first.',
                            g.premise_checker(premise))[1] == 0


def test_focus_line_lists_flagged_subjects_lowest_first():
    assert g.academic_focus(FACTS).startswith("**Subjects that need attention under Trialshopy's rules:** "
                                              'Discrete Mathematics (33.7%, trend declining), Computer Networks (55.5%')
    assert 'No marks are recorded yet for: Operating Systems' in g.academic_focus(FACTS)
    hindi = g.academic_focus(FACTS, 'hi')
    assert 'ध्यान देने की ज़रूरत' in hindi and 'Discrete Mathematics (33.7%)' in hindi
    calm = {'academic_records': {'Subjects': [LINES[0]]}}
    assert 'No subject is flagged' in g.academic_focus(calm)


def test_hindi_record_uses_hindi_labels_and_exact_values():
    lead = g.academic_summary(FACTS, 'hi')
    assert '- Data Structures and Algorithms (CS401): 79.2% (अंक-भारित), 4 आकलन, स्थिति: मज़बूत पक्ष' in lead
    assert 'उपस्थिति 83.3%' in lead and 'status strength' not in lead
    assert 'Operating Systems (CS403): कोई अंक दर्ज नहीं (शून्य नहीं)' in lead


def test_hindi_sentences_must_name_a_recorded_subject():
    text = ('आपको डिस्क्यूजन और डिजाइन विषय पर ध्यान देना चाहिए। आपको Computer Networks विषय पर ध्यान देना चाहिए। '
            'इन विषयों में रोज़ अभ्यास करें। हर दिन दो सवाल हल करें।')
    cleaned, removed = g.drop_sentences(text, g.hindi_subject_checker(FACTS))
    assert removed == 1 and 'डिस्क्यूजन' not in cleaned
    assert 'Computer Networks' in cleaned and 'इन विषयों' in cleaned and 'हर दिन' in cleaned


def test_hindi_sentences_are_split_on_danda():
    cleaned, removed = g.drop_sentences('पहला वाक्य। दूसरा वाक्य।', lambda s, p: 'दूसरा' in s)
    assert removed == 1 and cleaned == 'पहला वाक्य।'


def test_profile_excuses_are_removed_without_academic_consent():
    no_consent = {'academic_records': 'Not available: the student has not allowed academic records to be used.'}
    text = ('It looks like you have not completed your profile yet. Ask your faculty mentor about the syllabus.')
    cleaned, removed = g.drop_sentences(text, g.academic_scope_checker(no_consent))
    assert removed == 1 and cleaned == 'Ask your faculty mentor about the syllabus.'
    assert g.drop_sentences(text, g.academic_scope_checker(FACTS))[1] == 0


class Scripted:
    embedding_model = 'test-model'

    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def embed(self, texts):
        return [[0., 0., 1.] for _ in texts]

    def complete(self, messages):
        self.calls.append(messages)
        return Completion(self.reply)


def records(db, user):
    consent_service.set_consent(db, user, 'academic_records', True, 'web')
    strong = subject(db, 'CS401', 'Data Structures and Algorithms')
    weak = subject(db, 'MA401', 'Discrete Mathematics')
    two_marks(db, user, strong, 80, 90)   # 85 %: strength
    two_marks(db, user, weak, 30, 35)     # 32.5 %: needs attention


def test_pipeline_corrects_a_false_premise(db_session, test_user):
    records(db_session, test_user)
    model = Scripted('Here is how to address your failing grade in DSA. Practise one problem a day.')
    answer, _, stored = mentor_service.generate(db_session, test_user.id, 'Since I am failing DSA, what should I do?',
                                                [], model, Settings())
    assert 'does not show that you are failing Data Structures and Algorithms' in answer
    assert 'failing grade' not in answer and 'Practise one problem a day.' in answer
    assert 'Discrete Mathematics (32.5%' in answer
    meta = stored['response_metadata']
    assert meta['premise_check'] == [{'kind': 'fail', 'verdict': 'contradicted', 'subject': 'CS401'}]
    assert meta['validation']['sentences_removed']['premise_claims'] == 1
    assert 'PREMISE CHECK' in model.calls[0][-1]['content'] and 'CONTRADICTS' in model.calls[0][-1]['content']


def test_pipeline_routes_a_weakness_statement_about_a_subject_to_academic_records(db_session, test_user):
    records(db_session, test_user)
    # "weak" alone routes to the skill-gap analysis; naming a recorded subject switches to the academic record.
    answer, _, stored = mentor_service.generate(db_session, test_user.id, 'I am weak in DSA, how do I improve?',
                                                [], Scripted('Practise daily.'), Settings())
    assert stored['response_metadata']['academic_state'] == 'available'
    assert 'does not show that you are weak in Data Structures and Algorithms' in answer


def test_pipeline_without_consent_never_confirms_or_shows_marks(db_session, test_user):
    academic_service.load_synthetic(db_session, test_user)
    model = Scripted('You have not completed your profile yet. Talk to your teacher about DSA.')
    answer, _, stored = mentor_service.generate(db_session, test_user.id, 'Since I am failing DSA, what should I do?',
                                                [], model, Settings())
    assert 'not allowed Trialshopy to use your academic records' in answer
    assert 'cannot check it' in answer and 'profile' not in answer and '%' not in answer
    assert stored['response_metadata']['premise_check'][0]['verdict'] == 'unverifiable'
    facts, _ = mentor_context.build(db_session, test_user.id, 'full')
    assert g.academic_state(facts) == 'consent'


def test_pipeline_hindi_answer_uses_hindi_record_and_drops_invented_subjects(db_session, test_user):
    records(db_session, test_user)
    model = Scripted('आपको डिस्क्यूजन और डिजाइन विषय पर ध्यान देना चाहिए। Discrete Mathematics में रोज़ अभ्यास करें।')
    answer, _, stored = mentor_service.generate(db_session, test_user.id, 'मुझे किस विषय पर ध्यान देना चाहिए?',
                                                [], model, Settings(), language='hi')
    assert 'स्थिति: ध्यान देने की ज़रूरत' in answer and 'डिस्क्यूजन' not in answer
    assert '**Discrete Mathematics**: पिछली जाँची हुई उत्तर-पुस्तिका' in answer
    assert stored['response_metadata']['model_draft_validation']['sentences_removed']['hindi_subjects'] == 1
    assert stored['response_metadata']['teaching_delivery']['lesson'] == 'academic-hindi-steps-v1'


def test_academic_answer_with_every_sentence_removed_gets_an_academic_fallback(db_session, test_user):
    consent_service.set_consent(db_session, test_user, 'academic_records', True, 'web')
    model = Scripted('Complete your profile to see your marks.')
    answer, _, _ = mentor_service.generate(db_session, test_user.id, 'How am I doing in my subjects?', [], model, Settings())
    assert 'no academic records from your institution' in answer
    assert "When your institution's records are available" in answer and 'profile' not in answer


def test_academic_prompt_states_the_attendance_and_trend_rules(db_session, test_user):
    records(db_session, test_user)
    model = Scripted('Practise daily.')
    mentor_service.generate(db_session, test_user.id, 'Which subject should I focus on?', [], model, Settings())
    prompt_text = model.calls[0][-1]['content']
    assert 'Attendance is flagged only below 75%' in prompt_text and 'stable trend' in prompt_text


def test_invented_performance_comparisons_are_removed():
    # Live evaluation, 22 Nov 2026 (long-1): "your performance is below 80%" with no 80 % anywhere in the record.
    text = ('However, your performance is below 80%, indicating room for improvement. '
            'For example, you might aim to attend at least 80% of your classes for the semester. '
            'Your overall performance in Computer Networks is 55.5%.')
    cleaned, removed = g.drop_sentences(text, g.academic_checker(FACTS))
    assert removed == 1 and 'below 80%' not in cleaned
    assert 'aim to attend at least 80%' in cleaned and '55.5%' in cleaned
