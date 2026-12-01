from datetime import datetime, timedelta, timezone
from app.models.refresh_session import RefreshSession

PATH = '/api/v1/admin/users'


def test_account_listing_and_real_counts(client, auth_headers, admin_auth_headers, super_admin_auth_headers, test_user):
    assert client.get(PATH, headers=auth_headers).status_code == 403
    rows = client.get(PATH, headers=admin_auth_headers).json()
    assert [row['id'] for row in rows] == [str(test_user.id)]
    assert 'hashed_password' not in str(rows)
    assert len(client.get(PATH, headers=super_admin_auth_headers).json()) == 3
    assert client.get(PATH + '?search=not-found', headers=admin_auth_headers).json() == []
    assert client.get(PATH + '?search=%25', headers=admin_auth_headers).json() == []
    counts = client.get('/api/v1/admin/dashboard', headers=admin_auth_headers).json()['counts']
    assert counts['students'] == counts['active_students'] == 1
    assert counts['completed_attempts'] == 0


def test_deactivation_revokes_refresh_and_blocks_access(client, auth_headers, admin_auth_headers, test_user, db_session):
    session = RefreshSession(user_id=test_user.id, token_hash='test-only-hash',
                             expires_at=datetime.now(timezone.utc) + timedelta(days=1))
    db_session.add(session); db_session.commit()
    path = PATH + '/' + str(test_user.id)
    response = client.patch(path, headers=admin_auth_headers, json={'is_active': False})
    assert response.status_code == 200, response.text
    assert not response.json()['is_active']
    db_session.refresh(session)
    assert session.revoked_at is not None
    assert client.get('/api/v1/users/me', headers=auth_headers).status_code == 401
    assert client.patch(path, headers=admin_auth_headers, json={'is_active': True}).status_code == 200


def test_role_escalation_and_staff_protection(client, auth_headers, admin_auth_headers, super_admin_auth_headers,
                                            test_user, admin_user, super_admin_user):
    student = PATH + '/' + str(test_user.id)
    assert client.patch(student, headers=auth_headers, json={'role': 'admin'}).status_code == 403
    assert client.patch(student, headers=admin_auth_headers, json={'role': 'admin'}).status_code == 403
    assert client.patch(student, headers=super_admin_auth_headers, json={'role': 'super_admin'}).status_code == 422
    assert client.patch(student, headers=super_admin_auth_headers, json={'role': 'admin'}).json()['role'] == 'admin'
    assert client.patch(student, headers=admin_auth_headers, json={'is_active': False}).status_code == 403
    assert client.patch(student, headers=super_admin_auth_headers, json={'role': 'student'}).json()['role'] == 'student'
    assert client.patch(PATH + '/' + str(admin_user.id), headers=admin_auth_headers, json={'is_active': False}).status_code == 403
    assert client.patch(PATH + '/' + str(super_admin_user.id), headers=super_admin_auth_headers, json={'is_active': False}).status_code == 403
    assert client.patch(student, headers=super_admin_auth_headers, json={'is_verified': True}).status_code == 422
