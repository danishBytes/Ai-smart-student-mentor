"""Username staff authentication, provisioning, permissions, learner categories, guardian consent,
academic evidence review, institution association, the public contact form and isolation."""
import pytest

from app.core.security import create_access_token, hash_password
from app.models.campus import AuditEvent
from app.models.learner import AcademicDocument, ContactMessage
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.student_profile import StudentProfile
from app.models.user import User
from app.services import learner_service, staff_account_service as staff

API = '/api/v1'
STRONG = 'Correct-Horse-42'
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF'
PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 32


def role(db, name):
    row = db.query(Role).filter_by(name=name).first()
    if row is None:
        row = Role(name=name)
        db.add(row)
        db.flush()
    return row


def headers_for(user):
    return {'Authorization': f'Bearer {create_access_token(user)}'}


def make_staff(db, role_name, username, password=STRONG, permissions=None, must_change=False, email=None):
    user = User(full_name=f'{role_name.title()} Person', username=username, email=email,
                hashed_password=hash_password(password), role_id=role(db, role_name).id, is_active=True,
                is_verified=True, must_change_password=must_change, staff_permissions=permissions)
    db.add(user)
    db.commit()
    return user


def make_student(db, email, password=STRONG, **profile):
    user = User(full_name='Learner ' + email.split('@')[0], email=email, hashed_password=hash_password(password),
                role_id=role(db, 'student').id, is_active=True, is_verified=True)
    db.add(user)
    db.flush()
    if profile:
        db.add(StudentProfile(user_id=user.id, **profile))
    db.commit()
    return user


def staff_login(client, username, password=STRONG):
    return client.post(f'{API}/auth/staff/login', json={'username': username, 'password': password})


# ----------------------------------------------------------------------------- bootstrap

def test_bootstrap_creates_one_super_admin_and_refuses_a_second(db_session):
    role(db_session, 'super_admin')
    with pytest.raises(staff.StaffAccountError):
        staff.bootstrap_super_admin(db_session, full_name='Root Person', username='superadmin_root', password='short')
    user = staff.bootstrap_super_admin(db_session, full_name='Root Person', username='SuperAdmin_Root', password=STRONG)
    db_session.commit()
    assert user.username == 'superadmin_root' and user.hashed_password != STRONG and not user.must_change_password
    assert user.hashed_password.startswith('$argon2')
    with pytest.raises(staff.StaffAccountError, match='already exists'):
        staff.bootstrap_super_admin(db_session, full_name='Another', username='superadmin_two', password=STRONG)
    assert db_session.query(AuditEvent).filter_by(action='staff.super_admin_bootstrapped').count() == 1


@pytest.mark.parametrize('username', ['ab', '1admin', 'admin', 'Has Space', 'x' * 51, 'root'])
def test_username_rules(username):
    with pytest.raises(staff.StaffAccountError):
        staff.normalize_username(username)


def test_password_policy_rejects_weak_and_personal_passwords():
    assert staff.password_problems('alllowercaseonly')
    assert staff.password_problems('Lighthouse-Orbit-2026', username='admin_danish') == []
    assert staff.password_problems('Admin_danish-2026', username='admin_danish')
    assert staff.password_problems('Danish-Secret-99', username='admin_x', full_name='Md Danish')
    assert staff.password_problems(staff.temporary_password()) == []


# ----------------------------------------------------------------------------- staff sign-in

def test_staff_sign_in_uses_username_and_email_sign_in_refuses_staff(client, db_session):
    admin = make_staff(db_session, 'admin', 'admin_danish', email='admin@example.com')
    ok = staff_login(client, 'Admin_Danish')
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body['user']['role'] == 'admin' and body['user']['username'] == 'admin_danish'
    assert 'learners.manage' in body['user']['permissions'] and STRONG not in ok.text and 'hashed' not in ok.text
    # Email/password and the OAuth2 token route both refuse staff, even with the right password.
    refused = client.post(f'{API}/auth/login', json={'email': 'admin@example.com', 'password': STRONG})
    assert refused.status_code == 403 and 'username' in refused.json()['detail']
    assert client.post(f'{API}/auth/token', data={'username': 'admin@example.com', 'password': STRONG}).status_code == 403
    # Staff never get an emailed reset code; the response is the same generic one.
    assert client.post(f'{API}/auth/forgot-password', json={'email': 'admin@example.com'}).status_code == 200
    assert db_session.query(AuditEvent).filter_by(action='staff.login', subject_user_id=admin.id).count() == 1


def test_staff_sign_in_failures_are_generic_and_audited(client, db_session):
    make_staff(db_session, 'admin', 'admin_one')
    student = make_student(db_session, 'learner@example.com')
    student.username = 'student_name'
    db_session.commit()
    wrong = staff_login(client, 'admin_one', 'Wrong-password-1')
    unknown = staff_login(client, 'nobody_here')
    as_student = staff_login(client, 'student_name')
    assert wrong.status_code == unknown.status_code == as_student.status_code == 401
    assert wrong.json() == unknown.json() == as_student.json() == {'detail': 'Invalid username or password'}
    assert db_session.query(AuditEvent).filter_by(action='staff.login_failed').count() == 3


def test_staff_sign_in_is_throttled_and_inactive_accounts_refused(client, db_session):
    user = make_staff(db_session, 'faculty', 'faculty_throttle')
    for _ in range(10):
        assert staff_login(client, 'faculty_throttle', 'Wrong-password-1').status_code == 401
    assert staff_login(client, 'faculty_throttle').status_code == 429
    from app.core import rate_limit
    rate_limit.reset()
    user.is_active = False
    db_session.commit()
    assert staff_login(client, 'faculty_throttle').status_code == 403


def test_temporary_password_must_be_changed_before_portal_use(client, db_session):
    make_staff(db_session, 'admin', 'admin_new', password='Temp-Password-77', must_change=True)
    login = staff_login(client, 'admin_new', 'Temp-Password-77').json()
    assert login['user']['must_change_password'] is True
    auth = {'Authorization': 'Bearer ' + login['access_token']}
    blocked = client.get(f'{API}/admin/dashboard', headers=auth)
    assert blocked.status_code == 403 and 'Password change required' in blocked.json()['detail']
    weak = client.post(f'{API}/auth/staff/change-password', headers=auth,
                       json={'current_password': 'Temp-Password-77', 'new_password': 'weakweakweak'})
    assert weak.status_code == 400
    wrong = client.post(f'{API}/auth/staff/change-password', headers=auth,
                        json={'current_password': 'not-it-at-all', 'new_password': 'Brand-New-Secret-8'})
    assert wrong.status_code == 400
    changed = client.post(f'{API}/auth/staff/change-password', headers=auth,
                          json={'current_password': 'Temp-Password-77', 'new_password': 'Brand-New-Secret-8'})
    assert changed.status_code == 200, changed.text
    assert changed.json()['user']['must_change_password'] is False
    # The old refresh token was revoked by the change.
    assert client.post(f'{API}/auth/refresh', json={'refresh_token': login['refresh_token']}).status_code == 401
    fresh = {'Authorization': 'Bearer ' + changed.json()['access_token']}
    assert client.get(f'{API}/admin/dashboard', headers=fresh).status_code == 200
    assert staff_login(client, 'admin_new', 'Brand-New-Secret-8').status_code == 200


def test_students_cannot_use_staff_password_change(client, auth_headers):
    response = client.post(f'{API}/auth/staff/change-password', headers=auth_headers,
                           json={'current_password': 'x', 'new_password': 'Brand-New-Secret-8'})
    assert response.status_code == 403


# ----------------------------------------------------------------------------- provisioning

def test_super_admin_provisions_admin_with_permissions(client, db_session):
    root = make_staff(db_session, 'super_admin', 'superadmin')
    role(db_session, 'faculty')
    role(db_session, 'admin')
    created = client.post(f'{API}/staff-accounts', headers=headers_for(root), json={
        'full_name': 'Danish Admin', 'username': 'admin_danish', 'role': 'admin',
        'permissions': ['academic.verify', 'support.manage']})
    assert created.status_code == 201, created.text
    temporary = created.json()['temporary_password']
    assert created.json()['account']['must_change_password'] is True and len(temporary) >= 16
    assert created.json()['account']['permissions'] == ['academic.verify', 'support.manage']
    stored = db_session.query(User).filter_by(username='admin_danish').one()
    assert stored.hashed_password != temporary and stored.email is None
    duplicate = client.post(f'{API}/staff-accounts', headers=headers_for(root), json={
        'full_name': 'Other', 'username': 'admin_danish', 'role': 'faculty'})
    assert duplicate.status_code == 409
    # No HTTP route creates a super administrator.
    assert client.post(f'{API}/staff-accounts', headers=headers_for(root), json={
        'full_name': 'Second Root', 'username': 'root_two', 'role': 'super_admin'}).status_code == 422
    assert client.post(f'{API}/staff-accounts', headers=headers_for(root), json={
        'full_name': 'Bad', 'username': 'admin_bad', 'role': 'admin', 'permissions': ['everything']}).status_code == 422
    assert db_session.query(AuditEvent).filter_by(action='staff.created', subject_user_id=stored.id).count() == 1


def test_admin_permissions_are_enforced_by_the_backend(client, db_session):
    limited = make_staff(db_session, 'admin', 'admin_limited', permissions=['academic.verify'])
    auth = headers_for(limited)
    assert client.get(f'{API}/admin/skills', headers=auth).status_code == 403
    assert client.get(f'{API}/admin/users', headers=auth).status_code == 403
    assert client.get(f'{API}/admin/audit-events', headers=auth).status_code == 403
    assert client.get(f'{API}/admin/institution', headers=auth).status_code == 403
    assert client.get(f'{API}/staff/academic-documents', headers=auth).status_code == 200
    # Legacy administrators (no explicit grants) keep the default set.
    legacy = make_staff(db_session, 'admin', 'admin_legacy')
    assert client.get(f'{API}/admin/users', headers=headers_for(legacy)).status_code == 200


def test_admin_cannot_escalate_or_manage_admins(client, db_session):
    root = make_staff(db_session, 'super_admin', 'superadmin')
    admin = make_staff(db_session, 'admin', 'admin_plain', permissions=['learners.manage'])
    other = make_staff(db_session, 'admin', 'admin_other')
    auth = headers_for(admin)
    assert client.post(f'{API}/staff-accounts', headers=auth, json={
        'full_name': 'New Admin', 'username': 'admin_new', 'role': 'admin'}).status_code == 403
    assert client.post(f'{API}/staff-accounts', headers=auth, json={
        'full_name': 'New Faculty', 'username': 'faculty_new', 'role': 'faculty'}).status_code == 403
    assert client.patch(f'{API}/staff-accounts/{admin.id}', headers=auth,
                        json={'permissions': list(staff_permissions_all())}).status_code == 403
    assert client.patch(f'{API}/staff-accounts/{other.id}', headers=auth, json={'is_active': False}).status_code == 403
    assert client.patch(f'{API}/staff-accounts/{root.id}', headers=auth, json={'is_active': False}).status_code in (403, 404)
    assert client.post(f'{API}/staff-accounts/{root.id}/reset-password', headers=auth).status_code in (403, 404)
    assert client.get(f'{API}/super-admin/overview', headers=auth).status_code == 403
    # The super administrator cannot deactivate themself either.
    assert client.patch(f'{API}/staff-accounts/{root.id}', headers=headers_for(root),
                        json={'is_active': False}).status_code == 403


def staff_permissions_all():
    from app.core.permissions import ADMIN_PERMISSIONS
    return ADMIN_PERMISSIONS


def test_faculty_provisioning_by_permitted_admin_and_reset(client, db_session):
    role(db_session, 'faculty')
    provisioner = make_staff(db_session, 'admin', 'admin_hr', permissions=['faculty.provision'])
    auth = headers_for(provisioner)
    created = client.post(f'{API}/staff-accounts', headers=auth, json={
        'full_name': 'Prof Rao', 'username': 'faculty_rao', 'role': 'faculty', 'email': 'rao@example.edu'})
    assert created.status_code == 201, created.text
    faculty_id = created.json()['account']['id']
    first = created.json()['temporary_password']
    assert staff_login(client, 'faculty_rao', first).status_code == 200
    listing = client.get(f'{API}/staff-accounts', headers=auth).json()
    assert {row['role'] for row in listing} == {'faculty'}
    reset = client.post(f'{API}/staff-accounts/{faculty_id}/reset-password', headers=auth)
    assert reset.status_code == 200
    assert staff_login(client, 'faculty_rao', first).status_code == 401
    assert staff_login(client, 'faculty_rao', reset.json()['temporary_password']).status_code == 200
    assert client.patch(f'{API}/staff-accounts/{faculty_id}', headers=auth, json={'role': 'admin'}).status_code == 403


def test_super_admin_updates_staff_and_revokes_sessions(client, db_session):
    root = make_staff(db_session, 'super_admin', 'superadmin')
    role(db_session, 'faculty')
    admin = make_staff(db_session, 'admin', 'admin_x')
    login = staff_login(client, 'admin_x').json()
    response = client.patch(f'{API}/staff-accounts/{admin.id}', headers=headers_for(root),
                            json={'permissions': ['content.manage'], 'username': 'admin_content'})
    assert response.status_code == 200, response.text
    assert response.json()['permissions'] == ['content.manage'] and response.json()['username'] == 'admin_content'
    assert client.post(f'{API}/auth/refresh', json={'refresh_token': login['refresh_token']}).status_code == 401
    demoted = client.patch(f'{API}/staff-accounts/{admin.id}', headers=headers_for(root), json={'role': 'faculty'})
    assert demoted.json()['role'] == 'faculty' and demoted.json()['permissions'] is None
    overview = client.get(f'{API}/super-admin/overview', headers=headers_for(root)).json()
    assert overview['database'] == 'ok' and 'accounts_by_role' in overview


# ----------------------------------------------------------------------------- learner categories

def complete(client, headers, **fields):
    draft = client.put(f'{API}/users/me/profile/draft', headers=headers, json=fields)
    assert draft.status_code in (200, 201), draft.text
    return client.post(f'{API}/users/me/profile/complete', headers=headers)


def test_school_learner_completes_without_academic_fields(client, auth_headers):
    response = complete(client, auth_headers, learner_type='school', age_band='13_15', grade_level='Class 8',
                        preferred_language='hinglish', learning_interests=['Science', 'Coding'],
                        subjects=['Mathematics', 'Science'], learning_goal='Understand fractions and start Python')
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['onboarding_status'] == 'completed' and body['institution'] is None
    assert body['guardian_consent_status'] == 'pending'


def test_self_learner_skips_academics_and_college_learner_needs_them(client, auth_headers, second_auth_headers):
    selfish = complete(client, auth_headers, learner_type='self', age_band='18_plus', preferred_language='en',
                       learning_interests=['Web development'], learning_goal='Build a portfolio site')
    assert selfish.status_code == 200 and selfish.json()['guardian_consent_status'] == 'not_required'
    college = complete(client, second_auth_headers, learner_type='college', age_band='18_plus', preferred_language='en',
                       learning_interests=['Machine learning'], learning_goal='Get an ML internship')
    assert college.status_code == 422
    missing = {error['loc'][-1] for error in college.json()['detail']}
    assert missing == {'institution', 'qualification', 'field_of_study', 'current_year'}
    fixed = complete(client, second_auth_headers, institution='Example Institute of Technology', qualification='B.Tech',
                     field_of_study='Computer Science', current_year='3', semester='5', graduation_year=2027,
                     enrollment_number='EIT2023CS041')
    assert fixed.status_code == 200, fixed.text
    assert fixed.json()['institution_status'] == 'not_submitted'


def test_learners_cannot_set_verification_or_consent_status(client, auth_headers):
    complete(client, auth_headers, learner_type='college', age_band='18_plus')
    for field, value in (('institution_status', 'verified'), ('guardian_consent_status', 'confirmed'),
                         ('institution_reviewed_at', '2026-01-01T00:00:00Z')):
        assert client.patch(f'{API}/users/me/profile', headers=auth_headers, json={field: value}).status_code == 422


def test_invalid_learner_values_are_rejected(client, auth_headers):
    for payload in ({'learner_type': 'admin'}, {'age_band': '30'}, {'preferred_language': 'fr'},
                    {'subjects': ['']}, {'graduation_year': 1900}):
        assert client.put(f'{API}/users/me/profile/draft', headers=auth_headers, json=payload).status_code == 422


# ----------------------------------------------------------------------------- guardian consent

def test_minor_features_wait_for_guardian_consent(client, db_session, auth_headers, test_user, monkeypatch):
    complete(client, auth_headers, learner_type='school', age_band='under_13', grade_level='Class 6',
             preferred_language='en', learning_interests=['Maths'], learning_goal='Practise multiplication')
    conversation = client.post(f'{API}/mentor/conversations', headers=auth_headers, json={'title': 'Maths help'})
    assert conversation.status_code == 201
    blocked = client.post(f'{API}/mentor/conversations/{conversation.json()["id"]}/messages', headers=auth_headers,
                          json={'content': 'What is 7 times 8?'})
    assert blocked.status_code == 403 and 'guardian' in blocked.json()['detail']
    assert client.post(f'{API}/learning-progress/share-links', headers=auth_headers,
                       json={'minutes': 60}).status_code in (403, 422)
    # Asking a person for help is never blocked; attaching a report is.
    assert client.post(f'{API}/referrals', headers=auth_headers, json={
        'category': 'academic', 'message': 'I need help with my maths homework please'}).status_code == 201
    assert client.post(f'{API}/referrals', headers=auth_headers, json={
        'category': 'academic', 'message': 'Please look at my progress report', 'share_progress_report': True}
    ).status_code == 403

    sent = {}
    monkeypatch.setattr('app.api.v1.learner.send_plain_email',
                        lambda to, subject, body, reply_to=None: sent.update(to=to, body=body))
    own = client.post(f'{API}/users/me/guardian-consent', headers=auth_headers,
                      json={'guardian_email': test_user.email})
    assert own.status_code == 422
    request = client.post(f'{API}/users/me/guardian-consent', headers=auth_headers,
                          json={'guardian_email': 'parent@example.com'})
    assert request.status_code == 202, request.text
    token = sent['body'].split('#token=')[1].split()[0]
    profile = db_session.query(StudentProfile).filter_by(user_id=test_user.id).one()
    assert profile.guardian_token_hash != token and len(profile.guardian_token_hash) == 64
    details = client.post(f'{API}/guardian-consent/details', json={'token': token})
    assert details.status_code == 200 and details.json()['learner_first_name'] == 'Test'
    assert client.post(f'{API}/guardian-consent/decision', json={'token': token, 'decision': True}).status_code == 422
    confirmed = client.post(f'{API}/guardian-consent/decision',
                            json={'token': token, 'decision': True, 'confirm_relationship': True})
    assert confirmed.json() == {'guardian_consent_status': 'confirmed'}
    # One-time link.
    assert client.post(f'{API}/guardian-consent/details', json={'token': token}).status_code == 404
    db_session.expire_all()
    assert learner_service.guardian_consent_ok(db_session.query(StudentProfile).filter_by(user_id=test_user.id).one())


def test_adult_does_not_need_guardian_and_bad_tokens_fail(client, auth_headers):
    complete(client, auth_headers, learner_type='self', age_band='18_plus')
    assert client.post(f'{API}/users/me/guardian-consent', headers=auth_headers,
                       json={'guardian_email': 'parent@example.com'}).status_code == 409
    assert client.post(f'{API}/guardian-consent/details', json={'token': 'x' * 40}).status_code == 404


# ----------------------------------------------------------------------------- academic documents

@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setenv('ACADEMIC_UPLOAD_DIR', str(tmp_path))
    return tmp_path


def college(client, headers):
    response = complete(client, headers, learner_type='college', age_band='18_plus', preferred_language='en',
                        learning_interests=['Data science'], learning_goal='Data analyst role',
                        institution='Example University', qualification='BSc', field_of_study='Statistics',
                        current_year='2', enrollment_number='EU-2025-117')
    assert response.status_code == 200, response.text


def upload(client, headers, content=PDF, name='marks.pdf', kind='marksheet'):
    return client.post(f'{API}/users/me/academic-documents', headers=headers,
                       data={'document_type': kind, 'title': 'Semester 3 marksheet'},
                       files={'file': (name, content, 'application/octet-stream')})


def test_document_upload_validation(client, auth_headers, second_auth_headers, upload_dir):
    complete(client, second_auth_headers, learner_type='self', age_band='18_plus')
    assert upload(client, second_auth_headers).status_code == 409
    college(client, auth_headers)
    assert upload(client, auth_headers, content=b'MZ\x90\x00 not a document').status_code == 415
    assert upload(client, auth_headers, content=b'').status_code == 422
    assert upload(client, auth_headers, content=PDF + b'0' * (5 * 1024 * 1024)).status_code == 413
    assert upload(client, auth_headers, kind='passport').status_code == 422
    ok = upload(client, auth_headers, content=PNG, name='..\\..\\evil<script>.png')
    assert ok.status_code == 201, ok.text
    assert ok.json()['content_type'] == 'image/png' and ok.json()['status'] == 'pending'
    assert '/' not in ok.json()['original_filename'] and '<' not in ok.json()['original_filename']
    stored = list(upload_dir.iterdir())
    assert len(stored) == 1 and stored[0].read_bytes() == PNG


def test_document_review_by_admin_and_scoped_faculty(client, db_session, auth_headers, second_auth_headers,
                                                     test_user, upload_dir):
    from app.models.organization import Department, FacultyDepartment
    college(client, auth_headers)
    document = upload(client, auth_headers).json()
    reviewer = make_staff(db_session, 'admin', 'admin_reviewer', permissions=['academic.verify'])
    outsider = make_staff(db_session, 'faculty', 'faculty_outside')
    insider = make_staff(db_session, 'faculty', 'faculty_inside')
    dept = Department(code='STA', name='Statistics')
    db_session.add(dept)
    db_session.flush()
    db_session.add(FacultyDepartment(user_id=insider.id, department_id=dept.id))
    db_session.query(StudentProfile).filter_by(user_id=test_user.id).update({'department_id': dept.id})
    db_session.commit()

    # Another learner and out-of-scope faculty see nothing.
    assert client.get(f'{API}/users/me/academic-documents/{document["id"]}/file', headers=second_auth_headers).status_code == 404
    assert client.get(f'{API}/staff/academic-documents', headers=headers_for(outsider)).json() == []
    assert client.get(f'{API}/staff/academic-documents/{document["id"]}/file', headers=headers_for(outsider)).status_code == 404
    assert client.post(f'{API}/staff/academic-documents/{document["id"]}/review', headers=headers_for(outsider),
                       json={'decision': 'verified'}).status_code == 404
    # Students cannot review their own evidence.
    assert client.post(f'{API}/staff/academic-documents/{document["id"]}/review', headers=auth_headers,
                       json={'decision': 'verified'}).status_code == 403

    listed = client.get(f'{API}/staff/academic-documents', headers=headers_for(insider)).json()
    assert [row['id'] for row in listed] == [document['id']] and listed[0]['enrollment_number'] == 'EU-2025-117'
    file = client.get(f'{API}/staff/academic-documents/{document["id"]}/file', headers=headers_for(insider))
    assert file.status_code == 200 and file.content == PDF and file.headers['cache-control'] == 'no-store'
    no_reason = client.post(f'{API}/staff/academic-documents/{document["id"]}/review', headers=headers_for(reviewer),
                            json={'decision': 'rejected'})
    assert no_reason.status_code == 422
    rejected = client.post(f'{API}/staff/academic-documents/{document["id"]}/review', headers=headers_for(reviewer),
                           json={'decision': 'rejected', 'reason': 'The scan is unreadable; please upload a clearer copy.'})
    assert rejected.status_code == 200 and rejected.json()['status'] == 'rejected'
    assert client.post(f'{API}/staff/academic-documents/{document["id"]}/review', headers=headers_for(insider),
                       json={'decision': 'verified'}).status_code == 409
    mine = client.get(f'{API}/users/me/academic-documents', headers=auth_headers).json()
    assert mine[0]['review_reason'].startswith('The scan')
    assert client.delete(f'{API}/users/me/academic-documents/{document["id"]}', headers=auth_headers).status_code == 409
    second = upload(client, auth_headers).json()
    assert client.delete(f'{API}/users/me/academic-documents/{second["id"]}', headers=auth_headers).status_code == 204
    actions = {row.action for row in db_session.query(AuditEvent).filter_by(subject_user_id=test_user.id)}
    assert {'academic_document.submitted', 'academic_document.viewed', 'academic_document.rejected',
            'academic_document.withdrawn'} <= actions


def test_tampered_document_is_not_served(client, db_session, auth_headers, upload_dir):
    college(client, auth_headers)
    document = upload(client, auth_headers).json()
    row = db_session.get(AcademicDocument, __import__('uuid').UUID(document['id']))
    (upload_dir / row.storage_key).write_bytes(PDF + b'tampered')
    assert client.get(f'{API}/users/me/academic-documents/{document["id"]}/file', headers=auth_headers).status_code == 409


# ----------------------------------------------------------------------------- institution association

def test_institution_association_request_and_review(client, db_session, auth_headers, test_user):
    complete(client, auth_headers, learner_type='college', age_band='18_plus')
    assert client.post(f'{API}/users/me/institution-association', headers=auth_headers).status_code == 422
    college(client, auth_headers)
    assert client.post(f'{API}/users/me/institution-association', headers=auth_headers).json() == {'institution_status': 'pending'}
    assert client.post(f'{API}/users/me/institution-association', headers=auth_headers).status_code == 409
    reviewer = make_staff(db_session, 'admin', 'admin_verify', permissions=['academic.verify'])
    pending = client.get(f'{API}/staff/institution-requests', headers=headers_for(reviewer)).json()
    assert [row['user_id'] for row in pending] == [str(test_user.id)]
    verified = client.post(f'{API}/staff/institution-requests/{test_user.id}/review', headers=headers_for(reviewer),
                           json={'decision': 'verified'})
    assert verified.json() == {'institution_status': 'verified'}
    profile = client.get(f'{API}/users/me/profile', headers=auth_headers).json()
    assert profile['institution_status'] == 'verified' and profile['institution_reviewed_at']


# ----------------------------------------------------------------------------- contact form

def test_public_contact_form_stores_messages(client, db_session, monkeypatch):
    monkeypatch.delenv('CONTACT_TO_EMAIL', raising=False)
    payload = {'name': 'Asha Verma', 'email': 'Asha@Example.com', 'topic': 'institution',
               'subject': 'Pilot for our college', 'message': 'We would like to discuss a campus pilot.'}
    assert client.post(f'{API}/contact', json=payload).status_code == 202
    row = db_session.query(ContactMessage).one()
    assert row.email == 'asha@example.com' and row.status == 'new' and row.user_id is None
    # Honeypot submissions are acknowledged but not stored.
    assert client.post(f'{API}/contact', json={**payload, 'website': 'http://spam.example'}).status_code == 202
    assert db_session.query(ContactMessage).count() == 1
    assert client.post(f'{API}/contact', json={**payload, 'subject': 'line\nbreak'}).status_code == 422
    for _ in range(3):
        client.post(f'{API}/contact', json=payload)
    assert client.post(f'{API}/contact', json=payload).status_code == 429


def test_contact_messages_need_support_permission(client, db_session, auth_headers, monkeypatch):
    monkeypatch.delenv('CONTACT_TO_EMAIL', raising=False)
    client.post(f'{API}/contact', json={'name': 'Ravi', 'email': 'ravi@example.com', 'subject': 'Question',
                                        'message': 'How do assessments work?'})
    assert client.get(f'{API}/admin/contact-messages', headers=auth_headers).status_code == 403
    content_only = make_staff(db_session, 'admin', 'admin_content', permissions=['content.manage'])
    assert client.get(f'{API}/admin/contact-messages', headers=headers_for(content_only)).status_code == 403
    support = make_staff(db_session, 'admin', 'admin_support', permissions=['support.manage'])
    rows = client.get(f'{API}/admin/contact-messages', headers=headers_for(support)).json()
    assert len(rows) == 1
    updated = client.patch(f'{API}/admin/contact-messages/{rows[0]["id"]}', headers=headers_for(support),
                           json={'status': 'closed', 'staff_note': 'Replied by email'})
    assert updated.json() == {'status': 'closed'}


# ----------------------------------------------------------------------------- isolation

def test_two_learners_cannot_read_each_others_profile_or_documents(client, db_session, upload_dir):
    first = make_student(db_session, 'first@example.com')
    second = make_student(db_session, 'second@example.com')
    college(client, headers_for(first))
    complete(client, headers_for(second), learner_type='self', age_band='18_plus', preferred_language='en',
             learning_interests=['Design'], learning_goal='Learn UI design')
    document = upload(client, headers_for(first)).json()
    assert client.get(f'{API}/users/me/profile', headers=headers_for(second)).json()['learner_type'] == 'self'
    assert client.get(f'{API}/users/me/academic-documents', headers=headers_for(second)).json() == []
    assert client.delete(f'{API}/users/me/academic-documents/{document["id"]}',
                         headers=headers_for(second)).status_code == 404
    assert client.get(f'{API}/staff/academic-documents', headers=headers_for(second)).status_code == 403
    assert client.get(f'{API}/staff-accounts', headers=headers_for(second)).status_code == 403
    assert client.post(f'{API}/staff-accounts', headers=headers_for(second), json={
        'full_name': 'Sneaky', 'username': 'sneaky_admin', 'role': 'admin'}).status_code == 403
    assert db_session.query(RefreshSession).count() == 0


# ----------------------------------------------------------------------------- Mentor personalisation

def test_mentor_prompt_uses_learner_category_and_preferred_language(db_session, test_user):
    from types import SimpleNamespace
    from app.services import mentor_context, mentor_service
    db_session.add(StudentProfile(user_id=test_user.id, learner_type='school', age_band='13_15', grade_level='Class 8',
                                  preferred_language='hinglish', subjects=['Mathematics'], learning_interests=['Coding']))
    db_session.commit()
    audience, language = mentor_context.audience(db_session, test_user.id)
    assert 'school student in Class 8' in audience and 'personal details' in audience and language == 'hinglish'
    facts, _ = mentor_context.build(db_session, test_user.id, 'basic')
    assert facts['profile']['Learner category'] == 'school student'
    assert facts['profile']['Subjects (self-reported)'] == 'Mathematics'
    intent = mentor_service.classify('Explain loops in Python')
    settings = SimpleNamespace(max_context=8000)
    messages = mentor_service.build_messages('Explain loops in Python', intent, facts, [], [], settings,
                                             language=language, audience=audience)
    prompt = messages[-1]['content']
    assert 'AUDIENCE: a school student' in prompt and 'Roman Hinglish' in prompt and 'English alphabet' in prompt
    # Naming the Hindi script in a Hinglish prompt made qwen2.5:3b switch to it on follow-ups.
    assert 'Devanagari' not in prompt
    assert 'explain again more simply' in messages[0]['content']


def test_self_learner_audience_does_not_assume_a_degree(db_session, test_user):
    from app.services import mentor_context
    db_session.add(StudentProfile(user_id=test_user.id, learner_type='self', age_band='18_plus'))
    db_session.commit()
    audience, language = mentor_context.audience(db_session, test_user.id)
    assert 'independent learner' in audience and language is None


def test_staff_access_command_assigns_username(db_session, monkeypatch, capsys):
    from app.commands import staff_access
    admin = make_staff(db_session, 'admin', None, email='legacy-admin@example.com')
    monkeypatch.setattr(staff_access, 'SessionLocal', lambda: db_session)
    monkeypatch.setattr(db_session, 'close', lambda: None)
    assert staff_access.main(['assign-username', '--email', 'legacy-admin@example.com', '--username', 'admin_legacy']) == 0
    db_session.refresh(admin)
    assert admin.username == 'admin_legacy'
    assert staff_access.main(['assign-username', '--email', 'nobody@example.com', '--username', 'admin_z']) == 1


def sync_cli(db_session, monkeypatch, settings):
    from app.commands import staff_access
    monkeypatch.setattr(staff_access, 'SessionLocal', lambda: db_session)
    monkeypatch.setattr(db_session, 'close', lambda: None)
    for name in ('SUPERADMIN_USERNAME', 'SUPERADMIN_PASSWORD', 'SUPERADMIN_FULL_NAME', 'SUPERADMIN_CONTACT_EMAIL'):
        monkeypatch.delenv(name, raising=False)
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    database = staff_access.engine.url.database
    return lambda *extra: staff_access.main(['sync-super-admin', '--database', database, *extra])


def super_admins(db_session):
    return db_session.query(User).join(Role).filter(Role.name == 'super_admin').all()


NEW_SUPER = 'N3w-Super!Secret-2026'


def test_sync_super_admin_renames_and_repasswords_the_single_existing_account(client, db_session, monkeypatch, capsys):
    old = make_staff(db_session, 'super_admin', 'old_super')
    staff_login(client, 'old_super')
    run = sync_cli(db_session, monkeypatch, {'SUPERADMIN_USERNAME': ' Head_Super ', 'SUPERADMIN_PASSWORD': NEW_SUPER})

    assert run('--dry-run') == 0
    db_session.refresh(old)
    assert old.username == 'old_super' and 'Dry run' in capsys.readouterr().out

    assert run() == 0
    output = capsys.readouterr().out
    assert NEW_SUPER not in output and 'head_super' in output
    assert [user.id for user in super_admins(db_session)] == [old.id]  # no duplicate account
    assert client.post('/api/v1/auth/staff/login', json={'username': 'old_super', 'password': STRONG}).status_code == 401
    assert client.post('/api/v1/auth/staff/login', json={'username': 'head_super', 'password': STRONG}).status_code == 401
    response = client.post('/api/v1/auth/staff/login', json={'username': 'head_super', 'password': NEW_SUPER})
    assert response.status_code == 200 and response.json()['user']['role'] == 'super_admin'
    assert db_session.query(RefreshSession).filter_by(user_id=old.id, revoked_at=None).count() == 1  # only the new one
    event = db_session.query(AuditEvent).filter_by(action='staff.super_admin_synced').one()
    assert event.details == {'channel': 'cli', 'previous_username': 'old_super', 'password_changed': True}
    assert NEW_SUPER not in str(event.details)

    assert run() == 0  # idempotent
    assert 'already matches' in capsys.readouterr().out
    assert db_session.query(AuditEvent).filter_by(action='staff.super_admin_synced').count() == 1


def test_sync_super_admin_creates_when_missing_and_refuses_unsafe_changes(db_session, monkeypatch, capsys, tmp_path):
    env_file = tmp_path / 'settings.env'
    env_file.write_text(f'SUPERADMIN_USERNAME=first_super\nSUPERADMIN_PASSWORD={NEW_SUPER}\n'
                        'SUPERADMIN_FULL_NAME=Head Person\n', encoding='utf-8')
    role(db_session, 'super_admin')
    run = sync_cli(db_session, monkeypatch, {})
    from app.commands import staff_access
    assert staff_access.main(['sync-super-admin', '--database', 'some_other_db', '--env-file', str(env_file)]) == 1
    assert run() == 1  # nothing configured in the environment
    assert not super_admins(db_session)

    assert run('--env-file', str(env_file)) == 0
    [created] = super_admins(db_session)
    assert created.username == 'first_super' and not created.must_change_password

    # A weak password or a username owned by someone else changes nothing.
    weak = tmp_path / 'weak.env'
    weak.write_text('SUPERADMIN_USERNAME=first_super\nSUPERADMIN_PASSWORD=short\n', encoding='utf-8')
    assert run('--env-file', str(weak)) == 1
    make_staff(db_session, 'faculty', 'taken_name')
    taken = tmp_path / 'taken.env'
    taken.write_text(f'SUPERADMIN_USERNAME=taken_name\nSUPERADMIN_PASSWORD={NEW_SUPER}\n', encoding='utf-8')
    assert run('--env-file', str(taken)) == 1
    db_session.refresh(created)
    assert created.username == 'first_super'

    # With two super administrators and no username match the command will not guess.
    make_staff(db_session, 'super_admin', 'second_super')
    other = tmp_path / 'other.env'
    other.write_text(f'SUPERADMIN_USERNAME=third_super\nSUPERADMIN_PASSWORD={NEW_SUPER}\n', encoding='utf-8')
    assert run('--env-file', str(other)) == 1
    assert sorted(user.username for user in super_admins(db_session)) == ['first_super', 'second_super']
    assert NEW_SUPER not in capsys.readouterr().out


# ----------------------------------------------------------------------------- learning catalog

def test_catalog_seed_is_complete_valid_and_insert_only(db_session):
    from app.commands import catalog_content as content
    from app.commands.seed_catalog import seed
    from app.models.intelligence import Assessment, AssessmentQuestion, CareerRole, Skill
    from app.models.learning_resource import LearningResource
    # Content sanity: every reference resolves and every question is answerable.
    slugs = {row[0] for row in content.SKILLS}
    assert len(slugs) == len(content.SKILLS)
    assert all(set(resource[8]) <= slugs and resource[1].startswith('https://') for resource in content.RESOURCES)
    assert len({resource[1] for resource in content.RESOURCES}) == len(content.RESOURCES)
    for title, slug, _category, _difficulty, _description, questions in content.ASSESSMENTS:
        assert slug in slugs and len(questions) >= 6, title
        for text, options, answer, explanation in questions:
            assert explanation and (isinstance(answer, bool) if options is None else answer in options), text
    covered = {row[1] for row in content.ASSESSMENTS}
    assert covered == slugs, 'every skill needs a diagnostic assessment'
    assert all(skill in slugs for career in content.CAREERS for skill, _level, _weight in career[4])

    # An existing resource with a catalog URL is never overwritten.
    db_session.add(LearningResource(title='Custom title', url=content.RESOURCES[0][1], resource_type='article',
                                    difficulty='beginner', estimated_duration_minutes=5, language='en'))
    db_session.flush()
    first = seed(db_session)
    assert first['skills'] == len(content.SKILLS) and first['assessments'] == len(content.ASSESSMENTS)
    assert first['resources'] == len(content.RESOURCES) - 1
    assert db_session.query(LearningResource).filter_by(url=content.RESOURCES[0][1]).one().title == 'Custom title'
    assert db_session.query(AssessmentQuestion).count() == sum(len(a[5]) for a in content.ASSESSMENTS)
    assert seed(db_session) == {key: 0 for key in first}
    assert db_session.query(CareerRole).filter_by(slug='data-analyst').one().requirements
    assert db_session.query(Skill).filter_by(slug='school-science').one().category == 'Science'
    assert db_session.query(Assessment).filter_by(difficulty='intermediate').count() == 6


def test_catalog_seed_command_requires_matching_database(capsys):
    from app.commands import seed_catalog
    assert seed_catalog.main(['--database', 'some_other_db', '--dry-run']) == 1
    assert 'Refusing' in capsys.readouterr().out


def test_public_catalog_lists_catalog_without_answers(client, db_session):
    from app.commands.seed_catalog import seed
    seed(db_session)
    db_session.commit()
    response = client.get(f'{API}/public/catalog')
    assert response.status_code == 200
    body = response.json()
    assert 'Mathematics' in body['categories'] and len(body['resources']) >= 40
    python = next(r for r in body['resources'] if r['title'] == 'The Python Tutorial')
    assert python['skills'] == ['Python'] and python['categories'] == ['Programming']
    maths = next(a for a in body['assessments'] if a['title'] == 'School mathematics: diagnostic')
    assert maths['question_count'] == 7 and maths['skill'] == 'Mathematics'
    assert 'correct_answer' not in response.text
    assert all(set(a) == {'id', 'title', 'description', 'category', 'difficulty', 'question_count', 'skill'} for a in body['assessments'])
