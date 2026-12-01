from datetime import timedelta
from decimal import Decimal

import pytest

from app.models import intelligence as m
from app.models.student_profile import StudentProfile
from app.schemas.intelligence import AttemptSubmit
from app.services import assessment_service
from app.services.career_recommendation_service import recommend
from tests.test_assessment_execution import make_assessment, answers
from tests.test_skill_gaps import complete

PATH = '/api/v1/intelligence/career-recommendations'


def role(db, slug, skills, levels=None, weights=None, active=True):
    career = m.CareerRole(name=slug.replace('-', ' ').title(), slug=slug, is_active=active)
    db.add(career)
    db.flush()
    for skill, level, weight in zip(skills, levels or [2] * len(skills), weights or ['1'] * len(skills)):
        db.add(m.CareerSkillRequirement(career_role_id=career.id, skill_id=skill.id,
                                       required_level=level, importance_weight=Decimal(weight)))
    db.commit()
    return career


@pytest.fixture
def setup(db_session, test_user):
    data = make_assessment(db_session)
    db_session.add(StudentProfile(user_id=test_user.id, target_role='strong-role'))
    strong = role(db_session, 'strong-role', data[2][:2])
    partial = role(db_session, 'partial-role', data[2][:2], [4, 4])
    return data, strong, partial


def test_strong_partial_explanations_and_determinism(client, auth_headers, db_session, test_user, setup):
    complete(db_session, test_user, setup[0])
    response = client.get(PATH, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body == client.get(PATH, headers=auth_headers).json()
    assert body['rule_version'] == 'career-recommendations-v2.0.0'
    assert body['score_meaning'] == 'Relative ranking indicator only; not an employment probability or guarantee.'
    strong, partial = body['recommendations']
    assert Decimal(strong['match_score']) == Decimal(55) * 100 / 101
    assert Decimal(partial['match_score']) == Decimal('22.5') * 100 / 101
    assert len(strong['skills_with_gaps']) == 2
    assert len(partial['skills_with_gaps']) == 2
    assert strong['confidence'] == 'high' and Decimal(strong['evidence_coverage']) == 1
    assert all(r['match_explanation'] and r['recommended_next_actions'] for r in [strong, partial])
    assert 'correct_answer' not in response.text and 'submitted_answer' not in response.text


def test_unknown_has_zero_readiness(client, auth_headers, setup):
    first = client.get(PATH, headers=auth_headers).json()['recommendations'][0]
    assert Decimal(first['match_score']) == Decimal(15) * 100 / 101
    assert Decimal(first['score_components']['readiness']) == 0
    assert Decimal(first['score_components']['skill_points']) == 0
    assert first['confidence'] == 'none' and Decimal(first['evidence_coverage']) == 0
    assert first['score_components']['measured_alignment'] is None
    for skill in first['skills_with_insufficient_or_missing_evidence']:
        assert skill['measured_level'] is None and skill['gap'] is None
    assert not first['skills_with_gaps']


def test_weights_change_ranking(db_session, test_user, setup):
    data = setup[0]
    attempt = assessment_service.start(db_session, data[0].id, test_user.id)
    payload = answers(data)
    for answer in payload['answers'][3:6]:
        answer['submitted_answer'] = 'B' if isinstance(answer['submitted_answer'], str) else False
    assessment_service.submit(db_session, attempt.id, test_user.id, AttemptSubmit.model_validate(payload))
    role(db_session, 'high-good', data[2][:2], weights=['1', '.1'])
    role(db_session, 'high-gap', data[2][:2], weights=['.1', '1'])
    results = {r.career_slug: r for r in recommend(db_session, test_user.id).recommendations}
    assert results['high-good'].score_components.skill_points > results['strong-role'].score_components.skill_points > results['high-gap'].score_components.skill_points
    assert results['strong-role'].match_score > results['high-good'].match_score > results['high-gap'].match_score
    assert results['high-good'].evidence_coverage == results['high-gap'].evidence_coverage == 1


def test_target_is_preference_not_restriction(db_session, test_user, setup):
    complete(db_session, test_user, setup[0])
    profile = db_session.query(StudentProfile).filter_by(user_id=test_user.id).one()
    profile.target_role = ' Partial_Role '
    db_session.commit()
    results = recommend(db_session, test_user.id).recommendations
    assert [r.career_slug for r in results] == ['strong-role', 'partial-role']
    assert results[1].score_components.target_preference_points == 15
    assert results[0].match_score == Decimal(40) * 100 / 101


@pytest.mark.parametrize('target', ['strong', 'strong-role!', 'senior-strong-role', None])
def test_no_unsafe_target_matching(db_session, test_user, setup, target):
    db_session.query(StudentProfile).filter_by(user_id=test_user.id).update({'target_role': target})
    db_session.commit()
    assert all(r.score_components.target_preference_points == 0 for r in recommend(db_session, test_user.id).recommendations)


def test_context_does_not_prove_skills(db_session, test_user, setup):
    profile = db_session.query(StudentProfile).filter_by(user_id=test_user.id).one()
    profile.education_level = 'doctorate'
    profile.field_of_study = ' TEST '
    profile.experience_level = 'expert'
    db_session.commit()
    report = recommend(db_session, test_user.id)
    assert report.education_level == 'doctorate'
    for r in report.recommendations:
        assert r.score_components.field_context_points == 3
        assert r.evidence_coverage == 0 and not r.skills_meeting_requirements
        assert any('doctorate' in action for action in r.recommended_next_actions)
    profile.field_of_study = 'testing'
    db_session.commit()
    assert all(r.score_components.field_context_points == 0 for r in recommend(db_session, test_user.id).recommendations)


def test_inactive_and_no_requirements(db_session, test_user, setup):
    setup[1].is_active = False
    role(db_session, 'empty', [])
    results = recommend(db_session, test_user.id).recommendations
    assert [r.career_slug for r in results] == ['partial-role', 'empty']
    assert results[-1].match_score is None and results[-1].status == 'no_active_requirements'
    for skill in setup[0][2]:
        skill.is_active = False
    db_session.commit()
    assert all(r.match_score is None for r in recommend(db_session, test_user.id).recommendations)


def test_missing_profile_and_empty_catalog(client, auth_headers, db_session, test_user):
    assert client.get(PATH, headers=auth_headers).json()['status'] == 'missing_profile'
    db_session.add(StudentProfile(user_id=test_user.id))
    db_session.commit()
    body = client.get(PATH, headers=auth_headers).json()
    assert body['status'] == 'empty_career_catalog' and body['recommendations'] == []


@pytest.mark.parametrize('days,coverage', [(180, 1), (181, 0), (-1, 0)])
def test_expiry(db_session, test_user, setup, days, coverage):
    result = complete(db_session, test_user, setup[0])
    now = result.completed_at + timedelta(days=days)
    report = recommend(db_session, test_user.id, now=now)
    assert report == recommend(db_session, test_user.id, now=now)
    assert all(r.evidence_coverage == coverage for r in report.recommendations)
    if not coverage:
        assert all(s.evidence[0].disposition == 'stale' for r in report.recommendations
                   for s in r.skills_with_insufficient_or_missing_evidence)


def test_cross_user_isolation(client, auth_headers, second_auth_headers, second_user, db_session, setup):
    result = complete(db_session, second_user, setup[0])
    response = client.get(PATH + f'?user_id={second_user.id}', headers=auth_headers)
    assert all(r['confidence'] == 'none' for r in response.json()['recommendations'])
    assert str(result.id) not in response.text and str(second_user.id) not in response.text
    assert client.get(PATH, headers=second_auth_headers).json()['status'] == 'missing_profile'
    db_session.add(StudentProfile(user_id=second_user.id, target_role='partial-role'))
    db_session.commit()
    assert all(r['confidence'] == 'high' for r in client.get(PATH, headers=second_auth_headers).json()['recommendations'])
    assert all(r['confidence'] == 'none' for r in client.get(PATH, headers=auth_headers).json()['recommendations'])


@pytest.mark.parametrize('fixture,code', [(None, 401), ('admin_auth_headers', 403), ('super_admin_auth_headers', 403)])
def test_student_only(client, request, fixture, code):
    assert client.get(PATH, headers=request.getfixturevalue(fixture) if fixture else {}).status_code == code


def test_insufficient_and_mixed_coverage(db_session, test_user, setup):
    complete(db_session, test_user, setup[0])
    role(db_session, 'mixed', [setup[0][2][0], setup[0][2][2]], weights=['.25', '.75'])
    result = next(r for r in recommend(db_session, test_user.id).recommendations if r.career_slug == 'mixed')
    assert result.evidence_coverage == Decimal('.25') and result.confidence == 'limited'
    assert result.match_score == Decimal(10) * 100 / 101
    unknown = result.skills_with_insufficient_or_missing_evidence[0]
    assert unknown.measured_level is None and unknown.evidence[0].disposition == 'insufficient_questions'


def test_zero_requirement_still_needs_evidence(db_session, test_user, setup):
    role(db_session, 'zero', setup[0][2][:1], levels=[0])
    before = next(r for r in recommend(db_session, test_user.id).recommendations if r.career_slug == 'zero')
    assert before.match_score == 0 and not before.skills_meeting_requirements
    complete(db_session, test_user, setup[0], wrong=True)
    after = next(r for r in recommend(db_session, test_user.id).recommendations if r.career_slug == 'zero')
    assert after.match_score == Decimal(75) * 100 / 101 and len(after.skills_meeting_requirements) == 1


def test_ties_use_slug_not_creation_order(db_session, test_user, setup):
    role(db_session, 'z-tie', setup[0][2][:2])
    role(db_session, 'a-tie', setup[0][2][:2])
    db_session.query(StudentProfile).filter_by(user_id=test_user.id).update({'target_role': None})
    db_session.commit()
    results = recommend(db_session, test_user.id).recommendations
    assert [r.career_slug for r in results] == ['a-tie', 'partial-role', 'strong-role', 'z-tie']
    assert all(r.match_score == 0 for r in results)


def test_latest_invalid_evidence_does_not_use_older_score(db_session, test_user, setup):
    complete(db_session, test_user, setup[0])
    latest = complete(db_session, test_user, setup[0], wrong=True)
    for evidence in db_session.query(m.StudentSkillEvidence).filter_by(assessment_attempt_id=latest.id):
        evidence.measured_level = 5
    db_session.commit()
    for result in recommend(db_session, test_user.id).recommendations:
        assert result.confidence == 'none' and not result.skills_meeting_requirements
        assert all(s.evidence[0].disposition == 'invalid_provenance'
                   for s in result.skills_with_insufficient_or_missing_evidence)
