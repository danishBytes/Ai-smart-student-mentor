"""Regression tests for defects found while driving a synthetic student through the full journey
(2026-11-23): wrong acronym expansions, invented student levels and book authors in Mentor answers,
exact career-name matching, assessment answer review, career ranking without evidence, OpenAI
reasoning-model usage records and the schema revision check."""
from decimal import Decimal
from pathlib import Path
import re

import pytest

from app.models import intelligence as m
from app.services import mentor_concepts as concepts
from app.services import mentor_grounding as g
from app.services.career_recommendation_service import recommend
from app.services.mentor_provider import Settings, usage_record
from app.services.skill_gap_service import match_career
from tests.test_mentor import FakeProvider, ask, prompt  # noqa: F401  (fixture helpers)
from tests.test_mentor import provider  # noqa: F401  (pytest fixture)
from tests.test_skill_gaps import catalog, complete  # noqa: F401  (pytest fixture)


# --------------------------------------------------------------------------------- acronym guard
@pytest.mark.parametrize('text,wrong', [
    ('RAG means Relevance, Accuracy, and Generality.', True),     # the reported production answer
    ('Relevance, Accuracy and Generality (RAG) is a framework.', True),
    ('SQL stands for Simple Query Language.', True),
    ('An API, or Advanced Program Integration, is used.', True),
    ('RAG stands for Retrieval-Augmented Generation.', False),
    ('Retrieval Augmented Generation (RAG) combines search with an LLM.', False),
    ('RAG (Retrieval-Augmented Generation) systems retrieve documents.', False),
    ('LLM stands for Large Language Models.', False),
    ('OOP: Object Oriented Programming organises code.', False),
    ('A RAG pipeline retrieves chunks first.', False),
])
def test_wrong_acronym_expansions_are_detected(text, wrong):
    assert bool(concepts.wrong_expansions(text)) is wrong


def test_definition_note_only_for_definition_questions():
    assert concepts.definition_note('What is RAG?', 'It is a technique.') == \
        '**RAG** stands for **Retrieval-Augmented Generation**.'
    assert concepts.definition_note('rag kya hai', 'Ek technique hai.', 'hinglish').startswith('**RAG** ka full form')
    assert concepts.definition_note('What is RAG?', 'RAG (Retrieval-Augmented Generation) is ...') is None
    assert concepts.definition_note('Explain REST APIs', 'A REST API uses HTTP.') is None


def test_concept_documents_cite_reviewed_references():
    docs = concepts.concept_documents()
    titles = [t for t, _, _ in docs]
    assert len(set(titles)) == len(docs) and all(t.startswith(concepts.CONCEPT_PREFIX) for t in titles)
    assert all(origin.startswith('https://') and origin in content for _, origin, content in docs)
    rag = next(c for t, _, c in docs if 'RAG' in t)
    assert 'RAG stands for Retrieval-Augmented Generation' in rag
    jython = next(c for t, _, c in docs if 'Jython' in t)
    assert 'Java Virtual Machine' in jython and 'Python 2' in jython


def test_mentor_corrects_a_wrong_acronym_expansion(client, auth_headers, provider):
    provider.reply = 'RAG means Relevance, Accuracy, and Generality. It helps a model give better answers.'
    result = ask(client, auth_headers, 'What is RAG?')
    assert result['content'] == ('**RAG** stands for **Retrieval-Augmented Generation**.\n\n'
                                 'It helps a model give better answers.')
    checks = result['student_context']['response_metadata']['validation']
    assert checks['sentences_removed']['acronym_claims'] == 1 and checks['definition_note']
    assert 'Never invent an expansion' in provider.calls[-1][0]['content']


def test_mentor_falls_back_to_the_definition_when_everything_was_wrong(client, auth_headers, provider):
    provider.reply = 'RAG means Relevance, Accuracy, and Generality.'
    result = ask(client, auth_headers, 'What does RAG stand for?')
    assert result['content'] == '**RAG** stands for **Retrieval-Augmented Generation**.'


# ------------------------------------------------------------------- invented levels and authors
REPORT = {'skills': [
    {'skill_name': 'Data Structures and Algorithms', 'measured_level': None, 'required_level': 3, 'gap': None,
     'status': 'no_assessment_evidence', 'priority_rank': None},
    {'skill_name': 'Python', 'measured_level': 2, 'required_level': 4, 'gap': 2, 'status': 'skill_gap', 'priority_rank': 1}]}


@pytest.mark.parametrize('sentence,rejected', [
    # The reported answer: 3 is the TARGET level of a skill that was never assessed.
    ('Your Data Structures and Algorithms skill level is at 3 out of 5.', True),
    ('Your Python level is 3.', True),
    ('Your Python skill level is 2 out of 5.', False),
    ('Your target level for Python is 4.', False),
    ('Your required Python level is 4 of 5.', False),
    ('Data Structures and Algorithms has not been assessed yet, so its level is unknown.', False),
])
def test_current_level_claims_must_match_measured_levels(sentence, rejected):
    assert g.skill_checker(REPORT, {})(sentence, '') is rejected


def test_book_attributions_need_a_source():
    reject = g.attribution_checker([])
    assert reject('Books: "Python Essential Reference" by Bruce Eckel, "Fluent Python" by Luciano Ramalho.', '')
    assert reject('Read *Clean Code* by Robert Martin.', '')
    assert not reject('Python was created by Guido van Rossum.', '')
    supported = g.attribution_checker([{'title': 'Fluent Python', 'text': 'A book by Luciano Ramalho.'}])
    assert not supported('Try "Fluent Python" by Luciano Ramalho.', '')


def test_career_answers_cannot_invent_levels_or_authors(client, auth_headers, provider, catalog):
    provider.reply = ('Your Unassessed skill level is at 1 out of 5. '
                      'Read "Python Essential Reference" by Bruce Eckel. Build small projects every week.')
    result = ask(client, auth_headers, 'How can I become a Software Engineer?')
    meta = result['student_context']['response_metadata']
    assert meta['intent'] == 'career'
    assert result['content'] == 'Build small projects every week.'
    assert meta['validation']['sentences_removed']['skill_claims'] == 1
    assert meta['validation']['sentences_removed']['attribution_claims'] == 1


def test_assessed_skills_report_merges_careers():
    report = g.assessed_skills_report({'recommendations': [
        {'skills_with_gaps': [{'skill_name': 'Python', 'measured_level': 2, 'status': 'skill_gap'}],
         'skills_with_insufficient_or_missing_evidence': [{'skill_name': 'SQL', 'measured_level': None,
                                                           'status': 'no_assessment_evidence'}]},
        {'skills_meeting_requirements': [{'skill_name': 'Python', 'measured_level': 2, 'status': 'requirement_met'}]}]})
    by_name = {s['skill_name']: s for s in report['skills']}
    assert by_name['Python']['measured_level'] == 2 and by_name['Python']['required_level'] is None
    assert by_name['SQL']['measured_level'] is None and by_name['SQL']['status'] == 'no_assessment_evidence'
    reject = g.skill_checker(report, {})
    # A goal is not a claim about the record; a stated current level or score still must match it.
    assert not reject('You should aim to improve your Python skills to at least level 3 of 5.', '')
    assert reject('Your Python level is 3, so aim for 4.', '')
    assert reject('You scored 4 of 5 in Python, so aim higher.', '')
    assert reject('Your SQL level is 1 of 5.', '')


# --------------------------------------------------------------------------- career name matching
def test_target_role_matches_exact_career_name_or_slug_only():
    backend = m.CareerRole(name='Python Backend Developer', slug='backend-developer')
    analyst = m.CareerRole(name='Data Analyst', slug='data-analyst')
    careers = [backend, analyst]
    assert match_career(careers, 'Python Backend Developer') is backend
    assert match_career(careers, '  python_backend   developer ') is backend
    assert match_career(careers, 'backend-developer') is backend
    assert match_career(careers, 'data analyst') is analyst
    assert match_career(careers, 'Backend Engineer') is None       # no synonym, substring or fuzzy matching
    assert match_career(careers, 'Python Backend Developer / AI Engineer') is None
    assert match_career(careers, None) is None


def test_skill_gaps_use_the_career_name_typed_in_onboarding(client, auth_headers, db_session, test_user, catalog):
    from app.models.student_profile import StudentProfile
    _, career, _ = catalog
    career.name = 'Python Backend Developer'      # slug stays software-engineer
    db_session.query(StudentProfile).filter_by(user_id=test_user.id).update({'target_role': 'Python Backend Developer'})
    db_session.commit()
    report = client.get('/api/v1/intelligence/skill-gaps', headers=auth_headers).json()
    assert report['status'] == 'ready' and report['career']['slug'] == 'software-engineer'


# ------------------------------------------------------------------------- assessment answer review
def test_completed_result_reviews_every_question(client, auth_headers, db_session, test_user, catalog):
    data = catalog[0]
    result = complete(db_session, test_user, data, wrong=True)
    fetched = client.get(f'/api/v1/users/me/assessment-attempts/{result.id}/result', headers=auth_headers).json()
    review = fetched['review']
    questions = db_session.query(m.AssessmentQuestion).filter_by(assessment_id=data[0].id).all()
    assert len(review) == len(questions) and not any(r['is_correct'] for r in review)
    by_id = {str(q.id): q for q in questions}
    for item in review:
        question = by_id[item['question_id']]
        assert item['correct_answer'] == question.correct_answer and item['explanation'] == question.explanation
        assert item['skill_name'] in {s.name for s in data[2]}
    assert set(fetched['skill_names']) >= {e['skill_id'] for e in fetched['evidence']}


def test_answers_are_not_revealed_before_submission(client, auth_headers, db_session, test_user, catalog):
    from app.services import assessment_service
    attempt = assessment_service.start(db_session, catalog[0][0].id, test_user.id)
    db_session.commit()
    open_attempt = client.get(f'/api/v1/users/me/assessment-attempts/{attempt.id}', headers=auth_headers)
    assert 'correct_answer' not in open_attempt.text and 'explanation' not in open_attempt.text
    assert client.get(f'/api/v1/users/me/assessment-attempts/{attempt.id}/result', headers=auth_headers).status_code == 409


# ------------------------------------------------------------------------------- career ranking
def test_careers_without_evidence_rank_after_evidenced_careers(db_session, test_user, catalog):
    data, career, missing = catalog
    unassessed = m.CareerRole(name='Only Unassessed', slug='aaa-only-unassessed')
    db_session.add(unassessed)
    db_session.flush()
    db_session.add(m.CareerSkillRequirement(career_role_id=unassessed.id, skill_id=missing.id, required_level=3,
                                            importance_weight=Decimal(1)))
    db_session.commit()
    complete(db_session, test_user, data, wrong=True)    # measured levels are low: below the neutral midpoint
    results = recommend(db_session, test_user.id).recommendations
    order = [r.career_slug for r in results]
    first_unassessed = next(r for r in results if r.career_slug == 'aaa-only-unassessed')
    evidenced = next(r for r in results if r.career_slug == career.slug)
    assert first_unassessed.match_score == 0 < evidenced.match_score
    assert first_unassessed.score_components.readiness == 0
    assert order.index(career.slug) < order.index('aaa-only-unassessed')
    assert any('ZERO readiness' in line for line in first_unassessed.match_explanation)


# ----------------------------------------------------------------------- local usage record
def test_usage_record_counts_tokens_without_cost():
    native = {'prompt_eval_count': 1000, 'eval_count': 500, 'load_duration': 2_500_000_000,
              'total_duration': 9_000_000_000}
    assert usage_record(native, 'qwen2.5:3b') == {'model': 'qwen2.5:3b', 'prompt_tokens': 1000,
                                                  'completion_tokens': 500, 'load_ms': 2500, 'total_ms': 9000}
    compatible = {'usage': {'prompt_tokens': 10, 'completion_tokens': 5}}
    assert usage_record(compatible, 'm') == {'model': 'm', 'prompt_tokens': 10, 'completion_tokens': 5}
    assert usage_record({}, 'm') is None
    assert usage_record({'usage': {'prompt_tokens': True, 'completion_tokens': -3}}, 'm')['prompt_tokens'] == 0


def test_local_settings_are_validated(monkeypatch):
    from fastapi import HTTPException
    monkeypatch.setenv('MENTOR_NUM_CTX', '16384')
    monkeypatch.setenv('MENTOR_KEEP_ALIVE', '1h')
    assert Settings.environment().num_ctx == 16384 and Settings.environment().keep_alive == '1h'
    monkeypatch.setenv('MENTOR_KEEP_ALIVE', 'forever')
    with pytest.raises(HTTPException):
        Settings.environment()


# --------------------------------------------------------------------------- schema revision
def test_expected_schema_revision_is_the_newest_migration():
    from app.main import EXPECTED_SCHEMA_REVISION
    versions = Path(__file__).resolve().parents[1] / 'alembic' / 'versions'
    revisions, parents = set(), set()
    for path in versions.glob('*.py'):
        text = path.read_text(encoding='utf-8')
        revisions.add(re.search(r"^revision(?:: str)? = ['\"](\w+)['\"]", text, re.M).group(1))
        parent = re.search(r"^down_revision(?:: [^=]+)? = ['\"](\w+)['\"]", text, re.M)
        if parent:
            parents.add(parent.group(1))
    assert revisions - parents == {EXPECTED_SCHEMA_REVISION}
