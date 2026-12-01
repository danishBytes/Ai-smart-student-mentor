"""Share-link privacy, staff scoping, institution/kiosk operations, portfolio, career comparison, privacy rights, PDF."""
import os
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from app.core.security import create_access_token, hash_password
from app.models import intelligence as m
from app.models.campus import AcademicMark, AcademicSubject, AuditEvent, MentorReferral, RoadmapShareLink
from app.models.learning_progress import LearningRoadmap
from app.models.organization import Department, FacultyDepartment, KioskDevice
from app.models.role import Role
from app.models.student_profile import StudentProfile
from app.models.user import User
from app.services import consent_service, learning_progress_service, privacy_service, report_service, share_service

TODAY = date.today()


def bearer(user):
    return {'Authorization': f'Bearer {create_access_token(user)}'}


def make_user(db, role_name, email, name='Some Person', password=None):
    role = db.query(Role).filter_by(name=role_name).first()
    if role is None:
        role = Role(name=role_name)
        db.add(role)
        db.flush()
    user = User(full_name=name, email=email, is_active=True, is_verified=True, role_id=role.id,
                hashed_password=hash_password(password) if password else None)
    db.add(user)
    db.commit()
    return user


def department(db, code):
    row = Department(code=code, name=f'Department {code}')
    db.add(row)
    db.flush()
    return row


def place(db, student, dept):
    profile = db.query(StudentProfile).filter_by(user_id=student.id).first()
    if profile is None:
        profile = StudentProfile(user_id=student.id)
        db.add(profile)
    profile.department_id = dept.id if dept else None
    db.commit()


def assign(db, faculty, *depts):
    for dept in depts:
        db.add(FacultyDepartment(user_id=faculty.id, department_id=dept.id))
    db.commit()


def referral(client, headers, category='academic'):
    response = client.post('/api/v1/referrals', json={'category': category, 'message': 'Please help me plan my week.',
                                                      'share_progress_report': True}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


# --------------------------------------------------------------------------- shared link privacy

SENSITIVE_VIEW = dict(
    id=str(uuid.uuid4()), version=2, is_active=True, title='Learning roadmap: Data Analyst', status='in_progress',
    created_at='2026-11-01T10:00:00+00:00', review_on='2026-12-01', student_feedback='PRIVATE-FEEDBACK',
    learning_goal='SECRET-GOAL', weekly_learning_hours=6, preferred_learning_style='video', rule_version='x',
    recommendation_status='ready', guidance=['g'], target_role='data analyst',
    target_career={'id': str(uuid.uuid4()), 'name': 'Data Analyst', 'slug': 'data-analyst'},
    milestones=[dict(id=str(uuid.uuid4()), position=1, title='Learn with SQL Basics', kind='learning', status='in_progress',
                     skills=[{'skill_id': 'x', 'skill_name': 'SQL', 'measured_level': 1, 'required_level': 4, 'gap': 3,
                              'priority_score': '3.0'}],
                     resources=[{'id': 'r1', 'title': 'SQL Basics', 'url': 'https://example.org/sql',
                                 'resource_type': 'course', 'difficulty': 'beginner', 'language': 'en', 'access': 'free',
                                 'estimated_duration_minutes': 120, 'description': 'd', 'cost_information': None,
                                 'progress': {'percent': 40, 'minutes_spent': 999, 'status': 'in_progress',
                                              'completed_at': None, 'completion_source': None}}],
                     estimated_effort_minutes=120, remaining_effort_minutes=72, scheduled_start_week=1,
                     scheduled_end_week=1, priority_score='3.0',
                     explanations=['Measured gap 3; importance 1.', 'Your measured level is 1.'],
                     started_at=None, completed_at=None, reassessment_required=False)])


def test_shared_view_is_an_allowlist():
    view = share_service.shared_view(SENSITIVE_VIEW)
    text = str(view)
    for secret in ('PRIVATE-FEEDBACK', 'SECRET-GOAL', 'measured_level', 'Measured gap', 'minutes_spent', '999',
                   'priority_score', 'weekly_learning_hours', 'video', SENSITIVE_VIEW['id']):
        assert secret not in text, secret
    milestone = view['milestones'][0]
    assert milestone['skills'] == ['SQL'] and milestone['resources'][0]['progress'] == {'percent': 40, 'status': 'in_progress'}
    assert view['target_role'] == 'Data Analyst' and milestone['why'].startswith('Suggested learning resource')


def test_shared_endpoint_hides_feedback_goal_and_identity(client, db_session, test_user, auth_headers):
    db_session.add(StudentProfile(user_id=test_user.id, learning_goal='SECRET-GOAL', weekly_learning_hours=7,
                                  field_of_study='SECRET-PROGRAMME'))
    db_session.commit()
    client.post('/api/v1/learning-progress/roadmaps', headers=auth_headers)
    client.put('/api/v1/learning-progress/roadmaps/active/review',
               json={'review_on': (TODAY + timedelta(days=7)).isoformat(), 'student_feedback': 'PRIVATE-FEEDBACK'},
               headers=auth_headers)
    link = client.post('/api/v1/learning-progress/share-links', json={'minutes': 30}, headers=auth_headers).json()
    token = link['url'].split('#t=')[1]
    body = client.post('/api/v1/shared/roadmap', json={'token': token}).text
    for secret in ('PRIVATE-FEEDBACK', 'SECRET-GOAL', 'SECRET-PROGRAMME', test_user.email, str(test_user.id),
                   'weekly_learning_hours', 'Test Student'):
        assert secret not in body, secret
    assert '"review_on"' in body
    roadmap = db_session.query(LearningRoadmap).filter_by(user_id=test_user.id, is_active=True).one()
    report = report_service.build(db_session, test_user.id, roadmap, audience='shared_link')
    assert report['reference']['student_feedback'] is None and report['reference']['programme'] is None
    assert report['self_reported']['reported_minutes'] is None and report['reference']['student_name'] == 'Test'
    assert report_service.pdf(report).startswith(b'%PDF')


def test_revoked_and_expired_links_fail_on_every_endpoint(client, db_session, auth_headers):
    client.post('/api/v1/learning-progress/roadmaps', headers=auth_headers)
    links = [client.post('/api/v1/learning-progress/share-links', json={'minutes': 30}, headers=auth_headers).json()
             for _ in range(2)]
    client.delete(f"/api/v1/learning-progress/share-links/{links[0]['id']}", headers=auth_headers)
    expired = db_session.get(RoadmapShareLink, uuid.UUID(links[1]['id']))
    expired.created_at = datetime.now(timezone.utc) - timedelta(hours=2)
    expired.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db_session.commit()
    for link in links:
        token = link['url'].split('#t=')[1]
        for path in ('/api/v1/shared/roadmap', '/api/v1/shared/roadmap/pdf'):
            response = client.post(path, json={'token': token})
            assert response.status_code == 404 and response.json()['detail'] == 'This link is invalid, expired or revoked'
    assert client.post('/api/v1/shared/roadmap', json={'token': 'x' * 201}).status_code == 422
    assert client.post('/api/v1/shared/roadmap', json={}).status_code == 422


def test_share_link_audit_trail(client, db_session, test_user, auth_headers):
    client.post('/api/v1/learning-progress/roadmaps', headers=auth_headers)
    link = client.post('/api/v1/learning-progress/share-links', json={'minutes': 30}, headers=auth_headers).json()
    token = link['url'].split('#t=')[1]
    client.post('/api/v1/shared/roadmap', json={'token': token})
    client.post('/api/v1/shared/roadmap/pdf', json={'token': token})
    client.delete(f"/api/v1/learning-progress/share-links/{link['id']}", headers=auth_headers)
    actions = [e.action for e in db_session.query(AuditEvent).filter_by(resource_type='roadmap_share_link')]
    assert sorted(actions) == sorted(['share_link.created', 'share_link.accessed', 'share_link.pdf_downloaded',
                                      'share_link.revoked'])
    assert all(token not in str(e.details) for e in db_session.query(AuditEvent))


def test_students_cannot_see_or_revoke_each_others_links(client, auth_headers, second_auth_headers):
    client.post('/api/v1/learning-progress/roadmaps', headers=auth_headers)
    link = client.post('/api/v1/learning-progress/share-links', json={'minutes': 30}, headers=auth_headers).json()
    assert client.get('/api/v1/learning-progress/share-links', headers=second_auth_headers).json() == []
    assert client.delete(f"/api/v1/learning-progress/share-links/{link['id']}", headers=second_auth_headers).status_code == 404


def test_shared_endpoints_are_rate_limited(client):
    statuses = [client.post('/api/v1/shared/roadmap', json={'token': 'y' * 43}).status_code for _ in range(31)]
    assert statuses[:30] == [404] * 30 and statuses[30] == 429


def test_max_active_links_is_safe_under_concurrency(monkeypatch):
    """Real concurrent transactions against committed rows; cleaned up afterwards."""
    from tests.conftest import test_engine
    Session = sessionmaker(bind=test_engine)
    setup = Session()
    suffix = uuid.uuid4().hex[:8]
    role = setup.query(Role).filter_by(name='student').first()
    created_role = role is None
    if created_role:
        role = Role(name='student')
        setup.add(role)
        setup.flush()
    user = User(full_name='Race Student', email=f'race-{suffix}@example.com', is_active=True, is_verified=True,
                role_id=role.id)
    setup.add(user)
    setup.flush()
    learning_progress_service.ensure_active(setup, user.id, create=True)
    setup.commit()
    user_id, role_id = user.id, role.id
    monkeypatch.setattr(share_service, 'MAX_ACTIVE_LINKS', 2)
    barrier = threading.Barrier(6)
    outcomes = []

    def worker():
        session = Session()
        try:
            student = session.get(User, user_id)
            barrier.wait()
            share_service.create(session, student, 30)
            session.commit()
            outcomes.append('created')
        except Exception as error:  # HTTPException 409 when the limit is reached
            session.rollback()
            outcomes.append(getattr(error, 'status_code', repr(error)))
        finally:
            session.close()
    try:
        threads = [threading.Thread(target=worker) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(30)
        check = Session()
        active = check.query(RoadmapShareLink).filter_by(user_id=user_id).count()
        check.close()
        assert outcomes.count('created') == 2 and outcomes.count(409) == 4, outcomes
        assert active == 2
    finally:
        cleanup = Session()
        cleanup.query(AuditEvent).filter((AuditEvent.subject_user_id == user_id) | (AuditEvent.actor_user_id == user_id)).delete()
        cleanup.query(User).filter_by(id=user_id).delete()
        if created_role:
            cleanup.query(Role).filter_by(id=role_id).delete()
        cleanup.commit()
        cleanup.close()


# --------------------------------------------------------------------------- department-scoped staff access

@pytest.fixture
def scoped(db_session, test_user, second_user):
    """CSE: test_user + faculty A. ECE: second_user + faculty B. Faculty C has no department."""
    cse, ece = department(db_session, 'CSE'), department(db_session, 'ECE')
    place(db_session, test_user, cse)
    place(db_session, second_user, ece)
    fa = make_user(db_session, 'faculty', 'fa@example.com', 'Faculty A')
    fb = make_user(db_session, 'faculty', 'fb@example.com', 'Faculty B')
    fc = make_user(db_session, 'faculty', 'fc@example.com', 'Faculty C')
    assign(db_session, fa, cse)
    assign(db_session, fb, ece)
    return dict(cse=cse, ece=ece, fa=fa, fb=fb, fc=fc)


def test_faculty_see_only_their_departments(client, db_session, auth_headers, second_auth_headers, scoped):
    cse_request = referral(client, auth_headers)
    ece_request = referral(client, second_auth_headers)
    assert db_session.get(MentorReferral, uuid.UUID(cse_request['id'])).department_id == scoped['cse'].id
    queue_a = client.get('/api/v1/staff/referrals', headers=bearer(scoped['fa'])).json()
    assert [r['id'] for r in queue_a] == [cse_request['id']] and queue_a[0]['department']['code'] == 'CSE'
    assert client.get('/api/v1/staff/referrals', headers=bearer(scoped['fc'])).json() == []
    for path in (f"/api/v1/staff/referrals/{ece_request['id']}/report",):
        assert client.get(path, headers=bearer(scoped['fa'])).status_code == 404
    assert client.patch(f"/api/v1/staff/referrals/{ece_request['id']}", json={'assign_to_me': True},
                        headers=bearer(scoped['fa'])).status_code == 404
    assert client.get(f"/api/v1/staff/referrals/{cse_request['id']}/report", headers=bearer(scoped['fa'])).status_code == 200


def test_admin_sees_everything_and_assigns_within_department(client, db_session, auth_headers, second_auth_headers,
                                                              admin_auth_headers, scoped):
    cse_request = referral(client, auth_headers)
    referral(client, second_auth_headers)
    assert len(client.get('/api/v1/staff/referrals', headers=admin_auth_headers).json()) == 2
    wrong = client.patch(f"/api/v1/staff/referrals/{cse_request['id']}", json={'assign_to': str(scoped['fb'].id)},
                         headers=admin_auth_headers)
    assert wrong.status_code == 422
    ok = client.patch(f"/api/v1/staff/referrals/{cse_request['id']}", json={'assign_to': str(scoped['fa'].id)},
                      headers=admin_auth_headers)
    assert ok.status_code == 200 and ok.json()['assigned'] is True
    queue_a = client.get('/api/v1/staff/referrals', headers=bearer(scoped['fa'])).json()
    assert queue_a[0]['assigned_to_me'] is True


def test_faculty_cannot_reassign_or_take_others_requests(client, db_session, test_user, auth_headers, scoped):
    other = make_user(db_session, 'faculty', 'fd@example.com', 'Faculty D')
    assign(db_session, other, scoped['cse'])
    request = referral(client, auth_headers)
    assert client.patch(f"/api/v1/staff/referrals/{request['id']}", json={'assign_to': str(other.id)},
                        headers=bearer(scoped['fa'])).status_code == 403
    assert client.patch(f"/api/v1/staff/referrals/{request['id']}", json={'assign_to_me': True},
                        headers=bearer(other)).status_code == 200
    blocked = client.patch(f"/api/v1/staff/referrals/{request['id']}", json={'assign_to_me': True, 'status': 'closed'},
                           headers=bearer(scoped['fa']))
    assert blocked.status_code == 403
    assert db_session.get(MentorReferral, uuid.UUID(request['id'])).assigned_to_id == other.id


def test_assigned_request_stays_visible_after_department_change(client, db_session, test_user, auth_headers,
                                                                 admin_auth_headers, scoped):
    request = referral(client, auth_headers)
    client.patch(f"/api/v1/staff/referrals/{request['id']}", json={'assign_to': str(scoped['fa'].id)},
                 headers=admin_auth_headers)
    db_session.query(FacultyDepartment).filter_by(user_id=scoped['fa'].id).delete()
    db_session.commit()
    assert [r['id'] for r in client.get('/api/v1/staff/referrals', headers=bearer(scoped['fa'])).json()] == [request['id']]


def test_request_raised_before_department_follows_current_department(client, db_session, test_user, auth_headers,
                                                                     admin_auth_headers, scoped):
    place(db_session, test_user, None)
    request = referral(client, auth_headers)
    assert db_session.get(MentorReferral, uuid.UUID(request['id'])).department_id is None
    assert client.get('/api/v1/staff/referrals', headers=bearer(scoped['fa'])).json() == []
    place(db_session, test_user, scoped['cse'])
    queue = client.get('/api/v1/staff/referrals', headers=bearer(scoped['fa'])).json()
    assert [r['id'] for r in queue] == [request['id']] and queue[0]['department']['code'] == 'CSE'
    assert client.get('/api/v1/staff/referrals', headers=bearer(scoped['fb'])).json() == []
    assigned = client.patch(f"/api/v1/staff/referrals/{request['id']}", json={'assign_to': str(scoped['fa'].id)},
                            headers=admin_auth_headers)
    assert assigned.status_code == 200


def test_faculty_insights_are_scoped_and_suppressed(client, db_session, test_user, scoped, admin_auth_headers):
    s = AcademicSubject(code='CS401', name='DSA')
    db_session.add(s)
    db_session.flush()
    peers = [make_user(db_session, 'student', f'peer{i}@example.com', f'Peer {i}') for i in range(6)]
    for peer in peers:
        place(db_session, peer, scoped['ece'])
        for n in range(2):
            db_session.add(AcademicMark(user_id=peer.id, subject_id=s.id, assessment_name=f'Q{n}', assessment_type='quiz',
                                        score=Decimal(15), max_score=Decimal(20), assessed_on=TODAY - timedelta(days=n + 1),
                                        source='manual_import'))
    db_session.commit()
    ece_view = client.get('/api/v1/staff/insights/academic', headers=bearer(scoped['fb'])).json()
    cse_view = client.get('/api/v1/staff/insights/academic', headers=bearer(scoped['fa'])).json()
    admin_view = client.get('/api/v1/staff/insights/academic', headers=admin_auth_headers).json()
    assert ece_view['subjects'][0]['students'] == 6 and ece_view['subjects'][0]['mean_percent'] == 75.0
    assert cse_view['subjects'][0]['suppressed'] is True and cse_view['subjects'][0]['students'] == 0
    assert cse_view['scope'] == 'assigned_departments' and admin_view['scope'] == 'all_departments'
    assert client.get('/api/v1/staff/insights/academic', headers=bearer(scoped['fc'])).json()['subjects'][0]['students'] == 0


def test_department_and_faculty_management(client, db_session, admin_auth_headers, scoped):
    fa = bearer(scoped['fa'])
    assert client.post('/api/v1/admin/departments', json={'code': 'ME', 'name': 'Mechanical'}, headers=fa).status_code == 403
    created = client.post('/api/v1/admin/departments', json={'code': 'me', 'name': 'Mechanical'}, headers=admin_auth_headers)
    assert created.status_code == 201 and created.json()['code'] == 'ME'
    assert client.post('/api/v1/admin/departments', json={'code': 'ME', 'name': 'Again'},
                       headers=admin_auth_headers).status_code == 409
    assert client.post('/api/v1/admin/departments', json={'code': 'bad code!', 'name': 'X'},
                       headers=admin_auth_headers).status_code == 422
    assert [d['code'] for d in client.get('/api/v1/admin/departments', headers=fa).json()] == ['CSE']
    assert len(client.get('/api/v1/admin/departments', headers=admin_auth_headers).json()) == 3
    me = created.json()['id']
    updated = client.put(f"/api/v1/admin/faculty/{scoped['fc'].id}/departments", json={'department_ids': [me]},
                         headers=admin_auth_headers)
    assert updated.status_code == 200 and [d['code'] for d in updated.json()['departments']] == ['ME']
    assert client.put(f"/api/v1/admin/faculty/{scoped['fc'].id}/departments", json={'department_ids': [str(uuid.uuid4())]},
                      headers=admin_auth_headers).status_code == 422
    student_id = db_session.query(StudentProfile).first().user_id
    assert client.put(f'/api/v1/admin/faculty/{student_id}/departments', json={'department_ids': []},
                      headers=admin_auth_headers).status_code == 404
    scope = client.get('/api/v1/staff/me/scope', headers=bearer(scoped['fc'])).json()
    assert scope['unrestricted'] is False and [d['code'] for d in scope['departments']] == ['ME']
    actions = {e.action for e in db_session.query(AuditEvent)}
    assert {'department.created', 'faculty.scope_updated'} <= actions


def test_student_department_assignment(client, db_session, test_user, admin_auth_headers, auth_headers):
    dept = department(db_session, 'CSE')
    db_session.commit()
    path = f'/api/v1/admin/students/{test_user.id}/department'
    assert client.put(path, json={'department_id': str(dept.id)}, headers=admin_auth_headers).status_code == 409
    db_session.add(StudentProfile(user_id=test_user.id))
    db_session.commit()
    assert client.put(path, json={'department_id': str(dept.id)}, headers=auth_headers).status_code == 403
    ok = client.put(path, json={'department_id': str(dept.id)}, headers=admin_auth_headers)
    assert ok.status_code == 200 and ok.json()['department_id'] == str(dept.id)
    overview = client.get(f'/api/v1/admin/students/{test_user.id}/overview', headers=admin_auth_headers).json()
    assert overview['department_id'] == str(dept.id)


# --------------------------------------------------------------------------- institution, kiosks, readiness

def test_institution_settings(client, db_session, admin_auth_headers, auth_headers):
    public = client.get('/api/v1/institution').json()
    assert public['kiosk_idle_seconds'] == 90 and 'aggregate_min_group_size' not in public
    body = {'name': 'Example Institute of Technology', 'short_name': 'EIT', 'support_contact': 'help@eit.example',
            'privacy_contact': '', 'kiosk_idle_seconds': 120, 'aggregate_min_group_size': 8}
    assert client.put('/api/v1/admin/institution', json=body, headers=auth_headers).status_code == 403
    saved = client.put('/api/v1/admin/institution', json=body, headers=admin_auth_headers).json()
    assert saved['privacy_contact'] is None and saved['aggregate_min_group_size'] == 8
    assert client.get('/api/v1/institution').json()['name'] == 'Example Institute of Technology'
    for bad in ({'kiosk_idle_seconds': 10}, {'aggregate_min_group_size': 3}, {'name': 'x'}, {'unexpected': 1}):
        assert client.put('/api/v1/admin/institution', json={**body, **bad}, headers=admin_auth_headers).status_code == 422
    assert client.get('/api/v1/staff/insights/academic', headers=admin_auth_headers).json()['min_group_size'] == 8


def heartbeat(**overrides):
    return {'app_version': '1.4.0', 'session_active': False, 'language': 'en', 'speech_recognition': True,
            'speech_synthesis': True, 'screen': '1920x1080', 'errors_since_last': 0, **overrides}


def test_kiosk_registration_heartbeat_and_status(client, db_session, admin_auth_headers, auth_headers):
    assert client.post('/api/v1/admin/kiosks', json={'name': 'Library L1'}, headers=auth_headers).status_code == 403
    created = client.post('/api/v1/admin/kiosks', json={'name': 'Library L1', 'location': 'Library, ground floor'},
                          headers=admin_auth_headers).json()
    token = created['device_token']
    assert created['status'] == 'never_seen' and token.startswith('kd_')
    stored = db_session.query(KioskDevice).one()
    assert stored.token_hash != token and token not in str(client.get('/api/v1/admin/kiosks', headers=admin_auth_headers).json())
    assert client.post('/api/v1/kiosk/heartbeat', json=heartbeat()).status_code == 401
    assert client.post('/api/v1/kiosk/heartbeat', json=heartbeat(), headers={'X-Kiosk-Token': 'kd_' + 'x' * 40}).status_code == 401
    ok = client.post('/api/v1/kiosk/heartbeat', json=heartbeat(), headers={'X-Kiosk-Token': token})
    assert ok.status_code == 200 and ok.json()['kiosk_idle_seconds'] == 90
    listing = client.get('/api/v1/admin/kiosks', headers=admin_auth_headers).json()
    assert listing['devices'][0]['status'] == 'online' and listing['counts'] == {'online': 1}
    client.post('/api/v1/kiosk/heartbeat', json=heartbeat(errors_since_last=2, last_error_code='mentor.timeout'),
                headers={'X-Kiosk-Token': token})
    assert client.get('/api/v1/admin/kiosks', headers=admin_auth_headers).json()['devices'][0]['status'] == 'degraded'
    stored = db_session.query(KioskDevice).one()
    stored.last_heartbeat_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    db_session.commit()
    assert client.get('/api/v1/admin/kiosks', headers=admin_auth_headers).json()['devices'][0]['status'] == 'stale'
    stored.last_heartbeat_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db_session.commit()
    assert client.get('/api/v1/admin/kiosks', headers=admin_auth_headers).json()['devices'][0]['status'] == 'offline'
    client.patch(f"/api/v1/admin/kiosks/{created['id']}", json={'is_active': False}, headers=admin_auth_headers)
    assert client.post('/api/v1/kiosk/heartbeat', json=heartbeat(), headers={'X-Kiosk-Token': token}).status_code == 401
    rotated = client.post(f"/api/v1/admin/kiosks/{created['id']}/rotate-token", headers=admin_auth_headers).json()
    assert rotated['device_token'] != token


def test_kiosk_heartbeat_rejects_personal_data_and_is_rate_limited(client, db_session, admin_auth_headers):
    token = client.post('/api/v1/admin/kiosks', json={'name': 'Hall'}, headers=admin_auth_headers).json()['device_token']
    headers = {'X-Kiosk-Token': token}
    assert client.post('/api/v1/kiosk/heartbeat', json=heartbeat(student_email='a@b.c'), headers=headers).status_code == 422
    assert client.post('/api/v1/kiosk/heartbeat', json=heartbeat(last_error_code='Error: John Smith'),
                       headers=headers).status_code == 422
    statuses = [client.post('/api/v1/kiosk/heartbeat', json=heartbeat(), headers=headers).status_code for _ in range(7)]
    assert statuses[:6] == [200] * 6 and statuses[6] == 429


def test_readiness_endpoint(client):
    response = client.get('/health/ready')
    body = response.json()
    assert body['checks']['database'] == 'ok' and body['checks']['schema'] in ('unknown', 'current')
    assert response.status_code == 200 and body['status'] == 'ready'
    assert 'mentor_provider' in body['checks'] and 'postgres' not in response.text.lower()


def test_outdated_schema_errors_are_readable_and_cross_origin():
    """A database behind the code must not surface as an opaque 'Failed to fetch' in the browser."""
    from fastapi.testclient import TestClient
    from sqlalchemy import text
    from app.main import app, SCHEMA_OUTDATED_DETAIL

    def missing_column(db=None):
        from app.core.database import SessionLocal
        with SessionLocal() as session:
            session.execute(text('SELECT no_such_column FROM users'))

    def missing_table(db=None):
        from app.core.database import SessionLocal
        with SessionLocal() as session:
            session.execute(text('SELECT 1 FROM no_such_table_for_test'))

    app.add_api_route('/__test/missing-column', missing_column)
    app.add_api_route('/__test/missing-table', missing_table)
    try:
        with TestClient(app, raise_server_exceptions=False) as test_client:
            for path in ('/__test/missing-column', '/__test/missing-table'):
                response = test_client.get(path, headers={'Origin': 'http://localhost:3000'})
                assert response.status_code == 503
                assert response.json() == {'detail': SCHEMA_OUTDATED_DETAIL, 'code': 'schema_outdated'}
                assert response.headers.get('access-control-allow-origin') == 'http://localhost:3000'
                assert 'no_such' not in response.text
    finally:
        app.router.routes[:] = [r for r in app.router.routes if not getattr(r, 'path', '').startswith('/__test/')]


# --------------------------------------------------------------------------- portfolio and career comparison

PORTFOLIO = {
    'technical_skills': [{'name': 'Python', 'self_assessed_level': 'intermediate'}, {'name': 'SQL'}],
    'projects': [{'title': 'Attendance tracker', 'description': 'Flask app', 'url': 'https://github.com/example/tracker',
                  'skills': ['Python', 'SQL']}],
    'portfolio_links': [{'label': 'GitHub', 'url': 'https://github.com/example'}],
    'learning_interests': ['Data engineering'], 'target_roles': ['Data Analyst'],
}


def test_portfolio_round_trip_preserves_onboarding(client, db_session, test_user, auth_headers):
    assert client.get('/api/v1/users/me/portfolio', headers=auth_headers).json()['technical_skills'] == []
    assert client.put('/api/v1/users/me/portfolio', json=PORTFOLIO, headers=auth_headers).status_code == 409
    db_session.add(StudentProfile(user_id=test_user.id, target_role='Software Engineer', onboarding_status='in_progress',
                                  learning_goal='Get an internship'))
    db_session.commit()
    saved = client.put('/api/v1/users/me/portfolio', json=PORTFOLIO, headers=auth_headers)
    assert saved.status_code == 200 and saved.json()['projects'][0]['title'] == 'Attendance tracker'
    profile = client.get('/api/v1/users/me/profile', headers=auth_headers).json()
    assert profile['learning_goal'] == 'Get an internship' and profile['onboarding_status'] == 'in_progress'
    # Saving the onboarding form must not wipe portfolio fields.
    client.patch('/api/v1/users/me/profile', json={'bio': 'Hello'}, headers=auth_headers)
    assert client.get('/api/v1/users/me/portfolio', headers=auth_headers).json()['technical_skills'][0]['name'] == 'Python'


@pytest.mark.parametrize('bad', [
    {'portfolio_links': [{'label': 'x', 'url': 'javascript:alert(1)'}]},
    {'portfolio_links': [{'label': 'x', 'url': 'https://user:pw@example.com'}]},
    {'technical_skills': [{'name': 'Python'}, {'name': 'python'}]},
    {'technical_skills': [{'name': 'Python', 'self_assessed_level': 'expert'}]},
    {'technical_skills': [{'name': 'Python', 'verified': True}]},
    {'learning_interests': ['']},
    {'target_roles': ['a', 'b', 'c', 'd', 'e', 'f']},
    {'projects': [{'title': 'x' * 121}]},
])
def test_portfolio_validation(client, db_session, test_user, auth_headers, bad):
    db_session.add(StudentProfile(user_id=test_user.id))
    db_session.commit()
    assert client.put('/api/v1/users/me/portfolio', json={**PORTFOLIO, **bad}, headers=auth_headers).status_code == 422


def test_portfolio_is_student_only(client, admin_auth_headers):
    assert client.get('/api/v1/users/me/portfolio', headers=admin_auth_headers).status_code == 403


def test_career_comparison_uses_assessment_evidence_only(client, db_session, test_user, auth_headers):
    from tests.test_skill_gaps import complete
    from tests.test_assessment_execution import make_assessment
    data = make_assessment(db_session)
    skills = data[2]
    engineer = m.CareerRole(name='Software Engineer', slug='software-engineer')
    analyst = m.CareerRole(name='Data Analyst', slug='data-analyst')
    db_session.add_all([engineer, analyst])
    db_session.flush()
    for career, levels in ((engineer, [2, 4]), (analyst, [1, 1])):
        for skill, level in zip(skills[:2], levels):
            db_session.add(m.CareerSkillRequirement(career_role_id=career.id, skill_id=skill.id, required_level=level,
                                                   importance_weight=Decimal('0.5')))
    db_session.add(StudentProfile(user_id=test_user.id, target_role='Software Engineer',
                                  technical_skills=[{'name': skills[1].name, 'self_assessed_level': 'advanced'}],
                                  target_roles=['Data Analyst', 'Astronaut']))
    db_session.commit()
    before = client.get('/api/v1/intelligence/career-comparison', headers=auth_headers).json()
    assert [r['name'] for r in before['roles']] == ['Software Engineer', 'Data Analyst']
    assert before['unmatched_target_roles'] == ['Astronaut']
    declared = next(s for s in before['roles'][0]['skills'] if s['skill'] == skills[1].name)
    # Declared "advanced" is shown but never counted as met without assessment evidence.
    assert declared['declared_by_student'] is True and declared['self_assessed_level'] == 'advanced'
    assert declared['measured_level'] is None and declared['status'] == 'no_assessment_evidence'
    assert before['roles'][0]['summary']['requirement_met'] == 0
    assert set(before['shared_skills']) == {skills[0].name, skills[1].name}
    complete(db_session, test_user, data)
    after = client.get('/api/v1/intelligence/career-comparison', headers=auth_headers).json()
    assert after['roles'][1]['summary']['requirement_met'] >= 1
    explicit = client.get(f'/api/v1/intelligence/career-comparison?career_ids={analyst.id}', headers=auth_headers).json()
    assert [r['name'] for r in explicit['roles']] == ['Data Analyst']
    many = '&'.join(f'career_ids={uuid.uuid4()}' for _ in range(4))
    assert client.get(f'/api/v1/intelligence/career-comparison?{many}', headers=auth_headers).status_code == 422
    assert client.get(f'/api/v1/intelligence/career-comparison?career_ids={uuid.uuid4()}',
                      headers=auth_headers).status_code == 404
    assert set(after['roles'][0]['summary']) == {'total_skills', 'requirement_met', 'skill_gap',
                                                 'no_assessment_evidence', 'insufficient_evidence'}


# --------------------------------------------------------------------------- privacy rights

def test_data_export(client, db_session, test_user, auth_headers, admin_auth_headers):
    consent_service.set_consent(db_session, test_user, 'academic_records', True, 'web')
    s = AcademicSubject(code='CS401', name='DSA')
    db_session.add(s)
    db_session.flush()
    db_session.add(AcademicMark(user_id=test_user.id, subject_id=s.id, assessment_name='Q1', assessment_type='quiz',
                                score=Decimal(8), max_score=Decimal(10), assessed_on=TODAY, source='manual_import'))
    db_session.commit()
    client.post('/api/v1/learning-progress/roadmaps', headers=auth_headers)
    client.post('/api/v1/learning-progress/share-links', json={'minutes': 30}, headers=auth_headers)
    response = client.get('/api/v1/users/me/export', headers=auth_headers)
    assert response.status_code == 200 and 'attachment' in response.headers['content-disposition']
    data = response.json()
    assert data['account']['email'] == test_user.email and data['academic']['marks'][0]['score'] == 8.0
    assert data['consents'][0]['purpose'] == 'academic_records' and len(data['roadmaps']) == 1
    assert data['share_links'][0]['access_count'] == 0
    for secret in ('token_hash', 'hashed_password', 'otp_hash'):
        assert secret not in response.text
    assert db_session.query(AuditEvent).filter_by(action='data.exported', subject_user_id=test_user.id).count() == 1
    assert client.get('/api/v1/users/me/export', headers=admin_auth_headers).status_code == 403
    for _ in range(4):
        client.get('/api/v1/users/me/export', headers=auth_headers)
    assert client.get('/api/v1/users/me/export', headers=auth_headers).status_code == 429


def test_account_deletion_removes_all_student_data(client, db_session, test_user, auth_headers):
    from tests.test_assessment_execution import make_assessment
    from tests.test_skill_gaps import complete
    data = make_assessment(db_session)
    db_session.add(StudentProfile(user_id=test_user.id))
    db_session.commit()
    complete(db_session, test_user, data)
    consent_service.set_consent(db_session, test_user, 'academic_records', True, 'web')
    db_session.commit()
    client.post('/api/v1/learning-progress/roadmaps', headers=auth_headers)
    referral(client, auth_headers)
    assert client.post('/api/v1/users/me/delete-account', json={'confirmation': 'yes'}, headers=auth_headers).status_code == 422
    user_id = test_user.id
    assert client.post('/api/v1/users/me/delete-account', json={'confirmation': 'DELETE MY ACCOUNT'},
                       headers=auth_headers).status_code == 204
    db_session.expire_all()
    assert db_session.get(User, user_id) is None
    for model in (m.AssessmentAttempt, m.StudentSkillEvidence, LearningRoadmap, MentorReferral, StudentProfile):
        assert db_session.query(model).filter_by(user_id=user_id).count() == 0, model
    assert db_session.query(AuditEvent).filter_by(action='account.deleted').count() == 1
    assert db_session.query(AuditEvent).filter_by(subject_user_id=user_id).count() == 0
    assert client.get('/api/v1/users/me', headers=auth_headers).status_code == 401


def test_password_account_deletion_requires_password(client, db_session):
    user = make_user(db_session, 'student', 'pw@example.com', password='Correct-horse-1')
    body = {'confirmation': 'DELETE MY ACCOUNT', 'password': 'wrong-password'}
    assert client.post('/api/v1/users/me/delete-account', json=body, headers=bearer(user)).status_code == 403
    assert client.post('/api/v1/users/me/delete-account', json={**body, 'password': 'Correct-horse-1'},
                       headers=bearer(user)).status_code == 204


def test_staff_cannot_self_delete_through_student_route(client, admin_auth_headers):
    assert client.post('/api/v1/users/me/delete-account', json={'confirmation': 'DELETE MY ACCOUNT'},
                       headers=admin_auth_headers).status_code == 403


def test_retention_cleanup_only_removes_expired_operational_rows(db_session, test_user):
    from app.models.mentor import MentorRequest
    roadmap = learning_progress_service.ensure_active(db_session, test_user.id, create=True)
    now = datetime.now(timezone.utc)
    old = RoadmapShareLink(user_id=test_user.id, roadmap_id=roadmap.id, token_hash='a' * 64, channel='web',
                           created_at=now - timedelta(days=90), expires_at=now - timedelta(days=60))
    fresh = RoadmapShareLink(user_id=test_user.id, roadmap_id=roadmap.id, token_hash='b' * 64, channel='web',
                             created_at=now, expires_at=now + timedelta(days=1))
    db_session.add_all([old, fresh, MentorRequest(user_id=test_user.id, created_at=now - timedelta(days=3))])
    db_session.flush()
    preview = privacy_service.retention_cleanup(db_session, dry_run=True, now=now)
    assert preview['would_delete']['roadmap_share_links'] == 1 and preview['deleted'] == {}
    assert db_session.query(RoadmapShareLink).count() == 2
    applied = privacy_service.retention_cleanup(db_session, dry_run=False, now=now)
    assert applied['deleted']['roadmap_share_links'] == 1 and applied['deleted']['mentor_requests'] == 1
    assert db_session.query(RoadmapShareLink).one().token_hash == 'b' * 64
    assert db_session.query(LearningRoadmap).count() == 1


def test_retention_command_refuses_primary_database(monkeypatch):
    from app.commands import retention_cleanup
    from sqlalchemy.engine import make_url
    fake = type('E', (), {'url': make_url('postgresql://u@localhost/trialshopy_db')})()
    monkeypatch.setattr(retention_cleanup, 'engine', fake)
    with pytest.raises(SystemExit, match='Refusing'):
        retention_cleanup.main(['--apply'])


# --------------------------------------------------------------------------- login throttling, limits, headers

def test_login_is_throttled_per_account(client, db_session):
    make_user(db_session, 'student', 'throttle@example.com', password='Right-password-9')
    for _ in range(10):
        assert client.post('/api/v1/auth/login', json={'email': 'throttle@example.com',
                                                       'password': 'wrong-password'}).status_code == 401
    blocked = client.post('/api/v1/auth/login', json={'email': 'throttle@example.com', 'password': 'Right-password-9'})
    assert blocked.status_code == 429 and 'Retry-After' in blocked.headers


def test_successful_login_clears_failures(client, db_session):
    make_user(db_session, 'student', 'reset@example.com', password='Right-password-9')
    for _ in range(9):
        client.post('/api/v1/auth/login', json={'email': 'reset@example.com', 'password': 'nope-nope'})
    assert client.post('/api/v1/auth/login', json={'email': 'reset@example.com',
                                                   'password': 'Right-password-9'}).status_code == 200
    for _ in range(9):
        assert client.post('/api/v1/auth/login', json={'email': 'reset@example.com',
                                                       'password': 'nope-nope'}).status_code == 401


def test_generic_body_limit(client, auth_headers):
    response = client.post('/api/v1/referrals', content=b'{"message": "' + b'x' * (1024 * 1024 + 10) + b'"}',
                           headers={**auth_headers, 'Content-Type': 'application/json'})
    assert response.status_code == 413


def test_content_security_policy_headers(client):
    api = client.get('/health')
    assert "default-src 'none'" in api.headers['content-security-policy']
    assert 'content-security-policy' not in client.get('/docs').headers
    assert 'strict-transport-security' not in api.headers


def test_hsts_when_enabled(client, monkeypatch):
    monkeypatch.setenv('ENABLE_HSTS', 'true')
    assert 'max-age=31536000' in client.get('/health').headers['strict-transport-security']


# --------------------------------------------------------------------------- PDF: Unicode, long text, empty data

def unicode_font_dir(tmp_path):
    """Build a local font folder from fonts already installed on Windows (never bundled)."""
    configured = os.getenv('REPORT_FONT_DIR')
    if configured and (Path(configured) / 'NotoSansDevanagari-Regular.ttf').is_file():
        return Path(configured)
    windows = Path('C:/Windows/Fonts')
    if not (windows / 'Nirmala.ttc').is_file() or not (windows / 'arial.ttf').is_file():
        pytest.skip('No Devanagari-capable font available on this machine')
    from fontTools.ttLib import TTCollection
    import shutil
    for source, target in (('arial.ttf', 'NotoSans-Regular.ttf'), ('arialbd.ttf', 'NotoSans-Bold.ttf'),
                           ('ariali.ttf', 'NotoSans-Italic.ttf')):
        shutil.copy(windows / source, tmp_path / target)
    collection = TTCollection(str(windows / 'Nirmala.ttc'))
    collection.fonts[0].save(str(tmp_path / 'NotoSansDevanagari-Regular.ttf'))
    return tmp_path


def hindi_report(db, user, client, headers):
    user.full_name = 'अनन्या शर्मा'
    db.add(StudentProfile(user_id=user.id, field_of_study='कंप्यूटर विज्ञान', target_role='डेटा विश्लेषक'))
    db.commit()
    client.post('/api/v1/learning-progress/roadmaps', headers=headers)
    client.put('/api/v1/learning-progress/roadmaps/active/review',
               json={'review_on': (TODAY + timedelta(days=7)).isoformat(),
                     'student_feedback': 'मुझे हर दिन एक घंटा पढ़ना है। ' * 40}, headers=headers)
    return report_service.build(db, user.id)


def page_count(pdf):
    return pdf.count(b'/Type /Page\n') + pdf.count(b'/Type /Page ') + pdf.count(b'/Type /Page>')


def test_pdf_with_unicode_font_embeds_devanagari(client, db_session, test_user, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setenv('REPORT_FONT_DIR', str(unicode_font_dir(tmp_path)))
    status = report_service.font_status()
    assert status['unicode'] is True
    report = hindi_report(db_session, test_user, client, auth_headers)
    pdf = report_service.pdf(report)
    assert pdf.startswith(b'%PDF') and b'/FontFile2' in pdf and b'Nirmala' in pdf
    assert page_count(pdf) >= 2  # long Hindi feedback flows onto further pages


def test_pdf_without_unicode_font_degrades_safely(client, db_session, test_user, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setenv('REPORT_FONT_DIR', str(tmp_path / 'missing'))
    assert report_service.font_status()['unicode'] is False
    pdf = report_service.pdf(hindi_report(db_session, test_user, client, auth_headers))
    assert pdf.startswith(b'%PDF') and b'/FontFile2' not in pdf


def test_pdf_long_content_and_empty_data(db_session, test_user, client, auth_headers):
    empty = report_service.build(db_session, test_user.id)
    assert empty['reference']['plan_reference'] is None and empty['verified_academic']['summary']['status'] == 'consent_required'
    assert empty['self_reported']['reported_minutes'] == 0 and empty['completion']['total'] == 0
    assert report_service.pdf(empty).startswith(b'%PDF')
    client.post('/api/v1/learning-progress/roadmaps', headers=auth_headers)
    report = report_service.build(db_session, test_user.id)
    report['remaining_gaps'] = [f'Skill gap {i}: ' + 'very long explanation ' * 12 for i in range(80)]
    pdf = report_service.pdf(report)
    assert page_count(pdf) >= 4


def test_pdf_shows_missing_marks_as_dash_not_zero(db_session, test_user):
    consent_service.set_consent(db_session, test_user, 'academic_records', True, 'web')
    s = AcademicSubject(code='CS401', name='DSA')
    db_session.add(s)
    db_session.flush()
    from app.models.campus import AttendanceRecord
    db_session.add(AttendanceRecord(user_id=test_user.id, subject_id=s.id, period_start=TODAY - timedelta(days=20),
                                    period_end=TODAY - timedelta(days=1), sessions_held=10, sessions_attended=9,
                                    source='manual_import'))
    db_session.flush()
    report = report_service.build(db_session, test_user.id)
    row = report['verified_academic']['summary']['subjects'][0]
    assert row['percent'] is None and report['verified_academic']['summary']['overall_percent'] is None
    assert report_service.pdf(report).startswith(b'%PDF')
