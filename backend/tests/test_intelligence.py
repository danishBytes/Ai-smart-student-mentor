"""Synthetic, rollback-only fixtures; never reference seeds or training data."""
from datetime import datetime, timezone
from uuid import uuid4
import pytest
from sqlalchemy.exc import IntegrityError
from app.models import intelligence as m

BASE = '/api/v1'


@pytest.fixture
def catalog(db_session):
    skill = m.Skill(name='Python', slug='python', category='programming')
    career = m.CareerRole(name='Developer', slug='developer')
    assessment = m.Assessment(title='Test assessment', category='programming', difficulty='beginner')
    db_session.add_all([skill, career, assessment])
    db_session.flush()
    question = m.AssessmentQuestion(assessment_id=assessment.id, skill_id=skill.id, question_text='Choose A', question_type='single_choice', options=['A', 'B'], correct_answer='A', points=2, explanation='Secret explanation')
    db_session.add(question)
    db_session.commit()
    return skill, career, assessment, question


@pytest.fixture
def records(db_session, catalog, test_user):
    skill, _, assessment, question = catalog
    attempt = m.AssessmentAttempt(user_id=test_user.id, assessment_id=assessment.id, max_score=2, score=2, status='completed', started_at=datetime.now(timezone.utc), completed_at=datetime.now(timezone.utc))
    db_session.add(attempt)
    db_session.flush()
    response = m.AssessmentResponse(attempt_id=attempt.id, assessment_id=assessment.id, question_id=question.id, submitted_answer='A', awarded_points=2, is_correct=True)
    evidence = m.StudentSkillEvidence(user_id=test_user.id, skill_id=skill.id, assessment_attempt_id=attempt.id, measured_level=1)
    db_session.add_all([response, evidence])
    db_session.commit()
    return attempt, evidence


def test_catalog_retrieval_privacy(client, auth_headers, catalog):
    skill, career, assessment, question = catalog
    for path in ('skills', 'careers', 'assessments'):
        assert len(client.get(f'{BASE}/{path}', headers=auth_headers).json()) == 1
    assert client.get(f'{BASE}/careers/{career.id}', headers=auth_headers).json()['requirements'] == []
    result = client.get(f'{BASE}/assessments/{assessment.id}', headers=auth_headers)
    assert result.status_code == 200
    q = result.json()['questions'][0]
    assert q['id'] == str(question.id)
    assert q['options'] == ['A', 'B']
    assert 'correct_answer' not in q and 'explanation' not in q
    assert 'Secret explanation' not in result.text


@pytest.mark.parametrize('path', ['skills', 'careers', 'assessments', 'users/me/assessment-attempts', 'users/me/skill-evidence'])
def test_auth_required(client, path):
    assert client.get(f'{BASE}/{path}').status_code == 401


@pytest.mark.parametrize('path,payload', [('skills', {'name':'Python', 'slug':' PYTHON ', 'category':'code'}), ('careers', {'name':'Developer', 'slug':' DEVELOPER '})])
def test_duplicate_slugs(client, admin_auth_headers, catalog, path, payload):
    assert client.post(f'{BASE}/admin/{path}', headers=admin_auth_headers, json=payload).status_code == 409
    payload['slug'] = ' New__Reference '
    created = client.post(f'{BASE}/admin/{path}', headers=admin_auth_headers, json=payload)
    assert created.status_code == 201
    assert created.json()['slug'] == 'new-reference'
    payload['is_active'] = False
    assert client.put(f"{BASE}/admin/{path}/{created.json()['id']}", headers=admin_auth_headers, json=payload).status_code == 200
    assert len(client.get(f'{BASE}/{path}', headers=admin_auth_headers).json()) == 1
    assert len(client.get(f'{BASE}/admin/{path}', headers=admin_auth_headers).json()) == 2


def test_requirements(client, admin_auth_headers, auth_headers, catalog):
    skill, career, _, _ = catalog
    path = f'{BASE}/admin/careers/{career.id}/requirements'
    payload = {'skill_id':str(skill.id), 'required_level':3, 'importance_weight':'0.5'}
    result = client.post(path, headers=admin_auth_headers, json=payload)
    assert result.status_code == 201
    assert client.post(path, headers=admin_auth_headers, json=payload).status_code == 409
    detail = client.get(f'{BASE}/careers/{career.id}', headers=auth_headers).json()
    assert detail['requirements'][0]['required_level'] == 3
    item = path + '/' + result.json()['id']
    assert client.put(item, headers=admin_auth_headers, json={**payload, 'required_level':5}).status_code == 200
    assert client.delete(item, headers=admin_auth_headers).status_code == 204


@pytest.mark.parametrize('field,value', [('required_level',-1), ('required_level',6), ('required_level',1.5), ('required_level',True), ('importance_weight',0), ('importance_weight',-1), ('importance_weight',1.1), ('importance_weight','NaN'), ('importance_weight','0.123456')])
def test_invalid_requirement(client, admin_auth_headers, catalog, field, value):
    skill, career, _, _ = catalog
    payload = {'skill_id':str(skill.id), 'required_level':3, 'importance_weight':0.5, field:value}
    assert client.post(f'{BASE}/admin/careers/{career.id}/requirements', headers=admin_auth_headers, json=payload).status_code == 422


def test_question_management(client, admin_auth_headers, catalog):
    skill, _, assessment, question = catalog
    path = f'{BASE}/admin/assessments/{assessment.id}/questions'
    result = client.get(path, headers=admin_auth_headers)
    assert result.json()[0]['correct_answer'] == 'A'
    payload = {'skill_id':str(skill.id), 'question_text':'True?', 'question_type':'true_false', 'correct_answer':True, 'points':1}
    created = client.post(path, headers=admin_auth_headers, json=payload)
    assert created.status_code == 201
    item = path + '/' + created.json()['id']
    assert client.put(item, headers=admin_auth_headers, json={**payload,'correct_answer':False}).status_code == 200
    assert client.delete(item, headers=admin_auth_headers).status_code == 204
    assert client.put(path + '/' + str(uuid4()), headers=admin_auth_headers, json=payload).status_code == 404


@pytest.mark.parametrize('change', [{'question_type':'true_false','correct_answer':1,'options':None}, {'points':0}, {'points':True}, {'question_type':'essay'}, {'correct_answer':'C'}, {'options':['A','A']}, {'options':None}, {'question_text':'  '}, {'question_type':'true_false','correct_answer':'yes','options':None}])
def test_question_validation(client, admin_auth_headers, catalog, change):
    skill, _, assessment, _ = catalog
    payload = {'skill_id':str(skill.id), 'question_text':'Choose A', 'question_type':'single_choice', 'options':['A','B'], 'correct_answer':'A', 'points':2, **change}
    assert client.post(f'{BASE}/admin/assessments/{assessment.id}/questions', headers=admin_auth_headers, json=payload).status_code == 422


def test_student_ownership(client, auth_headers, second_auth_headers, admin_auth_headers, records):
    attempt, evidence = records
    for path, record in [('assessment-attempts', attempt), ('skill-evidence', evidence)]:
        url = f'{BASE}/users/me/{path}'
        assert len(client.get(url, headers=auth_headers).json()) == 1
        assert client.get(url, headers=second_auth_headers).json() == []
        assert client.get(url + f'/{record.id}', headers=auth_headers).status_code == 200
        assert client.get(url + f'/{record.id}', headers=second_auth_headers).status_code == 404
        assert client.get(url, headers=admin_auth_headers).status_code == 403
    detail = client.get(f'{BASE}/users/me/assessment-attempts/{attempt.id}', headers=auth_headers).json()
    assert len(detail['responses']) == 1
    assert 'correct_answer' not in str(detail)


def test_all_management_routes_protected(client, auth_headers, catalog):
    skill, career, assessment, question = catalog
    paths = ['skills', 'careers', 'assessments', f'careers/{career.id}/requirements', f'assessments/{assessment.id}/questions']
    for path in paths:
        assert client.post(f'{BASE}/admin/{path}', headers=auth_headers, json={}).status_code == 403
    for path in ['skills', 'careers', 'assessments', f'assessments/{assessment.id}/questions']:
        assert client.get(f'{BASE}/admin/{path}', headers=auth_headers).status_code == 403
    for method, path in [('put',f'skills/{skill.id}'), ('put',f'careers/{career.id}'), ('put',f'assessments/{assessment.id}'), ('put',f'careers/{career.id}/requirements/{uuid4()}'), ('delete',f'careers/{career.id}/requirements/{uuid4()}'), ('put',f'assessments/{assessment.id}/questions/{question.id}'), ('delete',f'assessments/{assessment.id}/questions/{question.id}')]:
        kwargs = {'json':{}} if method == 'put' else {}
        assert getattr(client, method)(f'{BASE}/admin/{path}', headers=auth_headers, **kwargs).status_code == 403


def test_super_admin(client, super_admin_auth_headers):
    assert client.post(f'{BASE}/admin/careers', headers=super_admin_auth_headers, json={'name':'Role','slug':'role'}).status_code == 201


def test_question_history_immutable(client, admin_auth_headers, catalog, records):
    _, _, assessment, question = catalog
    assert client.delete(f'{BASE}/admin/assessments/{assessment.id}/questions/{question.id}', headers=admin_auth_headers).status_code == 409


def fails(db, record):
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.add(record)
            db.flush()


def test_database_constraints(db_session, catalog, records, second_user):
    skill, career, assessment, question = catalog
    attempt, evidence = records
    fails(db_session, m.Skill(name='Duplicate', slug='python', category='code'))
    fails(db_session, m.CareerRole(name='Duplicate', slug='developer'))
    fails(db_session, m.Skill(name='Bad', slug='NOT-CANONICAL', category='code'))
    for level, weight in [(-1,0.5),(6,0.5),(3,0),(3,1.1)]:
        fails(db_session, m.CareerSkillRequirement(career_role_id=career.id,skill_id=skill.id,required_level=level,importance_weight=weight))
    fails(db_session, m.StudentSkillEvidence(user_id=second_user.id, skill_id=skill.id, assessment_attempt_id=attempt.id, measured_level=2))
    for level in [-1,6]:
        # A fresh attempt avoids uniqueness masking the level constraint.
        fresh = m.AssessmentAttempt(user_id=attempt.user_id, assessment_id=assessment.id, max_score=2)
        db_session.add(fresh)
        db_session.flush()
        fails(db_session, m.StudentSkillEvidence(user_id=attempt.user_id, skill_id=skill.id, assessment_attempt_id=fresh.id, measured_level=level))
    assert attempt.assessment.id == assessment.id
    assert attempt.responses[0].question.id == question.id
    assert evidence.assessment_attempt.user_id == attempt.user_id
    assert evidence.skill.id == skill.id


def test_cross_assessment_response(db_session, catalog, records):
    skill, _, assessment, _ = catalog
    attempt, _ = records
    other = m.Assessment(title='Other', category='code', difficulty='beginner')
    db_session.add(other)
    db_session.flush()
    question = m.AssessmentQuestion(assessment_id=other.id, skill_id=skill.id, question_text='True?', question_type='true_false', correct_answer=True, points=1)
    db_session.add(question)
    db_session.flush()
    for assessment_id in [assessment.id, other.id]:
        fails(db_session, m.AssessmentResponse(attempt_id=attempt.id, assessment_id=assessment_id, question_id=question.id, submitted_answer=True, awarded_points=1, is_correct=True))


@pytest.mark.parametrize('change', [{'points':0}, {'question_type':'essay'}, {'options':None}, {'correct_answer':'C'}])
def test_database_question_validation(db_session, catalog, change):
    skill, _, assessment, _ = catalog
    values = dict(assessment_id=assessment.id, skill_id=skill.id, question_text='Choose', question_type='single_choice', options=['A','B'], correct_answer='A', points=1)
    fails(db_session, m.AssessmentQuestion(**{**values, **change}))


def test_inactive_and_missing(client, auth_headers, catalog, db_session):
    _, career, assessment, _ = catalog
    career.is_active = assessment.is_active = False
    db_session.commit()
    for path, record in [('careers',career),('assessments',assessment)]:
        assert client.get(f'{BASE}/{path}', headers=auth_headers).json() == []
        assert client.get(f'{BASE}/{path}/{record.id}', headers=auth_headers).status_code == 404
        assert client.get(f'{BASE}/{path}/{uuid4()}', headers=auth_headers).status_code == 404
    assert client.get(f'{BASE}/skills?limit=101', headers=auth_headers).status_code == 422

@pytest.mark.parametrize('score,max_score,status,completed', [(-1,2,'in_progress',None), (3,2,'in_progress',None), (0,-1,'in_progress',None), (0,2,'invalid',None), (0,2,'completed',None)])
def test_attempt_constraints(db_session, catalog, test_user, score, max_score, status, completed):
    fails(db_session, m.AssessmentAttempt(user_id=test_user.id, assessment_id=catalog[2].id, score=score, max_score=max_score, status=status, completed_at=completed))


def test_duplicate_requirement_and_response_constraints(db_session, catalog, records):
    skill, career, assessment, question = catalog
    attempt, _ = records
    requirement = m.CareerSkillRequirement(career_role=career, skill=skill, required_level=3, importance_weight=1)
    db_session.add(requirement)
    db_session.flush()
    assert career.requirements[0].skill.id == skill.id
    fails(db_session, m.CareerSkillRequirement(career_role_id=career.id, skill_id=skill.id, required_level=2, importance_weight=1))
    fails(db_session, m.AssessmentResponse(attempt_id=attempt.id, assessment_id=assessment.id, question_id=question.id, submitted_answer='A', awarded_points=2, is_correct=True))
    fresh = m.AssessmentAttempt(user_id=attempt.user_id, assessment_id=assessment.id, max_score=2)
    db_session.add(fresh)
    db_session.flush()
    for points, correct in [(-1,False),(1,False)]:
        fails(db_session, m.AssessmentResponse(attempt_id=fresh.id, assessment_id=assessment.id, question_id=question.id, submitted_answer='B', awarded_points=points, is_correct=correct))


def test_assessment_admin_create_update(client, admin_auth_headers):
    payload = {'title':'Catalog entry','category':'code','difficulty':'beginner'}
    created = client.post(f'{BASE}/admin/assessments', headers=admin_auth_headers, json=payload)
    assert created.status_code == 201
    item = f"{BASE}/admin/assessments/{created.json()['id']}"
    assert client.put(item, headers=admin_auth_headers, json={**payload,'difficulty':'advanced'}).json()['difficulty'] == 'advanced'
    assert client.put(item, headers=admin_auth_headers, json={**payload,'difficulty':'expert'}).status_code == 422
