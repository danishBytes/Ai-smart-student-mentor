from uuid import uuid4

def resource():
    return dict(title='Python tutorial', url='https://docs.python.org/3/tutorial/', resource_type='documentation', difficulty='beginner', estimated_duration_minutes=60, language='en', access='free')

def test_resource_admin_roundtrip(client, admin_auth_headers, auth_headers):
    path = '/api/v1/admin/learning-resources'
    assert client.post(path, headers=auth_headers, json=resource()).status_code == 403
    created = client.post(path, headers=admin_auth_headers, json=resource())
    assert created.status_code == 201, created.text
    rid = created.json()['id']
    assert any(r['id'] == rid for r in client.get('/api/v1/learning-resources', headers=auth_headers).json())
    skill = client.post('/api/v1/admin/skills', headers=admin_auth_headers, json=dict(name='SQL', slug='sql', category='Programming')).json()
    links = path + '/' + rid + '/skills'
    assert client.put(links, headers=admin_auth_headers, json={'skill_ids': [skill['id'], skill['id']]}).json()['skill_ids'] == [skill['id']]
    assert client.put(links, headers=admin_auth_headers, json={'skill_ids': [str(uuid4())]}).status_code == 404
    assert client.get(links, headers=admin_auth_headers).json()['skill_ids'] == [skill['id']]
    assert client.put(path + '/' + rid, headers=admin_auth_headers, json={**resource(), 'is_active': False}).status_code == 200
    assert all(r['id'] != rid for r in client.get('/api/v1/learning-resources', headers=auth_headers).json())

def test_development_catalog_is_idempotent_and_has_no_results(db_session):
    from app.commands.seed_development import seed
    from app.models.intelligence import Assessment, AssessmentAttempt, StudentSkillEvidence
    seed(db_session); seed(db_session)
    assert db_session.query(Assessment).count() == 3
    assert db_session.query(AssessmentAttempt).count() == 0
    assert db_session.query(StudentSkillEvidence).count() == 0
    assert all(len(a.questions) >= 3 for a in db_session.query(Assessment))

def test_mentor_status_does_not_call_provider(client, auth_headers, monkeypatch):
    for key in ('MENTOR_PROVIDER', 'MENTOR_API_KEY', 'MENTOR_BASE_URL'):
        monkeypatch.delenv(key, raising=False)
    response = client.get('/api/v1/mentor/status', headers=auth_headers)
    assert response.status_code == 200
    assert response.json()['configured'] is False

def test_support_requires_login_and_configuration(client, auth_headers, monkeypatch):
    monkeypatch.delenv('CONTACT_TO_EMAIL', raising=False)
    data = {'subject': 'Need help', 'message': 'Please help with my learning plan.'}
    assert client.post('/api/v1/support/inquiries', json=data).status_code in (401, 403)
    assert client.post('/api/v1/support/inquiries', headers=auth_headers, json=data).status_code == 503
    assert client.post('/api/v1/support/inquiries', headers=auth_headers, json={**data, 'subject': 'a\r\nb'}).status_code == 422

def test_support_delivers_to_configured_recipient(client, auth_headers, monkeypatch):
    from unittest.mock import MagicMock
    from app.api.v1 import support
    for key in ('SMTP_HOST', 'SMTP_USERNAME', 'SMTP_PASSWORD', 'SMTP_FROM_EMAIL', 'CONTACT_TO_EMAIL'):
        monkeypatch.setenv(key, 'support@example.com')
    smtp = MagicMock()
    monkeypatch.setattr(support.smtplib, 'SMTP', smtp)
    response = client.post('/api/v1/support/inquiries', headers=auth_headers, json={'subject': 'Need help', 'message': 'Please help with my learning plan.'})
    assert response.status_code == 202
    message = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
    assert message['To'] == 'support@example.com'
    assert message['Reply-To'] == 'teststudent@example.com'
