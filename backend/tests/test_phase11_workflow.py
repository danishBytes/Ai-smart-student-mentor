"""One chained API workflow on rollback-only PostgreSQL fixtures.

Email delivery and LLM/embeddings are mocked; OTP generation, verification,
password authentication, grading, recommendations and persistence are real.
"""
from unittest.mock import patch
import re
from uuid import uuid4

from tests.test_skill_gaps import catalog
from tests.test_learning_resources import resource
from tests.test_mentor import provider, document
from tests.test_onboarding import COMPLETE
from app.schemas.intelligence import AttemptResult
from app.main import app

BASE = '/api/v1'


def test_student_end_to_end(client, db_session, catalog, admin_auth_headers,
                            second_auth_headers, provider):
    data, career, _ = catalog
    resource(db_session, [data[2][1]])

    def call(method, path, headers=None, payload=None, status=200):
        response = client.request(method, BASE + path, headers=headers, json=payload)
        assert response.status_code == status, (path, response.status_code)
        return response.json()

    credentials = {'email': 'phase11@example.com', 'password': 'StrongPassword123'}
    with patch('app.api.v1.auth.send_otp_email') as delivery:
        call('POST', '/auth/register', payload={**credentials, 'full_name': 'Phase Eleven'}, status=201)
        otp = delivery.call_args.args[1]
    call('POST', '/auth/verify-email', payload={'email': credentials['email'], 'otp': otp})
    login = call('POST', '/auth/login', payload=credentials)
    headers = {'Authorization': 'Bearer ' + login['access_token']}
    rotated = call('POST', '/auth/refresh', payload={'refresh_token': login['refresh_token']})
    headers = {'Authorization': 'Bearer ' + rotated['access_token']}
    call('PUT', '/users/me/profile/draft', headers, {**COMPLETE, 'target_role': career.name}, 201)
    profile = call('POST', '/users/me/profile/complete', headers)
    assert profile['onboarding_status'] == 'completed'
    assert call('GET', '/users/me', headers)['email'] == credentials['email']
    # Dashboard is an aggregation of these endpoints, not a dedicated API.
    for path in ('/users/me/profile', '/learning-progress/summary', '/intelligence/skill-gaps',
                 '/intelligence/career-recommendations', '/intelligence/learning-resources',
                 '/users/me/assessment-attempts', '/assessments'):
        call('GET', path, headers)
    attempt = call('POST', f'/assessments/{data[0].id}/attempts', headers, status=201)
    path = '/users/me/assessment-attempts/' + attempt['id']
    payload = {'answers': [{'question_id': str(q.id), 'submitted_answer': q.correct_answer} for q in data[1]]}
    result = call('POST', path + '/submit', headers, payload)
    assert result['score'] == result['max_score'] == 10
    assert len(result['evidence']) == 2
    assert AttemptResult.model_validate(call('GET', path + '/result', headers)) == AttemptResult.model_validate(result)
    gaps = call('GET', '/intelligence/skill-gaps', headers)
    assert gaps['summary']['skill_gap'] == 2
    assert call('GET', '/intelligence/career-recommendations', headers)['recommendations']
    assert call('GET', '/intelligence/learning-resources', headers)['recommendations']
    roadmap = call('POST', '/learning-progress/roadmaps', headers)
    milestone = next(m for m in roadmap['milestones'] if m['kind'] == 'learning')
    mpath = '/learning-progress/milestones/' + milestone['id']
    rpath = mpath + '/resources/' + milestone['resources'][0]['id']
    call('PATCH', mpath, headers, {'status': 'in_progress'})
    assert call('PUT', rpath, headers, {'percent': 50, 'minutes_spent': 30})['percent'] == 50
    call('POST', rpath + '/complete', headers, {'minutes_spent': 60})
    call('PATCH', mpath, headers, {'status': 'completed'})
    assert call('GET', '/learning-progress/summary', headers)['active_completed_milestones'] == 1
    doc = document(client, admin_auth_headers)
    conversation = call('POST', '/mentor/conversations', headers, {'title': 'Workflow'}, 201)
    messages = '/mentor/conversations/' + conversation['id'] + '/messages'
    message = call('POST', messages, headers, {'content': 'Explain Python'}, 201)
    assert message['citations'][0]['origin'] == doc['origin']
    assert len(call('GET', messages, headers)) == 2
    for private in (path, path + '/result', '/users/me/skill-evidence/' + result['evidence'][0]['id'], messages):
        call('GET', private, second_auth_headers, status=404)
    call('PUT', rpath, second_auth_headers, {'percent': 50, 'minutes_spent': 30}, 404)
    call('PATCH', mpath, second_auth_headers, {'status': 'completed'}, 404)
    call('POST', messages, second_auth_headers, {'content': 'Private?'}, 404)
    assert call('GET', '/users/me/assessment-attempts', second_auth_headers) == []
    assert call('GET', '/mentor/conversations', second_auth_headers) == []
    call('POST', '/auth/logout', payload={'refresh_token': rotated['refresh_token']})


def test_admin_catalog_and_all_student_denials(client, admin_auth_headers, auth_headers):
    for path, payload in (
        ('skills', {'name': 'Workflow skill', 'slug': 'workflow-skill', 'category': 'test'}),
        ('careers', {'name': 'Workflow career', 'slug': 'workflow-career'}),
    ):
        url = BASE + '/admin/' + path
        created = client.post(url, headers=admin_auth_headers, json=payload)
        assert created.status_code == 201
        assert any(row['id'] == created.json()['id'] for row in client.get(url, headers=admin_auth_headers).json())
        updated = client.put(url + '/' + created.json()['id'], headers=admin_auth_headers,
                             json={**payload, 'name': 'Updated name', 'is_active': False})
        assert updated.status_code == 200
        assert updated.json()['name'] == 'Updated name' and not updated.json()['is_active']
        assert not any(row['id'] == created.json()['id'] for row in client.get(BASE + '/' + path, headers=auth_headers).json())
    # Exercise every registered admin operation, including documents and super-admin.
    count = 0
    for path, operations in app.openapi()['paths'].items():
        if not any(segment in path for segment in ('/admin/', '/super-admin/')):
            continue
        path = re.sub(r'\{[^}]+\}', str(uuid4()), path)
        for method in operations:
            if method.upper() not in {'GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'}:
                continue
            response = client.request(method, path, headers=auth_headers, json={})
            assert response.status_code == 403, (method, path, response.status_code)
            count += 1
    assert count >= 20
