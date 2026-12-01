"""Regression tests for AI Mentor answer grounding (mentor_grounding and its use in the pipeline).

The BASELINE_* answers are real qwen2.5:3b outputs for "Explain my skill gaps using my actual
assessment data." recorded before this hardening (2026-11-21), for a student whose target career
requires SQL (gap), Python (gap) and JavaScript (never assessed).
"""
import pytest
from fastapi import HTTPException

from app.models.student_profile import StudentProfile
from app.services import mentor_grounding as g
from app.services.mentor_intent import classify
from app.services.mentor_service import finalize, scrub_urls, validate_citations
from tests.test_mentor import FakeProvider, ask, prompt  # noqa: F401  (fixture helpers)
from tests.test_mentor import provider  # noqa: F401  (pytest fixture)
from tests.test_skill_gaps import catalog, complete  # noqa: F401  (pytest fixture)


def skill(name, status, required=4, measured=None, gap=None, rank=None, disposition=None):
    return {'skill_name': name, 'status': status, 'required_level': required, 'measured_level': measured,
            'gap': gap, 'priority_rank': rank, 'evidence': [{'disposition': disposition}] if disposition else []}


REPORT = {'status': 'ready', 'career': {'name': 'Software Developer'}, 'target_role': 'Software Developer',
          'summary': {'total_skills': 3, 'skill_gap': 2, 'requirement_met': 0, 'no_assessment_evidence': 1,
                      'insufficient_evidence': 0},
          'skills': [skill('JavaScript', 'no_assessment_evidence'),
                     skill('Python', 'skill_gap', measured=2, gap=2, rank=2),
                     skill('SQL', 'skill_gap', measured=1, gap=3, rank=1)]}
FACTS = {'completed_assessments': [{'assessment': 'Python foundations', 'score': 3, 'max_score': 3},
                                   {'assessment': 'SQL foundations', 'score': 2, 'max_score': 3}],
         'career_matches': [{'career': 'Software Developer', 'match_score_out_of_100': 44.5}]}

BASELINE_OMITTED = """Based on your assessment data from the STUDENT RECORD, you have gaps in your SQL and Python skills. Here's a breakdown of your skill gaps using the information you provided:

- **SQL**:
  - Required Level: 4
  - Measured Level: 1
  - Gap: 3
  - Status: Skill Gap
  - Priority Rank: 1

- **Python**:
  - Required Level: 4
  - Measured Level: 2
  - Gap: 2

Your current levels are below the required levels, which is why your career match score is 44.5 out of 100."""

BASELINE_RELABELLED = """Here are your skill gaps:

1. **SQL Skill Gap**:
   - **Required Level**: 4
   - **Measured Level**: 1
2. **JavaScript Skill Gap**:
   - **Required Level**: 4
   - **Measured Level**: Unknown
   - **Status**: No Assessment Evidence

To address these gaps, practise SQL and Python."""

BASELINE_ARITHMETIC = """1. **SQL**: You have a score of 1 out of 5 in the SQL foundations assessment. The required level for a Software Developer is 4 out of 5. This indicates a significant gap, as you are currently at a level that is half of what is needed.

For JavaScript, your measured level is unknown, which means there is no usable evidence to determine your current proficiency.

Your learning roadmap suggests focusing on SQL and Python. You also need to reassess your JavaScript skills to establish your current level."""


@pytest.mark.parametrize('language,gap_line,unknown_word', [
    ('hi', '- **SQL**: skill gap (प्राथमिकता 1)। मापा गया level 5 में से 1, लक्ष्य 4, अंतर 3।', 'अज्ञात'),
    ('hinglish', '- **SQL**: skill gap (priority 1). Measured level 5 mein se 1, target 4, gap 3.', 'unknown hai'),
])
def test_summary_is_localised_with_identical_facts(language, gap_line, unknown_word):
    text = g.skill_gap_summary(REPORT, language)
    lines = [line for line in text.splitlines() if line.startswith('- **')]
    assert [line.split('**')[1] for line in lines] == ['SQL', 'Python', 'JavaScript']   # same skills, same order
    assert lines[0] == gap_line and unknown_word in lines[2]
    assert 'Software Developer' in text.splitlines()[0]
    if language == 'hinglish':
        assert not any('ऀ' <= ch <= 'ॿ' for ch in text)
    missing = g.skill_gap_summary({'status': 'missing_target_role'}, language)
    assert missing.startswith('**Skill-gap analysis:**') and 'target career' in missing


def check(text, report=REPORT, facts=FACTS):
    return g.drop_sentences(text, g.skill_checker(report, facts))


# --- deterministic summary --------------------------------------------------------------
def test_summary_lists_every_skill_once_with_its_exact_status():
    text = g.skill_gap_summary(REPORT)
    lines = [line for line in text.splitlines() if line.startswith('- **')]
    assert len(lines) == 3
    assert lines[0].startswith('- **SQL**: skill gap (priority 1). Measured level 1 of 5, target 4, gap 3.')
    assert lines[1].startswith('- **Python**: skill gap (priority 2). Measured level 2 of 5, target 4, gap 2.')
    assert lines[2].startswith('- **JavaScript**: not assessed yet, so your level is unknown (target 4).')
    assert '3 required skills: 2 with a gap, 0 met, 1 not yet measured' in text
    meta = g.summary_metadata(REPORT)
    assert [(s['skill'], s['status']) for s in meta['skills']] == [
        ('SQL', 'skill_gap'), ('Python', 'skill_gap'), ('JavaScript', 'no_assessment_evidence')]


def test_zero_evidence_is_a_measured_level_not_unknown():
    report = {**REPORT, 'skills': [skill('JavaScript', 'skill_gap', measured=0, gap=4, rank=1)],
              'summary': {'skill_gap': 1}}
    line = g.skill_gap_summary(report).splitlines()[1]
    assert 'Measured level 0 of 5' in line and 'unknown' not in line


@pytest.mark.parametrize('disposition,reason', [
    ('insufficient_questions', 'too few questions'), ('stale', 'older than 180 days'),
    ('missing_evidence', 'could not be used'), (None, 'cannot be used yet')])
def test_insufficient_evidence_explains_why(disposition, reason):
    report = {**REPORT, 'skills': [skill('Docker', 'insufficient_evidence', disposition=disposition)]}
    line = g.skill_gap_summary(report).splitlines()[1]
    assert 'not enough assessment evidence, so your level is unknown' in line and reason in line


@pytest.mark.parametrize('status,expected', [
    ('missing_profile', 'not completed your profile'), ('missing_target_role', 'no target career'),
    ('unmapped_career', 'does not match a career in the Trialshopy catalog'),
    ('no_active_requirements', 'has no skill requirements')])
def test_summary_for_incomplete_student_data(status, expected):
    text = g.skill_gap_summary({'status': status, 'target_role': 'Astronaut', 'career': {'name': 'Astronaut'}})
    assert expected in text and '- **' not in text


# --- skill claims ---------------------------------------------------------------------------
def test_relabelled_unassessed_skill_and_its_details_are_removed():
    text, removed = check(BASELINE_RELABELLED)
    assert 'JavaScript' not in text and 'Unknown' not in text and removed == 1
    assert '**SQL Skill Gap**' in text and 'Measured Level**: 1' in text


def test_level_called_a_score_invented_arithmetic_and_reassessment_are_removed():
    text, removed = check(BASELINE_ARITHMETIC)
    assert 'score of 1 out of 5' not in text and 'half' not in text and 'reassess' not in text
    assert 'The required level for a Software Developer is 4 out of 5.' in text
    assert 'For JavaScript, your measured level is unknown' in text
    assert removed == 3


def test_correct_baseline_details_are_kept():
    text, removed = check(BASELINE_OMITTED)
    assert removed == 0 and 'career match score is 44.5 out of 100' in text


@pytest.mark.parametrize('sentence', [
    'Your SQL level is 3 of 5.',                       # wrong measured level
    'SQL: Measured Level: 2',                          # wrong sub-field value
    'You have a gap of 1 in Python.',                  # wrong gap size
    'Python is already a strength.',                   # status flipped to met
    'JavaScript is one of your weaknesses.',           # unmeasured skill called a gap
    'You scored 2 out of 5 in JavaScript.',            # invented score for an unassessed skill
    'You need to improve SQL, Python and JavaScript gaps.',
    # Live run 2 after the first fix: an unmeasured skill headed as a gap, a measured one called unknown.
    '**JavaScript Gap**: Your JavaScript skill level is unknown because no usable evidence exists.',
    'Your SQL result is provisional, indicating your level is unknown.',
    'You completed 4 out of 6 milestones.',            # count not in the record
])
def test_contradicting_skill_sentences_are_rejected(sentence):
    assert check(sentence)[1] == 1


@pytest.mark.parametrize('sentence', [
    'Start with SQL because it has the largest gap.',
    'Python needs more practice to reach level 4.',
    'JavaScript has not been assessed yet, so take an assessment to measure it.',
    'You have gaps in SQL and Python, and your JavaScript level is unknown.',
    'Practise writing SELECT queries every day.',
    'You scored 2 out of 3 on the SQL foundations assessment.',
    # False positives found in the live audit:
    'By focusing on these steps, you can improve your Python and JavaScript skills.',
    'You will be better equipped to meet the required level for Python.',
    'Based on your skill gap analysis, focus on JavaScript and on improving your SQL and Python skills.',
])
def test_supported_skill_sentences_are_kept(sentence):
    assert check(sentence) == (sentence, 0)


def test_requirement_met_skill_cannot_be_called_a_gap():
    report = {**REPORT, 'skills': [skill('Git', 'requirement_met', required=2, measured=2, gap=0)]}
    assert check('Git is a weakness for you.', report)[1] == 1
    assert check('Git has no gap, so keep it fresh.', report)[1] == 0


def test_code_blocks_are_never_edited():
    text = 'Try this:\n```sql\n-- JavaScript is a weakness\nSELECT 1;\n```'
    assert check(text) == (text, 0)


# --- profile claims ---------------------------------------------------------------------------
PROFILE = {'profile': {'Self-reported experience level': 'Beginner', 'Field of study': 'Computer Science',
                       'Current year of study': '2nd year', 'Target career': 'Software Developer',
                       'Weekly learning hours': 6, 'Preferred learning style': 'hands-on'}}


@pytest.mark.parametrize('sentence', [
    'As an intermediate developer, you can skip the basics.',
    "Since you're a third-year student, start applying for internships.",
    'As a Mechanical Engineering student, you have an advantage.',
    'Because you have 20 hours a week, take two courses.',
    'Your target career is Data Scientist.',
    'You prefer video lectures, so watch tutorials.',
])
def test_invented_profile_details_are_removed(sentence):
    assert g.drop_sentences(sentence, g.profile_checker(PROFILE, 'How do I learn Python?'))[1] == 1


@pytest.mark.parametrize('sentence', [
    "As a beginner, start with variables and loops.",
    "As a 2nd-year Computer Science student, you can join a study group.",
    'With 6 hours a week, aim for one small project a month.',
    'Your target career is Software Developer.',
    'Practise for 10 hours before the exam.',           # advice, not a claim about the student
])
def test_grounded_profile_details_are_kept(sentence):
    assert g.drop_sentences(sentence, g.profile_checker(PROFILE, 'How do I learn Python?'))[1] == 0


def test_unknown_profile_means_no_level_label_and_question_grounding():
    empty = {'profile': {}}
    assert g.drop_sentences('As a beginner, start small.', g.profile_checker(empty, 'What is Python?'))[1] == 1
    # The student stated the goal in the question, so repeating it is grounded.
    sentence = 'Since you want to become an AI Engineer, learn Python first.'
    assert g.drop_sentences(sentence, g.profile_checker(empty, 'How do I become an AI Engineer?'))[1] == 0


# --- catalog claims ----------------------------------------------------------------------------
@pytest.mark.parametrize('sentence,removed', [
    ('Trialshopy offers a Kubernetes course for beginners.', 1),
    ('The platform has great Docker tutorials you can follow.', 1),
    ('Trialshopy does not have a Kubernetes course yet.', 0),
    ('Trialshopy offers the PostgreSQL tutorial [S1].', 0),
    ('Trialshopy recommends The Python Tutorial for you.', 0),
    ('Kubernetes is a container orchestration system.', 0),
    ("Trialshopy's Kubernetes course is great.", 1),
    ('Docker tutorials are available on the platform.', 1),
    # A catalog mention without a claim about catalog content (final live audit false positive).
    ('Practise SQL toward the catalog level 4, then reassess to ensure you have made progress.', 0),
])
def test_catalog_claims_need_support(sentence, removed):
    reject = g.catalog_checker(['Learning resource: The Python Tutorial'])
    assert g.drop_sentences(sentence, reject)[1] == removed


# --- citations, URLs and labels -------------------------------------------------------------
SOURCE = {'id': 'c1', 'document_id': 'd1', 'version': 1, 'label': 'S1', 'title': 'Career path: Web Developer',
          'origin': 'trialshopy://careers/web-developer', 'text': 'Required skills: JavaScript level 4 of 5, SQL level 4 of 5.',
          '_vector': [1.0, 0.0]}


def test_citation_numbers_must_appear_in_the_source():
    assert validate_citations('Web Developer needs JavaScript level 4 of 5 [S1].', [SOURCE])[1] == [SOURCE]
    text, cited, removed = validate_citations('Web Developer needs JavaScript level 3 of 5 [S1].', [SOURCE])
    assert cited == [] and removed == 1 and '[S1]' not in text


def test_semantic_citation_check_and_its_fallback():
    claim = 'Web Developer requires JavaScript and SQL skills [S1].'
    stats = {}
    assert validate_citations(claim, [SOURCE], lambda pairs: [0.2], 0.5, stats)[1] == []
    assert stats == {'semantic': 'checked', 'semantic_rejected': 1}
    assert validate_citations(claim, [SOURCE], lambda pairs: [0.8], 0.5)[1] == [SOURCE]

    def broken(pairs):
        raise HTTPException(502, 'Invalid embedding response')
    stats = {}
    assert validate_citations(claim, [SOURCE], broken, 0.5, stats)[1] == [SOURCE]
    assert stats['semantic'] == 'unavailable'


def test_scheme_less_urls_with_paths_are_verified():
    text, removed = scrub_urls('See docs.fakecourse.io/learn/sql or python.org for more.', set())
    assert 'fakecourse' not in text and 'python.org' in text and removed == 1
    allowed = 'Read developer.mozilla.org/en-US/docs/Web now.'
    assert scrub_urls(allowed, {'https://developer.mozilla.org/en-US/docs/Web'}) == (allowed, 0)


def test_internal_section_names_are_not_shown_to_students():
    text = finalize('Based on your STUDENT RECORD, practise SQL.', False, [], set())[0]
    assert text == 'Based on your Trialshopy record, practise SQL.'


def test_fully_rejected_answer_gets_an_honest_fallback():
    reject = g.skill_checker(REPORT, FACTS)
    text, _, checks = finalize('JavaScript is a weakness.', False, [], set(), validators=[('skill_claims', reject)],
                               summary='SUMMARY')
    assert text.startswith('SUMMARY\n\n') and "couldn't verify" in text
    assert checks['sentences_removed'] == {'skill_claims': 1}


# --- routing --------------------------------------------------------------------------------
@pytest.mark.parametrize('question,topic', [
    ('Explain my skill gaps using my actual assessment data.', 'skill_gaps'),
    ('Based on my actual profile, what skills should I improve?', 'skill_gaps'),
    ('What should I learn next?', 'skill_gaps'),
    ('Am I ready for my target career?', 'skill_gaps'),
    ('What is my target career and field of study?', None),
])
def test_skill_topic_routing(question, topic):
    intent = classify(question)
    assert intent.name == 'personal' and intent.topic == topic


# --- pipeline (database + API) -----------------------------------------------------------------
def test_skill_gap_answer_includes_every_skill_even_when_the_model_omits_them(
        client, auth_headers, db_session, test_user, catalog, provider):
    data, career, missing = catalog
    complete(db_session, test_user, data)
    provider.reply = ('- Focus on Skill 1 first because it is your top priority.\n'
                      '- Unassessed is a weakness you must fix.\n'
                      '- You scored 3 out of 5 on Skill 1.')
    result = ask(client, auth_headers, 'Explain my skill gaps using my actual assessment data.')
    text = result['content']
    meta = result['student_context']['response_metadata']
    report = result['student_context']['skill_gaps']
    # Every skill the deterministic service returned is present with its exact status.
    assert [(s['skill'], s['status']) for s in meta['skill_summary']['skills']] == [
        ('Skill 1', 'skill_gap'), ('Skill 0', 'skill_gap'), ('Unassessed', 'no_assessment_evidence'),
        ('Skill 2', 'insufficient_evidence')]
    assert sorted(s['skill_name'] for s in report['skills']) == sorted(s['skill'] for s in meta['skill_summary']['skills'])
    for name in ('Skill 0', 'Skill 1', 'Skill 2', 'Unassessed'):
        assert f'- **{name}**:' in text
    assert '**Unassessed**: not assessed yet, so your level is unknown (target 1)' in text
    assert '**Skill 2**: not enough assessment evidence' in text and 'too few questions' in text
    assert '**Skill 0**: skill gap' in text and 'Measured level 1 of 5, target 2' in text
    # The model's contradicting sentences are removed; its supported advice stays.
    assert 'Focus on Skill 1 first' in text and 'is a weakness' not in text and 'scored 3 out of 5' not in text
    assert meta['validation']['sentences_removed']['skill_claims'] == 2
    assert 'Do not repeat that list' in prompt(provider) and 'measured_level: unknown' in prompt(provider)


def test_skill_gap_answer_with_zero_evidence(client, auth_headers, db_session, test_user, catalog, provider):
    data, _, _ = catalog
    complete(db_session, test_user, data, wrong=True)
    result = ask(client, auth_headers, 'What are my weak skills?')
    statuses = {s['skill']: (s['status'], s['measured_level']) for s in
                result['student_context']['response_metadata']['skill_summary']['skills']}
    assert statuses['Skill 0'] == ('skill_gap', 0) and statuses['Skill 1'] == ('skill_gap', 0)
    assert statuses['Unassessed'] == ('no_assessment_evidence', None)
    assert 'Measured level 0 of 5, target 2, gap 2.' in result['content'] and 'Measured level 0 of 5, target 4, gap 4.' in result['content']


@pytest.mark.parametrize('target,expected', [
    (None, 'no target career'), ('Astronaut', 'does not match a career in the Trialshopy catalog')])
def test_skill_gap_answer_with_incomplete_student_data(client, auth_headers, db_session, test_user, provider,
                                                       target, expected):
    db_session.add(StudentProfile(user_id=test_user.id, target_role=target))
    db_session.commit()
    result = ask(client, auth_headers, 'Explain my skill gaps.')
    assert result['content'].startswith('**Skill-gap analysis:** not available') and expected in result['content']
    assert result['student_context']['response_metadata']['skill_summary']['skills'] == []
    assert 'no skill-gap analysis exists' in prompt(provider)


def test_skill_gap_answer_without_a_profile(client, auth_headers, provider):
    result = ask(client, auth_headers, 'What should I learn next?')
    assert 'not completed your profile' in result['content']
    assert result['student_context']['response_metadata']['skill_summary']['status'] == 'missing_profile'


def test_general_answers_are_not_over_personalised(client, auth_headers, db_session, test_user, provider):
    db_session.add(StudentProfile(user_id=test_user.id, experience_level='Beginner', field_of_study='PRIVATE_FIELD',
                                  current_year='2nd year', target_role='Data Analyst'))
    db_session.commit()
    provider.reply = ('As a 4th-year Physics student, you will like this. '
                      'Python is a programming language that is easy to read.')
    result = ask(client, auth_headers, 'What is Python?')
    text = prompt(provider)
    assert 'Self-reported experience level: Beginner' in text
    assert 'PRIVATE_FIELD' not in text and '2nd year' not in text and 'Data Analyst' not in text
    assert result['content'] == 'Python is a programming language that is easy to read.'
    assert 'skill_summary' not in result['student_context']['response_metadata']


def test_general_knowledge_works_without_documents_and_without_catalog_inventions(client, auth_headers, provider):
    provider.reply = 'A REST API uses HTTP methods. Trialshopy offers a full REST course you can take.'
    result = ask(client, auth_headers, 'Explain REST APIs')
    assert result['content'] == 'A REST API uses HTTP methods.' and result['citations'] == []
    meta = result['student_context']['response_metadata']
    assert meta['validation']['sentences_removed']['catalog_claims'] == 1 and meta['knowledge'] == ['general']


# --- second live-evaluation round (65 answers, 2026-11-21) -----------------------------------
def test_catalog_listing_questions_retrieve_catalog_documents(client, auth_headers, admin_auth_headers, provider):
    from tests.test_mentor import document
    document(client, admin_auth_headers, title='Career path: Web Developer', origin='trialshopy://careers/web',
             content='Required skills: JavaScript level 4 of 5.')
    document(client, admin_auth_headers, title='Career path: Data Analyst', origin='trialshopy://careers/data',
             content='Required skills: SQL level 3 of 5.')
    document(client, admin_auth_headers, title='Learning resource: Gardening', origin='https://example.com/garden',
             content='Gardening advice')
    result = ask(client, auth_headers, 'What career paths does Trialshopy offer?')
    text = prompt(provider)
    assert '[S1] Career path: Data Analyst' in text and '[S2] Career path: Web Developer' in text
    assert 'Gardening' not in text
    assert result['student_context']['response_metadata']['retrieval']['listing'] == 'Career path: '


def test_marker_at_the_start_of_the_next_sentence_cites_the_previous_one():
    source = {'id': 'p', 'document_id': 'd', 'version': 1, 'label': 'S1', 'title': 'Learning resource: The Python Tutorial',
              'origin': 'https://docs.python.org/3/tutorial/', 'text': 'Official Python tutorial for beginners.'}
    text, cited, _ = finalize('The catalog has no Rust course. The Python Tutorial is for beginners. [S1] For Rust, '
                              'read elsewhere.', False, [source], set())
    assert 'The Python Tutorial is for beginners [S1]. For Rust, read elsewhere.' in text and cited == [source]


def test_named_certifications_get_a_verification_note():
    text, _, checks = finalize('Consider the AWS Certified Developer - Associate exam.', False, [], set())
    assert "provider's official website" in text and checks['caveats_added'] == ['certification']
    already = 'Consider the AWS Certified Developer exam; confirm its details with AWS.'
    assert finalize(already, False, [], set())[0] == already
    assert finalize('Use an SSL certificate for HTTPS.', False, [], set())[2]['caveats_added'] == []


def test_removed_sentences_are_recorded_for_auditing():
    reject = g.skill_checker(REPORT, FACTS)
    _, _, checks = finalize('Practise SQL daily. JavaScript is a weakness.', False, [], set(),
                            validators=[('skill_claims', reject)])
    assert checks['removed_examples'] == ['JavaScript is a weakness.']
