"""Phase 9 uses synthetic data inside the existing rollback-only test harness."""
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.models.intelligence import CareerRole, CareerSkillRequirement, StudentSkillEvidence
from app.models.learning_progress import LearningRoadmap, ResourceProgress
from app.models.student_profile import StudentProfile
from app.services import learning_progress_service as service
from tests.test_learning_resources import resource
from tests.test_skill_gaps import catalog, complete

PATH = '/api/v1/learning-progress'


@pytest.fixture
def prepared(db_session, test_user, catalog):
    complete(db_session, test_user, catalog[0])
    profile = db_session.query(StudentProfile).filter_by(user_id=test_user.id).one()
    profile.weekly_learning_hours = 1
    db_session.commit()
    return resource(db_session, [catalog[0][2][1]])


def generate(client, headers):
    response = client.post(PATH + '/roadmaps', headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def learning(roadmap):
    return next(m for m in roadmap['milestones'] if m['kind'] == 'learning')


def resource_path(milestone):
    return PATH + f"/milestones/{milestone['id']}/resources/{milestone['resources'][0]['id']}"


def test_generation_determinism(client, auth_headers, prepared, catalog):
    roadmap = generate(client, auth_headers)
    assert roadmap == generate(client, auth_headers)
    assert roadmap == client.get(PATH + '/roadmaps/active', headers=auth_headers).json()
    assert roadmap['target_career']['id'] == str(catalog[1].id)
    m = learning(roadmap)
    assert m['resources'][0]['id'] == str(prepared.id)
    assert m['skills'][0]['skill_id'] == str(catalog[0][2][1].id)
    assert m['status'] == 'recommended' and m['explanations']
    assert (m['scheduled_start_week'], m['scheduled_end_week']) == (1, 2)
    assert m['estimated_effort_minutes'] == 120
    assert len([m for m in roadmap['milestones'] if m['status'] == 'needs_reassessment']) == 2
    assert client.get(PATH + '/roadmaps/history', headers=auth_headers).json() == []


def test_priority_and_combined_budget(client, auth_headers, db_session, test_user, catalog, prepared):
    complete(db_session, test_user, catalog[0], wrong=True)
    db_session.query(CareerSkillRequirement).filter_by(career_role_id=catalog[1].id,
        skill_id=catalog[0][2][0].id).one().required_level = 4
    first = resource(db_session, [catalog[0][2][0]], difficulty='beginner', estimated_duration_minutes=90)
    roadmap = generate(client, auth_headers)
    a, b = roadmap['milestones'][:2]
    assert [a['resources'][0]['id'], b['resources'][0]['id']] == [str(first.id), str(prepared.id)]
    assert Decimal(a['priority_score']) > Decimal(b['priority_score'])
    assert (a['scheduled_start_week'], a['scheduled_end_week']) == (1, 2)
    assert (b['scheduled_start_week'], b['scheduled_end_week']) == (2, 4)


def test_shared_resource_once(client, auth_headers, db_session, test_user, catalog):
    complete(db_session, test_user, catalog[0], wrong=True)
    shared = resource(db_session, catalog[0][2][:2], difficulty='beginner')
    roadmap = generate(client, auth_headers)
    rows = [m for m in roadmap['milestones'] if m['kind'] == 'learning']
    assert len(rows) == 1 and len(rows[0]['skills']) == 2
    assert rows[0]['resources'][0]['id'] == str(shared.id)


def test_progress_completion_and_hours(client, auth_headers, db_session, test_user, prepared):
    roadmap = generate(client, auth_headers)
    m = learning(roadmap)
    url = resource_path(m)
    evidence_count = db_session.query(StudentSkillEvidence).count()
    assert client.patch(PATH + f"/milestones/{m['id']}", headers=auth_headers,
                        json={'status': 'completed'}).status_code == 409
    response = client.patch(PATH + f"/milestones/{m['id']}", headers=auth_headers, json={'status': 'in_progress'})
    assert learning(response.json())['status'] == 'in_progress'
    response = client.put(url, headers=auth_headers, json={'percent': 50, 'minutes_spent': 35})
    assert response.status_code == 200 and response.json()['completed_at'] is None
    current = client.get(PATH + '/roadmaps/active', headers=auth_headers).json()
    assert learning(current)['remaining_effort_minutes'] == 60
    assert client.get(PATH + '/summary', headers=auth_headers).json()['total_completed_learning_hours'] == 0
    payload = {'minutes_spent': 90}
    result = client.post(url + '/complete', headers=auth_headers, json=payload)
    assert result.status_code == 200
    assert result.json() == client.post(url + '/complete', headers=auth_headers, json=payload).json()
    assert result.json()['completion_source'] == 'student_report'
    summary = client.get(PATH + '/summary', headers=auth_headers).json()
    assert summary['total_completed_learning_hours'] == 1.5
    assert summary['total_reported_learning_hours'] == 1.5
    assert summary['completed_resources'] == summary['active_completed_milestones'] == 1
    completed = learning(summary['active_roadmap'])
    assert completed['status'] == 'completed' and completed['reassessment_required']
    assert completed['remaining_effort_minutes'] == 0
    assert client.patch(PATH + f"/milestones/{m['id']}", headers=auth_headers,
                        json={'status': 'completed'}).status_code == 200
    assert db_session.query(StudentSkillEvidence).count() == evidence_count
    assert db_session.query(ResourceProgress).filter_by(user_id=test_user.id).count() == 1


def test_adaptation_preserves_history(client, auth_headers, db_session, test_user, catalog, prepared):
    old = generate(client, auth_headers)
    m = learning(old)
    client.post(resource_path(m) + '/complete', headers=auth_headers, json={'minutes_spent': 70})
    before = client.get(PATH + '/roadmaps/active', headers=auth_headers).json()
    complete(db_session, test_user, catalog[0], wrong=True)
    new = client.get(PATH + '/roadmaps/active', headers=auth_headers).json()
    assert new['version'] == 2 and new['id'] != old['id']
    assert learning(new)['status'] == 'completed'
    history = client.get(PATH + '/roadmaps/history', headers=auth_headers).json()
    before['is_active'] = False
    assert history == [before]
    assert client.get(PATH + f"/roadmaps/{old['id']}", headers=auth_headers).json() == before
    assert client.get(PATH + '/summary', headers=auth_headers).json()['total_completed_learning_hours'] == pytest.approx(70 / 60)


def test_target_change(client, auth_headers, db_session, test_user, catalog, prepared):
    old = generate(client, auth_headers)
    new_role = CareerRole(name='Data Analyst', slug='data-analyst')
    db_session.add(new_role)
    db_session.flush()
    db_session.add(CareerSkillRequirement(career_role_id=new_role.id, skill_id=catalog[2].id,
                                        required_level=3, importance_weight=1))
    profile = db_session.query(StudentProfile).filter_by(user_id=test_user.id).one()
    profile.target_role = 'data-analyst'
    db_session.commit()
    new = client.get(PATH + '/roadmaps/active', headers=auth_headers).json()
    assert new['target_career']['id'] == str(new_role.id) and new['version'] == 2
    assert all(m['kind'] == 'reassessment' for m in new['milestones'])
    assert client.get(PATH + '/roadmaps/history', headers=auth_headers).json()[0]['id'] == old['id']


@pytest.mark.parametrize('field,value', [('weekly_learning_hours', 2), ('preferred_learning_style', 'video'), ('learning_goal', 'Practice weekly')])
def test_preferences_adapt(client, auth_headers, db_session, test_user, prepared, field, value):
    old = generate(client, auth_headers)
    m = learning(old)
    client.patch(PATH + f"/milestones/{m['id']}", headers=auth_headers, json={'status': 'in_progress'})
    profile = db_session.query(StudentProfile).filter_by(user_id=test_user.id).one()
    setattr(profile, field, value)
    db_session.commit()
    current = client.get(PATH + '/roadmaps/active', headers=auth_headers).json()
    assert current['version'] == 2 and current[field] == value
    assert learning(current)['status'] == 'in_progress'


@pytest.mark.parametrize('hours', [None, 0])
def test_unknown_and_zero_budget(client, auth_headers, db_session, test_user, prepared, hours):
    profile = db_session.query(StudentProfile).filter_by(user_id=test_user.id).one()
    profile.weekly_learning_hours = hours
    db_session.commit()
    roadmap = generate(client, auth_headers)
    assert all(m['scheduled_start_week'] is None and m['scheduled_end_week'] is None for m in roadmap['milestones'])
    if hours == 0:
        assert roadmap['status'] == 'no_available_time'
        assert not any(m['resources'] for m in roadmap['milestones'])


def test_empty_and_missing_evidence(client, auth_headers, catalog):
    roadmap = generate(client, auth_headers)
    assert roadmap['recommendation_status'] == 'empty_resource_catalog'
    assert all(m['status'] == 'needs_reassessment' for m in roadmap['milestones'])
    assert all(m['skills'][0]['measured_level'] is None and m['skills'][0]['gap'] is None for m in roadmap['milestones'])
    assert not any(m['resources'] for m in roadmap['milestones'])


def test_missing_evidence_with_catalog(client, auth_headers, db_session, catalog):
    resource(db_session, [catalog[2]])
    roadmap = generate(client, auth_headers)
    assert roadmap['recommendation_status'] == 'missing_evidence'
    assert not any(m['resources'] for m in roadmap['milestones'])


def test_missing_profile_and_no_roadmap(client, auth_headers):
    assert client.get(PATH + '/roadmaps/active', headers=auth_headers).json() is None
    assert client.get(PATH + '/summary', headers=auth_headers).json()['active_completion_percent'] == 0
    assert generate(client, auth_headers)['status'] == 'missing_profile'


def test_evidence_expiration(db_session, test_user, catalog, prepared):
    result = complete(db_session, test_user, catalog[0])
    first = service.ensure_active(db_session, test_user.id, create=True, now=result.completed_at)
    second = service.ensure_active(db_session, test_user.id, now=result.completed_at + timedelta(days=181))
    assert first.id != second.id
    assert all(m['status'] == 'needs_reassessment' for m in service.render(db_session, second)['milestones'])


def test_ownership(client, auth_headers, second_auth_headers, prepared):
    roadmap = generate(client, auth_headers)
    m = learning(roadmap)
    other = second_auth_headers
    assert client.get(PATH + f"/roadmaps/{roadmap['id']}", headers=other).status_code == 404
    assert client.patch(PATH + f"/milestones/{m['id']}", headers=other, json={'status': 'in_progress'}).status_code == 404
    assert client.put(resource_path(m), headers=other, json={'percent': 50, 'minutes_spent': 10}).status_code == 404
    assert client.post(resource_path(m) + '/complete', headers=other, json={'minutes_spent': 10}).status_code == 404
    assert client.get(PATH + '/roadmaps/history', headers=other).json() == []
    assert client.get(PATH + '/summary', headers=other).json()['completed_resources'] == 0


@pytest.mark.parametrize('fixture,code', [(None, 401), ('admin_auth_headers', 403), ('super_admin_auth_headers', 403)])
def test_authorization_all_endpoints(client, request, fixture, code):
    headers = request.getfixturevalue(fixture) if fixture else {}
    mid, rid = uuid4(), uuid4()
    calls = [('post', '/roadmaps', None), ('get', '/roadmaps/active', None),
             ('get', '/roadmaps/history', None), ('get', f'/roadmaps/{rid}', None),
             ('get', '/summary', None), ('patch', f'/milestones/{mid}', {'status': 'in_progress'}),
             ('put', f'/milestones/{mid}/resources/{rid}', {'percent': 10, 'minutes_spent': 1}),
             ('post', f'/milestones/{mid}/resources/{rid}/complete', {'minutes_spent': 1})]
    for method, path, payload in calls:
        kwargs = {'json': payload} if payload is not None else {}
        assert getattr(client, method)(PATH + path, headers=headers, **kwargs).status_code == code


def test_invalid_ids_and_states(client, auth_headers, prepared):
    m = learning(generate(client, auth_headers))
    assert client.patch(PATH + f'/milestones/{uuid4()}', headers=auth_headers, json={'status': 'in_progress'}).status_code == 404
    assert client.get(PATH + f'/roadmaps/{uuid4()}', headers=auth_headers).status_code == 404
    assert client.put(PATH + f"/milestones/{m['id']}/resources/{uuid4()}", headers=auth_headers,
                      json={'percent': 1, 'minutes_spent': 1}).status_code == 404
    assert client.get(PATH + '/roadmaps/not-a-uuid', headers=auth_headers).status_code == 422
    url = resource_path(m)
    for payload in ({'percent': 100, 'minutes_spent': 5}, {'percent': -1, 'minutes_spent': 5},
                    {'percent': True, 'minutes_spent': 5}, {'percent': 10, 'minutes_spent': -1},
                    {'percent': 10, 'minutes_spent': 5, 'user_id': str(uuid4())}):
        assert client.put(url, headers=auth_headers, json=payload).status_code == 422
    assert client.put(url, headers=auth_headers, json={'percent': 50, 'minutes_spent': 20}).status_code == 200
    assert client.put(url, headers=auth_headers, json={'percent': 40, 'minutes_spent': 20}).status_code == 409
    assert client.post(url + '/complete', headers=auth_headers, json={'minutes_spent': 19}).status_code == 409


def test_archived_reports_and_snapshots(client, auth_headers, db_session, test_user, prepared):
    old = generate(client, auth_headers)
    m = learning(old)
    profile = db_session.query(StudentProfile).filter_by(user_id=test_user.id).one()
    profile.target_role = 'unmapped'
    db_session.commit()
    current = client.get(PATH + '/roadmaps/active', headers=auth_headers).json()
    assert current['status'] == 'unmapped_career'
    snapshot = client.get(PATH + '/roadmaps/history', headers=auth_headers).json()
    assert client.patch(PATH + f"/milestones/{m['id']}", headers=auth_headers, json={'status': 'in_progress'}).status_code == 409
    assert client.post(resource_path(m) + '/complete', headers=auth_headers, json={'minutes_spent': 30}).status_code == 200
    assert client.get(PATH + '/roadmaps/history', headers=auth_headers).json() == snapshot
    assert client.get(PATH + '/summary', headers=auth_headers).json()['total_completed_learning_hours'] == .5
    assert db_session.query(LearningRoadmap).filter_by(user_id=test_user.id).count() == 2


def test_catalog_adaptation_and_format_selection(client, auth_headers, db_session, test_user, catalog, prepared):
    first = generate(client, auth_headers)
    video = resource(db_session, [catalog[0][2][1]], resource_type='video', title='Video')
    profile = db_session.query(StudentProfile).filter_by(user_id=test_user.id).one()
    profile.preferred_learning_style = 'video'
    db_session.commit()
    current = client.get(PATH + '/roadmaps/active', headers=auth_headers).json()
    assert learning(current)['resources'][0]['id'] == str(video.id)
    assert current['version'] == first['version'] + 1
    video.is_active = False
    prepared.is_active = False
    db_session.commit()
    current = client.get(PATH + '/roadmaps/active', headers=auth_headers).json()
    assert current['recommendation_status'] == 'empty_resource_catalog'
    assert not any(m['resources'] for m in current['milestones'])


def test_no_matching_and_reassessment_not_completable(client, auth_headers, db_session, test_user, catalog):
    complete(db_session, test_user, catalog[0])
    resource(db_session, [catalog[2]])
    roadmap = generate(client, auth_headers)
    assert roadmap['recommendation_status'] == 'no_matching_resources'
    assert roadmap['milestones'][0]['kind'] == 'unresourced'
    for m in roadmap['milestones']:
        assert client.patch(PATH + f"/milestones/{m['id']}", headers=auth_headers,
                            json={'status': 'completed'}).status_code == 409


def test_gap_resolved_preserves_completed_history(client, auth_headers, db_session, test_user, catalog, prepared):
    db_session.query(CareerSkillRequirement).filter_by(career_role_id=catalog[1].id,
        skill_id=catalog[0][2][0].id).one().required_level = 1
    db_session.commit()
    complete(db_session, test_user, catalog[0], wrong=True)
    additional = resource(db_session, [catalog[0][2][0]], difficulty='beginner')
    old = generate(client, auth_headers)
    milestone = next(m for m in old['milestones'] if any(r['id'] == str(additional.id) for r in m['resources']))
    client.post(resource_path(milestone) + '/complete', headers=auth_headers, json={'minutes_spent': 60})
    complete(db_session, test_user, catalog[0])
    new = client.get(PATH + '/roadmaps/active', headers=auth_headers).json()
    assert not any(r['id'] == str(additional.id) for m in new['milestones'] for r in m['resources'])
    history = client.get(PATH + '/roadmaps/history', headers=auth_headers).json()
    assert next(m for m in history[0]['milestones'] if m['id'] == milestone['id'])['status'] == 'completed'
    assert client.get(PATH + '/summary', headers=auth_headers).json()['total_completed_learning_hours'] == 1
