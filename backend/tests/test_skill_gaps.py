from datetime import timedelta
from decimal import Decimal

import pytest

from app.models import intelligence as m
from app.models.student_profile import StudentProfile
from app.schemas.intelligence import AttemptSubmit
from app.services import assessment_service, skill_gap_service
from tests.test_assessment_execution import make_assessment, answers

PATH = '/api/v1/intelligence/skill-gaps'


@pytest.fixture
def catalog(db_session, test_user):
    data = make_assessment(db_session)
    career = m.CareerRole(name='Software Engineer', slug='software-engineer')
    missing = m.Skill(name='Unassessed', slug='unassessed', category='test')
    db_session.add_all([career, missing])
    db_session.flush()
    for skill, level, weight in zip([*data[2], missing], [2, 4, 3, 1], ['1', '.5', '1', '1']):
        db_session.add(m.CareerSkillRequirement(career_role_id=career.id, skill_id=skill.id,
                                               required_level=level, importance_weight=Decimal(weight)))
    db_session.add(StudentProfile(user_id=test_user.id, target_role=' Software_Engineer '))
    db_session.commit()
    return data, career, missing


def complete(db, user, data, wrong=False):
    attempt = assessment_service.start(db, data[0].id, user.id)
    payload = answers(data)
    if wrong:
        for answer in payload['answers']:
            answer['submitted_answer'] = 'B' if isinstance(answer['submitted_answer'], str) else False
    return assessment_service.submit(db, attempt.id, user.id, AttemptSubmit.model_validate(payload))


def by_skill(report):
    return {str(skill['skill_id']): skill for skill in report['skills']}


def test_complete_gap_missing_insufficient_and_determinism(client, auth_headers, db_session, test_user, catalog):
    data, _, missing = catalog
    result = complete(db_session, test_user, data)
    response = client.get(PATH, headers=auth_headers)
    assert response.status_code == 200
    report = response.json()
    assert report == client.get(PATH, headers=auth_headers).json()
    assert report['rule_version'] == 'skill-gaps-v2.0.0'
    assert report['summary'] == dict(total_skills=4, requirement_met=0, skill_gap=2,
                                     no_assessment_evidence=1, insufficient_evidence=1)
    skills = by_skill(report)
    met, gap, small = [skills[str(s.id)] for s in data[2]]
    assert (met['measured_level'], met['gap'], met['status']) == (1, 1, 'skill_gap')
    assert (gap['gap'], Decimal(gap['priority_score']), gap['priority_rank']) == (3, Decimal('1.5'), 1)
    assert small['evidence'][0]['disposition'] == 'insufficient_questions'
    assert small['evidence'][0]['question_count'] == 1
    for unknown in [small, skills[str(missing.id)]]:
        assert unknown['measured_level'] is None and unknown['gap'] is None
        assert unknown['priority_score'] is None and unknown['priority_rank'] is None
    assert met['evidence'][0]['attempt_id'] == str(result.id)
    assert met['evidence'][0]['evidence_id'] in [str(e.id) for e in result.evidence]
    assert 'correct_answer' not in response.text and 'submitted_answer' not in response.text


def test_history_latest_lower_overrides_and_weights(client, auth_headers, db_session, test_user, catalog):
    data, _, _ = catalog
    first = complete(db_session, test_user, data)
    second = complete(db_session, test_user, data, wrong=True)
    requirements = db_session.query(m.CareerSkillRequirement).filter(
        m.CareerSkillRequirement.skill_id.in_([s.id for s in data[2][:2]])).all()
    for req in requirements:
        req.required_level = 4
    db_session.commit()
    skills = by_skill(client.get(PATH, headers=auth_headers).json())
    high, low = [skills[str(s.id)] for s in data[2][:2]]
    assert (high['priority_rank'], low['priority_rank']) == (1, 2)
    assert Decimal(high['priority_score']) == 4 and Decimal(low['priority_score']) == 2
    for skill in [high, low]:
        assert skill['measured_level'] == 0
        assert [e['attempt_id'] for e in skill['evidence']] == [str(second.id), str(first.id)]
        assert [e['disposition'] for e in skill['evidence']] == ['selected', 'superseded']


def test_partial_score_and_tied_history(db_session, test_user, catalog):
    data, _, _ = catalog
    first = complete(db_session, test_user, data)
    attempt = assessment_service.start(db_session, data[0].id, test_user.id)
    payload = answers(data)
    payload['answers'][0]['submitted_answer'] = 'B'  # 2/4 points -> level 1
    second = assessment_service.submit(db_session, attempt.id, test_user.id, AttemptSubmit.model_validate(payload))
    # Explicit tie policy: completion descending, then UUID descending.
    stored = db_session.get(m.AssessmentAttempt, second.id)
    stored.started_at = first.started_at
    stored.completed_at = first.completed_at
    for evidence in db_session.query(m.StudentSkillEvidence).filter_by(assessment_attempt_id=second.id):
        evidence.recorded_at = first.completed_at
    db_session.commit()
    selected = max([first, second], key=lambda a: str(a.id))
    report = skill_gap_service.analyze(db_session, test_user.id)
    skill = next(s for s in report.skills if s.skill_id == data[2][0].id)
    assert skill.evidence[0].attempt_id == selected.id
    assert skill.measured_level == 1  # Both samples have only 3 questions; v2 requires 5 for Developing.
    assert skill.gap == 2 - skill.measured_level
    assert next(e.measured_level for e in second.evidence if e.skill_id == skill.skill_id) == 1


@pytest.mark.parametrize('days,expected', [(180, 'available'), (181, 'insufficient_evidence'), (-1, 'insufficient_evidence')])
def test_age_boundary(db_session, test_user, catalog, days, expected):
    data, _, _ = catalog
    result = complete(db_session, test_user, data)
    report = skill_gap_service.analyze(db_session, test_user.id, now=result.completed_at + timedelta(days=days))
    skill = next(s for s in report.skills if s.skill_id == data[2][0].id)
    assert skill.evidence_status == expected
    if expected != 'available':
        assert skill.measured_level is None and skill.evidence[0].disposition == 'stale'


def test_recent_insufficient_does_not_fall_back_or_pool(db_session, test_user, catalog):
    data, _, _ = catalog
    complete(db_session, test_user, data)
    short = m.Assessment(title='Short followup', category='test', difficulty='beginner')
    db_session.add(short)
    db_session.flush()
    q = m.AssessmentQuestion(assessment_id=short.id, skill_id=data[2][0].id,
        question_text='Sample', question_type='true_false', correct_answer=True, points=1)
    db_session.add(q)
    db_session.commit()
    for _ in range(3):
        complete(db_session, test_user, (short, [q], []))
    report = skill_gap_service.analyze(db_session, test_user.id)
    skill = next(s for s in report.skills if s.skill_id == q.skill_id)
    assert skill.status == 'insufficient_evidence' and skill.measured_level is None
    assert len(skill.evidence) == 4


@pytest.mark.parametrize('target,expected', [(None, 'missing_target_role'), (' ', 'missing_target_role'),
    ('Software developer', 'unmapped_career'), ('software-engineer!', 'unmapped_career')])
def test_target_failures(client, auth_headers, db_session, test_user, catalog, target, expected):
    profile = db_session.query(StudentProfile).filter_by(user_id=test_user.id).one()
    profile.target_role = target
    db_session.commit()
    report = client.get(PATH, headers=auth_headers).json()
    assert report['status'] == expected and report['skills'] == [] and report['career'] is None


def test_missing_profile(client, auth_headers):
    response = client.get(PATH, headers=auth_headers)
    assert response.status_code == 200 and response.json()['status'] == 'missing_profile'


def test_no_evidence_and_ownership(client, auth_headers, second_auth_headers, second_user, db_session, catalog):
    data, _, _ = catalog
    other = complete(db_session, second_user, data)
    response = client.get(PATH + f'?user_id={second_user.id}&target_role=other', headers=auth_headers)
    assert response.status_code == 200
    assert response.json()['summary']['no_assessment_evidence'] == 4
    assert str(other.id) not in response.text
    assert client.get(PATH, headers=second_auth_headers).json()['status'] == 'missing_profile'


@pytest.mark.parametrize('headers_fixture,code', [(None, 401), ('admin_auth_headers', 403), ('super_admin_auth_headers', 403)])
def test_authorization(client, request, headers_fixture, code):
    headers = request.getfixturevalue(headers_fixture) if headers_fixture else {}
    assert client.get(PATH, headers=headers).status_code == code


def test_active_catalog_and_current_target(client, auth_headers, db_session, test_user, catalog):
    data, career, _ = catalog
    career.is_active = False
    db_session.commit()
    assert client.get(PATH, headers=auth_headers).json()['status'] == 'unmapped_career'
    career.is_active = True
    db_session.query(m.Skill).update({'is_active': False})
    db_session.commit()
    assert client.get(PATH, headers=auth_headers).json()['status'] == 'no_active_requirements'
    profile = db_session.query(StudentProfile).filter_by(user_id=test_user.id).one()
    profile.target_role = 'new-career'
    db_session.commit()
    assert client.get(PATH, headers=auth_headers).json()['status'] == 'unmapped_career'


@pytest.mark.parametrize('corruption', ['level', 'unrelated', 'missing'])
def test_invalid_evidence(db_session, test_user, catalog, corruption):
    data, _, missing = catalog
    result = complete(db_session, test_user, data)
    evidence = db_session.query(m.StudentSkillEvidence).filter_by(
        assessment_attempt_id=result.id, skill_id=data[2][0].id).one()
    skill_id = evidence.skill_id
    if corruption == 'level':
        evidence.measured_level = 5
    elif corruption == 'unrelated':
        evidence.skill_id = missing.id
        skill_id = missing.id
    else:
        db_session.delete(evidence)
    db_session.commit()
    report = skill_gap_service.analyze(db_session, test_user.id)
    skill = next(s for s in report.skills if s.skill_id == skill_id)
    assert skill.measured_level is None and skill.status == 'insufficient_evidence'
    assert skill.evidence[0].disposition == ('missing_evidence' if corruption == 'missing' else 'invalid_provenance')
