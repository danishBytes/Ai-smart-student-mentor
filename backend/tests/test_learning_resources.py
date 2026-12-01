"""Synthetic fixtures live only in rolled-back test transactions."""
from datetime import timedelta
from decimal import Decimal
import pytest
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from app.models.learning_resource import LearningResource, ResourceSkill
from app.models.student_profile import StudentProfile
from app.schemas.learning_resources import ResourceWrite
from app.services.learning_resource_service import recommend
from tests.test_skill_gaps import catalog, complete

PATH = '/api/v1/intelligence/learning-resources'


def resource(db, skills, **overrides):
    values = dict(title='Test fixture', url='https://example.com/test-fixture', resource_type='article',
                  difficulty='intermediate', estimated_duration_minutes=120, language='en')
    values.update(overrides)
    row = LearningResource(**values)
    db.add(row)
    db.flush()
    for skill in skills:
        db.add(ResourceSkill(resource_id=row.id, skill_id=skill.id))
    db.commit()
    return row


@pytest.fixture
def ready(db_session, test_user, catalog):
    complete(db_session, test_user, catalog[0])
    return resource(db_session, [catalog[0][2][1]])


def test_response(client, auth_headers, catalog, ready):
    response = client.get(PATH, headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body == client.get(PATH, headers=auth_headers).json()
    assert body['rule_version'] == 'learning-resources-v1.0.0'
    item = body['recommendations'][0]
    assert Decimal(item['score']) == Decimal('.75') and item['rank'] == 1
    assert item['skill_coverage'][0]['measured_level'] == 1
    assert item['skill_coverage'][0]['gap'] == 3
    assert item['skill_coverage'][0]['evidence'][0]['disposition'] == 'selected'
    assert item['explanations'] and item['estimated_weeks'] is None
    assert 'correct_answer' not in response.text and 'submitted_answer' not in response.text


def test_filtering(db_session, test_user, catalog, ready):
    from app.models.intelligence import CareerSkillRequirement
    db_session.query(CareerSkillRequirement).filter_by(career_role_id=catalog[1].id,
        skill_id=catalog[0][2][0].id).one().required_level = 1  # A met requirement is filtered out.
    resource(db_session, [catalog[0][2][1]], is_active=False)
    resource(db_session, [catalog[0][2][0]])
    resource(db_session, [catalog[2]])
    resource(db_session, [])
    assert [r.resource.id for r in recommend(db_session, test_user.id).recommendations] == [ready.id]
    catalog[0][2][1].is_active = False
    db_session.commit()
    assert not recommend(db_session, test_user.id).recommendations


def test_missing_evidence(db_session, test_user, catalog):
    resource(db_session, [catalog[2]], difficulty='beginner')
    report = recommend(db_session, test_user.id)
    assert report.status == 'missing_evidence' and not report.recommendations
    assert all(s.measured_level is None and s.gap is None for s in report.skill_gap_context.skills)


@pytest.mark.parametrize('days', [181, -1])
def test_expired(db_session, test_user, catalog, ready, days):
    result = complete(db_session, test_user, catalog[0])
    assert recommend(db_session, test_user.id, now=result.completed_at + timedelta(days=days)).status == 'missing_evidence'


def test_invalid_provenance(db_session, test_user, catalog, ready):
    from app.models.intelligence import StudentSkillEvidence
    latest = complete(db_session, test_user, catalog[0])
    for evidence in db_session.query(StudentSkillEvidence).filter_by(assessment_attempt_id=latest.id):
        evidence.measured_level = 5
    db_session.commit()
    assert recommend(db_session, test_user.id).status == 'missing_evidence'


def test_factors(db_session, test_user, catalog, ready):
    profile = db_session.query(StudentProfile).filter_by(user_id=test_user.id).one()
    profile.weekly_learning_hours = 1
    profile.preferred_learning_style = ' VIDEO '
    video = resource(db_session, [catalog[0][2][1]], resource_type='video')
    easy = resource(db_session, [catalog[0][2][1]], difficulty='beginner')
    report = recommend(db_session, test_user.id)
    assert [r.resource.id for r in report.recommendations] == [easy.id, video.id, ready.id]
    assert [r.score for r in report.recommendations] == [Decimal('.75'), Decimal('.4125'), Decimal('.375')]
    assert all(r.estimated_weeks == 2 for r in report.recommendations)
    profile.weekly_learning_hours = 2
    db_session.commit()
    assert recommend(db_session, test_user.id).recommendations[0].score == Decimal('1.5')
    profile.weekly_learning_hours = 0
    db_session.commit()
    assert recommend(db_session, test_user.id).status == 'no_available_time'


def test_gap_weights(db_session, test_user, catalog, ready):
    complete(db_session, test_user, catalog[0], wrong=True)
    first = resource(db_session, [catalog[0][2][0]], difficulty='beginner')
    both = resource(db_session, catalog[0][2][:2], difficulty='beginner')
    report = recommend(db_session, test_user.id)
    assert [r.resource.id for r in report.recommendations] == [both.id, first.id, ready.id]
    assert [r.score for r in report.recommendations] == [4, 2, 1]


def test_ties(db_session, test_user, catalog, ready):
    first = resource(db_session, [catalog[0][2][1]], title='A resource')
    tied = resource(db_session, [catalog[0][2][1]])
    assert [r.resource.id for r in recommend(db_session, test_user.id).recommendations] == [first.id, *sorted([ready.id, tied.id], key=str)]


@pytest.mark.parametrize('field,value', [
    ('url', 'javascript:alert(1)'), ('url', 'file:///tmp/a'), ('url', 'https://user:pass@example.com'),
    ('url', 'http://localhost/a'), ('url', 'http://127.0.0.1/a'), ('url', 'http://[::1]/a'),
    ('url', 'https://example.com/ bad'), ('url', 'bad'), ('title', ' '),
    ('estimated_duration_minutes', 0), ('estimated_duration_minutes', -1), ('estimated_duration_minutes', True),
    ('difficulty', 'expert'), ('resource_type', 'other'), ('language', ''), ('access', 'maybe')])
def test_validation(field, value):
    payload = dict(title='Test', url='https://example.com', resource_type='article', difficulty='beginner', estimated_duration_minutes=30, language='en')
    payload[field] = value
    with pytest.raises(ValidationError):
        ResourceWrite.model_validate(payload)


def test_invalid_stored_url(db_session, test_user, catalog, ready):
    db_session.execute(text('UPDATE learning_resources SET url=:url WHERE id=:id'), dict(url='https://user:password@example.com', id=ready.id))
    db_session.commit()
    db_session.expire_all()
    report = recommend(db_session, test_user.id)
    assert report.excluded_invalid_resources == 1 and not report.recommendations


def test_write_validation(db_session, catalog):
    with pytest.raises(ValidationError), db_session.begin_nested():
        resource(db_session, [], url='ftp://example.com')
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.execute(text("INSERT INTO learning_resources (id,title,url,resource_type,difficulty,estimated_duration_minutes,language) VALUES (gen_random_uuid(),'x','https://example.com','article','beginner',0,'en')"))


def test_context(client, auth_headers, db_session, test_user):
    assert client.get(PATH, headers=auth_headers).json()['status'] == 'missing_profile'
    profile = StudentProfile(user_id=test_user.id)
    db_session.add(profile)
    db_session.commit()
    assert client.get(PATH, headers=auth_headers).json()['status'] == 'missing_target_role'
    profile.target_role = 'missing'
    db_session.commit()
    assert client.get(PATH, headers=auth_headers).json()['status'] == 'unmapped_career'


def test_empty_catalog(db_session, test_user, catalog):
    assert recommend(db_session, test_user.id).status == 'empty_resource_catalog'


def test_isolation(client, auth_headers, second_auth_headers, second_user, db_session, test_user, catalog):
    complete(db_session, second_user, catalog[0])
    resource(db_session, [catalog[0][2][1]])
    response = client.get(PATH + f'?user_id={second_user.id}', headers=auth_headers)
    assert response.json()['status'] == 'missing_evidence'
    assert str(second_user.id) not in response.text
    assert client.get(PATH, headers=second_auth_headers).json()['status'] == 'missing_profile'
    db_session.add(StudentProfile(user_id=second_user.id, target_role='software-engineer'))
    db_session.commit()
    assert client.get(PATH, headers=second_auth_headers).json()['status'] == 'ready'
    assert client.get(PATH, headers=auth_headers).json()['status'] == 'missing_evidence'


@pytest.mark.parametrize('fixture,code', [(None, 401), ('admin_auth_headers', 403), ('super_admin_auth_headers', 403)])
def test_auth(client, request, fixture, code):
    assert client.get(PATH, headers=request.getfixturevalue(fixture) if fixture else {}).status_code == code
