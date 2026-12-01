"""Academic records, consent, progress report/PDF, QR share links, referrals, audit and headers."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.core.security import create_access_token
from app.models.campus import AcademicMark, AcademicSubject, AttendanceRecord, AuditEvent, RoadmapShareLink
from app.models.mentor import Conversation, Message
from app.models.role import Role
from app.models.user import User
from app.services import academic_service, mentor_context, mentor_service, share_service

TODAY = date.today()


def consent(client, headers, purpose='academic_records', granted=True):
    response = client.put(f'/api/v1/users/me/consents/{purpose}', json={'granted': granted}, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def subject(db, code, name='Subject'):
    row = AcademicSubject(code=code, name=name, programme='B.Tech', semester=4)
    db.add(row)
    db.flush()
    return row


def mark(db, user, subj, name, score, maximum=20, days_ago=10, kind='quiz', source='manual_import'):
    db.add(AcademicMark(user_id=user.id, subject_id=subj.id, assessment_name=name, assessment_type=kind,
                        score=Decimal(str(score)), max_score=Decimal(str(maximum)),
                        assessed_on=TODAY - timedelta(days=days_ago), source=source))
    db.flush()


@pytest.fixture
def faculty_user(db_session):
    role = Role(name='faculty')
    db_session.add(role)
    db_session.flush()
    user = User(full_name='Faculty Mentor', email='faculty@example.com', is_active=True, is_verified=True, role_id=role.id)
    db_session.add(user)
    db_session.commit()
    return user


@pytest.fixture
def faculty_headers(faculty_user):
    return {'Authorization': f'Bearer {create_access_token(faculty_user)}'}


@pytest.fixture
def department(db_session, test_user, faculty_user):
    """CSE department: the faculty mentor is assigned to it and the test student belongs to it."""
    from app.models.organization import Department, FacultyDepartment
    from app.models.student_profile import StudentProfile
    dept = Department(code='CSE', name='Computer Science')
    db_session.add(dept)
    db_session.flush()
    db_session.add(FacultyDepartment(user_id=faculty_user.id, department_id=dept.id))
    db_session.add(StudentProfile(user_id=test_user.id, department_id=dept.id))
    db_session.commit()
    return dept


# --------------------------------------------------------------------------- consent and analytics

def test_academic_summary_requires_consent_and_withdrawal_hides_it(client, db_session, test_user, auth_headers):
    s = subject(db_session, 'CS401', 'Data Structures')
    mark(db_session, test_user, s, 'Quiz 1', 10)
    mark(db_session, test_user, s, 'Quiz 2', 8)
    db_session.commit()
    assert client.get('/api/v1/academic/me/summary', headers=auth_headers).json()['status'] == 'consent_required'
    consent(client, auth_headers)
    assert client.get('/api/v1/academic/me/summary', headers=auth_headers).json()['status'] == 'ready'
    status = consent(client, auth_headers, granted=False)
    assert next(c for c in status if c['purpose'] == 'academic_records')['granted'] is False
    assert client.get('/api/v1/academic/me/summary', headers=auth_headers).json()['status'] == 'consent_required'
    actions = {e.action for e in db_session.query(AuditEvent).filter_by(subject_user_id=test_user.id)}
    assert {'consent.granted', 'consent.withdrawn'} <= actions


def test_subject_analytics_are_deterministic_and_explained(db_session, test_user):
    dsa, dbms, os_, net = (subject(db_session, c, n) for c, n in
                           [('CS401', 'DSA'), ('CS402', 'DBMS'), ('CS403', 'OS'), ('CS404', 'Networks')])
    # DSA: 8/20, 9/20, 7/20 -> 24/60 = 40%, latest 35 vs earlier mean 42.5 -> declining 7.5
    for name, score, ago in [('Q1', 8, 30), ('Q2', 9, 20), ('Q3', 7, 10)]:
        mark(db_session, test_user, dsa, name, score, days_ago=ago)
    # DBMS: 16/20 and 18/20 -> 85% strength
    mark(db_session, test_user, dbms, 'Q1', 16, days_ago=20)
    mark(db_session, test_user, dbms, 'Q2', 18, days_ago=10)
    mark(db_session, test_user, os_, 'Q1', 2, days_ago=10)  # single record: insufficient evidence, not flagged
    db_session.add(AttendanceRecord(user_id=test_user.id, subject_id=net.id, period_start=TODAY - timedelta(days=60),
                                    period_end=TODAY - timedelta(days=1), sessions_held=40, sessions_attended=20,
                                    source='manual_import'))
    db_session.flush()
    data = academic_service.summary(db_session, test_user.id)
    by = {s['code']: s for s in data['subjects']}
    assert by['CS401']['percent'] == 40.0 and by['CS401']['status'] == 'needs_attention'
    assert by['CS401']['trend'] == 'declining' and by['CS401']['trend_change_points'] == -7.5
    # Mean of the other subjects is (85 + 10) / 2 = 47.5, only 7.5 points above DSA: not flagged.
    assert by['CS401']['flags'] == ['below_50_percent']
    assert any('below the 50%' in e for e in by['CS401']['evidence'])
    assert by['CS402']['status'] == 'strength' and by['CS402']['percent'] == 85.0
    assert by['CS403']['status'] == 'insufficient_evidence' and by['CS403']['flags'] == []
    # Attendance without marks: reported, never scored as zero.
    assert by['CS404']['status'] == 'no_assessment_records' and by['CS404']['percent'] is None
    assert by['CS404']['attendance_percent'] == 50.0 and 'low_attendance' in by['CS404']['flags']
    assert data['overall_percent'] == round((40 + 85 + 10) / 3, 1)
    assert data['needs_attention'] == ['DSA'] and data['strengths'] == ['DBMS']
    assert data['provenance'][0]['source'] == 'manual_import'


def test_no_records_is_not_zero(db_session, test_user):
    data = academic_service.summary(db_session, test_user.id)
    assert data['status'] == 'no_records' and data['overall_percent'] is None and data['subjects'] == []


def test_before_after_compares_only_common_assessment_types(db_session, test_user):
    s = subject(db_session, 'CS401', 'DSA')
    mark(db_session, test_user, s, 'Q1', 8, days_ago=30)
    mark(db_session, test_user, s, 'Lab 1', 5, maximum=10, days_ago=29, kind='lab')
    mark(db_session, test_user, s, 'Q2', 14, days_ago=5)
    other = subject(db_session, 'CS402', 'DBMS')
    mark(db_session, test_user, other, 'Mid', 20, maximum=50, days_ago=30, kind='midterm')
    mark(db_session, test_user, other, 'Quiz', 10, days_ago=5)
    result = academic_service.compare(db_session, test_user.id, TODAY - timedelta(days=15))
    by = {r['code']: r for r in result['subjects']}
    assert by['CS401']['status'] == 'comparable' and by['CS401']['compared_types'] == ['quiz']
    assert (by['CS401']['baseline_percent'], by['CS401']['review_percent'], by['CS401']['change_points']) == (40.0, 70.0, 30.0)
    assert by['CS402']['status'] == 'not_comparable' and by['CS402']['change_points'] is None
    assert 'does not show that the roadmap caused' in result['note']


def test_aggregate_suppresses_small_groups(db_session, test_user):
    s = subject(db_session, 'CS401', 'DSA')
    mark(db_session, test_user, s, 'Q1', 8)
    data = academic_service.aggregate(db_session)
    assert data['subjects'][0]['suppressed'] is True and data['subjects'][0]['mean_percent'] is None


# --------------------------------------------------------------------------- import validation

def test_import_validates_and_is_all_or_nothing(client, db_session, test_user, admin_auth_headers):
    payload = {'dry_run': False, 'subjects': [{'code': 'cs401', 'name': 'DSA', 'semester': 4}], 'marks': [
        {'student_email': test_user.email, 'subject_code': 'CS401', 'assessment_name': 'Q1', 'assessment_type': 'quiz',
         'score': 25, 'max_score': 20, 'assessed_on': TODAY.isoformat()},
        {'student_email': 'nobody@example.com', 'subject_code': 'CS401', 'assessment_name': 'Q1',
         'assessment_type': 'quiz', 'score': 5, 'max_score': 20, 'assessed_on': TODAY.isoformat()},
        {'student_email': test_user.email, 'subject_code': 'XX999', 'assessment_name': 'Q2', 'assessment_type': 'exam',
         'score': 'abc', 'max_score': 20, 'assessed_on': (TODAY + timedelta(days=3)).isoformat()},
        {'student_email': test_user.email, 'subject_code': 'CS401', 'assessment_name': 'Old', 'assessment_type': 'quiz',
         'score': 5, 'max_score': 20, 'assessed_on': '2015-01-01'},
        {'student_email': test_user.email, 'subject_code': 'CS401', 'assessment_name': 'Ok', 'assessment_type': 'quiz',
         'score': 5, 'max_score': 20, 'assessed_on': TODAY.isoformat()},
        {'student_email': test_user.email, 'subject_code': 'CS401', 'assessment_name': 'Ok', 'assessment_type': 'quiz',
         'score': 6, 'max_score': 20, 'assessed_on': TODAY.isoformat()},
    ], 'attendance': [{'student_email': test_user.email, 'subject_code': 'CS401', 'period_start': '2026-09-01',
                       'period_end': '2026-08-01', 'sessions_held': 10, 'sessions_attended': 12}]}
    report = client.post('/api/v1/admin/academic/import', json=payload, headers=admin_auth_headers).json()
    issues = {(r['kind'], r['index']): set(r['issues']) for r in report['rejected']}
    assert issues[('mark', 0)] == {'invalid_score_range'}
    assert issues[('mark', 1)] == {'unknown_student'}
    assert {'unknown_subject', 'invalid_assessment_type', 'invalid_number', 'future_date'} <= issues[('mark', 2)]
    assert issues[('mark', 3)] == {'outdated_record'}
    assert issues[('mark', 5)] == {'duplicate_in_batch'}
    assert {'invalid_period', 'invalid_attendance_counts'} <= issues[('attendance', 0)]
    assert report['applied'] is False
    assert db_session.query(AcademicSubject).count() == 0 and db_session.query(AcademicMark).count() == 0


def test_import_dry_run_then_apply_then_idempotent(client, db_session, test_user, admin_auth_headers):
    payload = {'dry_run': True, 'source_reference': 'export-2026-11', 'subjects': [{'code': 'CS401', 'name': 'DSA'}],
               'marks': [{'student_email': test_user.email.upper(), 'subject_code': 'cs401', 'assessment_name': 'Q1',
                          'assessment_type': 'quiz', 'score': '12.5', 'max_score': 20, 'assessed_on': TODAY.isoformat()}]}
    dry = client.post('/api/v1/admin/academic/import', json=payload, headers=admin_auth_headers).json()
    assert dry['accepted'] == {'subjects': 1, 'marks': 1, 'attendance': 0, 'enrolments': 0} and dry['applied'] is False
    assert db_session.query(AcademicMark).count() == 0
    applied = client.post('/api/v1/admin/academic/import', json={**payload, 'dry_run': False}, headers=admin_auth_headers).json()
    assert applied['applied'] is True
    row = db_session.query(AcademicMark).one()
    assert row.score == Decimal('12.5') and row.source == 'manual_import' and row.source_reference == 'export-2026-11'
    again = client.post('/api/v1/admin/academic/import', json={**payload, 'dry_run': False}, headers=admin_auth_headers).json()
    assert again['unchanged'] == {'subjects': 1, 'marks': 1, 'attendance': 0, 'enrolments': 0}
    conflict = {**payload, 'dry_run': False, 'subjects': []}
    conflict['marks'] = [{**payload['marks'][0], 'score': 13}]
    result = client.post('/api/v1/admin/academic/import', json=conflict, headers=admin_auth_headers).json()
    assert result['rejected'][0]['issues'] == ['conflicts_with_existing_record']
    assert db_session.query(AuditEvent).filter_by(action='academic.imported').count() == 1


def test_import_and_staff_routes_need_roles(client, auth_headers, faculty_headers):
    assert client.post('/api/v1/admin/academic/import', json={}, headers=auth_headers).status_code == 403
    assert client.post('/api/v1/admin/academic/import', json={}, headers=faculty_headers).status_code == 403
    assert client.get('/api/v1/staff/insights/academic', headers=auth_headers).status_code == 403
    assert client.get('/api/v1/staff/insights/academic', headers=faculty_headers).status_code == 200
    assert client.get('/api/v1/admin/audit-events', headers=faculty_headers).status_code == 403


def test_synthetic_records_are_flagged_and_gated(client, db_session, test_user, auth_headers, monkeypatch):
    monkeypatch.delenv('ACADEMIC_SYNTHETIC_DATA', raising=False)
    assert client.post('/api/v1/academic/me/demo-records', headers=auth_headers).status_code == 403
    monkeypatch.setenv('ACADEMIC_SYNTHETIC_DATA', 'enabled')
    assert client.post('/api/v1/academic/me/demo-records', headers=auth_headers).status_code == 409  # no consent
    consent(client, auth_headers)
    response = client.post('/api/v1/academic/me/demo-records', headers=auth_headers)
    assert response.status_code == 200 and response.json()['applied'] is True
    assert client.post('/api/v1/academic/me/demo-records', headers=auth_headers).status_code == 409
    data = client.get('/api/v1/academic/me/summary', headers=auth_headers).json()
    assert data['status'] == 'ready' and len(data['subjects']) == 5
    assert any('SYNTHETIC' in note for note in data['data_notes'])
    assert {p['source'] for p in data['provenance']} == {'synthetic_demo'}
    # Deterministic per student.
    first = academic_service.SyntheticDemoAdapter().fetch(test_user, TODAY)
    assert first == academic_service.SyntheticDemoAdapter().fetch(test_user, TODAY)


def test_academic_data_is_isolated(client, db_session, test_user, second_user, second_auth_headers):
    s = subject(db_session, 'CS401', 'DSA')
    mark(db_session, test_user, s, 'Q1', 8)
    mark(db_session, test_user, s, 'Q2', 9)
    db_session.commit()
    consent(client, second_auth_headers)
    assert client.get('/api/v1/academic/me/summary', headers=second_auth_headers).json()['status'] == 'no_records'


# --------------------------------------------------------------------------- roadmap review, report and PDF

def test_review_date_feedback_and_report_categories(client, auth_headers):
    assert client.put('/api/v1/learning-progress/roadmaps/active/review', json={'review_on': None},
                      headers=auth_headers).status_code == 409
    client.post('/api/v1/learning-progress/roadmaps', headers=auth_headers)
    # The service validates against the UTC date; the local date differs for part of each day (e.g. 00:00-05:30 IST).
    utc_today = datetime.now(timezone.utc).date()
    review = (utc_today + timedelta(days=14)).isoformat()
    bad = client.put('/api/v1/learning-progress/roadmaps/active/review',
                     json={'review_on': (utc_today - timedelta(days=1)).isoformat()}, headers=auth_headers)
    assert bad.status_code == 422
    ok = client.put('/api/v1/learning-progress/roadmaps/active/review',
                    json={'review_on': review, 'student_feedback': 'One hour a day is realistic.'}, headers=auth_headers)
    assert ok.status_code == 200 and ok.json()['review_on'] == review
    report = client.get('/api/v1/reports/me/progress', headers=auth_headers).json()
    assert report['reference']['review_on'] == review and report['reference']['plan_reference'].startswith('TS-')
    for key in ('verified_academic', 'assessment_evidence', 'self_reported', 'recommendations', 'baseline', 'completion'):
        assert key in report
    assert report['verified_academic']['summary']['status'] == 'consent_required'
    assert 'not verified proficiency' in report['self_reported']['note']


def test_pdf_download_is_real_pdf_and_audited(client, db_session, test_user, auth_headers):
    client.post('/api/v1/learning-progress/roadmaps', headers=auth_headers)
    consent(client, auth_headers)
    s = subject(db_session, 'CS401', 'Data Structures and Algorithms – core')
    mark(db_session, test_user, s, 'Q1', 8)
    mark(db_session, test_user, s, 'Q2', 9)
    db_session.commit()
    response = client.get('/api/v1/reports/me/progress.pdf', headers=auth_headers)
    assert response.status_code == 200 and response.headers['content-type'] == 'application/pdf'
    assert response.content.startswith(b'%PDF') and len(response.content) > 2000
    assert 'attachment' in response.headers['content-disposition']
    assert db_session.query(AuditEvent).filter_by(action='report.downloaded', subject_user_id=test_user.id).count() == 1


def test_report_requires_authentication(client):
    assert client.get('/api/v1/reports/me/progress.pdf').status_code == 401


# --------------------------------------------------------------------------- QR share links

def create_link(client, headers, **body):
    client.post('/api/v1/learning-progress/roadmaps', headers=headers)
    response = client.post('/api/v1/learning-progress/share-links', json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def token_of(link):
    return link['url'].split('#t=')[1]


def test_share_link_lifecycle(client, db_session, test_user, auth_headers):
    link = create_link(client, auth_headers, minutes=30, channel='kiosk')
    token = token_of(link)
    assert '/shared/roadmap#t=' in link['url'] and link['qr_svg'].lstrip().startswith('<?xml')
    stored = db_session.query(RoadmapShareLink).one()
    assert stored.token_hash == share_service.digest(token) and token not in stored.token_hash
    shared = client.post('/api/v1/shared/roadmap', json={'token': token})
    assert shared.status_code == 200
    body = shared.json()
    assert body['student_first_name'] == 'Test' and 'email' not in str(body) and str(test_user.id) not in str(body)
    assert client.get('/api/v1/learning-progress/share-links', headers=auth_headers).json()[0]['access_count'] == 1
    pdf = client.post('/api/v1/shared/roadmap/pdf', json={'token': token})
    assert pdf.status_code == 200 and pdf.content.startswith(b'%PDF')
    assert client.delete(f"/api/v1/learning-progress/share-links/{link['id']}", headers=auth_headers).json()['status'] == 'revoked'
    assert client.post('/api/v1/shared/roadmap', json={'token': token}).status_code == 404


def test_share_link_expiry_bounds_and_ownership(client, db_session, auth_headers, second_auth_headers):
    assert client.post('/api/v1/learning-progress/share-links', json={'minutes': 30}, headers=auth_headers).status_code == 409
    link = create_link(client, auth_headers, minutes=5)
    assert client.post('/api/v1/learning-progress/share-links', json={'minutes': 1},
                       headers=auth_headers).status_code == 422
    assert client.delete(f"/api/v1/learning-progress/share-links/{link['id']}",
                         headers=second_auth_headers).status_code == 404
    row = db_session.query(RoadmapShareLink).one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    row.created_at = row.expires_at - timedelta(minutes=5)
    db_session.commit()
    assert client.post('/api/v1/shared/roadmap', json={'token': token_of(link)}).status_code == 404
    assert client.post('/api/v1/shared/roadmap', json={'token': 'x' * 43}).status_code == 404
    assert client.post('/api/v1/shared/roadmap', json={'token': 'short'}).status_code == 404


def test_shared_pdf_withholds_academic_and_skill_data(db_session, test_user):
    from app.services import learning_progress_service, report_service, consent_service
    consent_service.set_consent(db_session, test_user, 'academic_records', True, 'web')
    s = subject(db_session, 'CS401', 'DSA')
    mark(db_session, test_user, s, 'Q1', 8)
    roadmap = learning_progress_service.ensure_active(db_session, test_user.id, create=True)
    report = report_service.build(db_session, test_user.id, roadmap, audience='shared_link')
    assert report['verified_academic']['summary']['status'] == 'withheld'
    assert report['assessment_evidence']['skills'] == [] and report['reference']['student_name'] == 'Test'
    assert report_service.pdf(report).startswith(b'%PDF')


# --------------------------------------------------------------------------- referrals and staff access

def test_referral_flow_and_report_sharing_permissions(client, db_session, test_user, auth_headers, second_auth_headers,
                                                      faculty_headers, department):
    private = client.post('/api/v1/referrals', json={'category': 'academic', 'message': 'I need help planning DSA revision.'},
                          headers=auth_headers).json()
    shared = client.post('/api/v1/referrals', json={'category': 'wellbeing', 'message': 'Feeling overwhelmed with exams.',
                                                    'share_progress_report': True}, headers=auth_headers).json()
    assert 'safety_notice' in shared and '14416' in shared['safety_notice']
    assert client.get('/api/v1/referrals/me', headers=second_auth_headers).json() == []
    assert client.get('/api/v1/staff/referrals', headers=auth_headers).status_code == 403
    queue = client.get('/api/v1/staff/referrals?status=open', headers=faculty_headers).json()
    assert {r['id'] for r in queue} == {private['id'], shared['id']}
    assert client.get(f"/api/v1/staff/referrals/{private['id']}/report", headers=faculty_headers).status_code == 403
    report = client.get(f"/api/v1/staff/referrals/{shared['id']}/report", headers=faculty_headers)
    assert report.status_code == 200 and report.json()['audience'] == 'staff'
    updated = client.patch(f"/api/v1/staff/referrals/{shared['id']}",
                           json={'status': 'closed', 'staff_note': 'Met on Tuesday.', 'assign_to_me': True},
                           headers=faculty_headers).json()
    assert updated['status'] == 'closed' and updated['closed_at'] and updated['assigned_to_me'] is True
    reopened = client.patch(f"/api/v1/staff/referrals/{shared['id']}", json={'status': 'in_review'},
                            headers=faculty_headers).json()
    assert reopened['closed_at'] is None
    mine = client.get('/api/v1/referrals/me', headers=auth_headers).json()
    assert any(r['staff_note'] == 'Met on Tuesday.' for r in mine)
    actions = [e.action for e in db_session.query(AuditEvent).filter_by(subject_user_id=test_user.id)]
    assert 'report.viewed_by_staff' in actions and 'referral.updated' in actions


def test_withdrawn_sharing_consent_blocks_staff_report(client, auth_headers, faculty_headers, department):
    shared = client.post('/api/v1/referrals', json={'category': 'career', 'message': 'Please review my career plan.',
                                                    'share_progress_report': True}, headers=auth_headers).json()
    consent(client, auth_headers, 'share_with_mentor', False)
    assert client.get(f"/api/v1/staff/referrals/{shared['id']}/report", headers=faculty_headers).status_code == 403


def test_admin_overview_excludes_conversations_and_is_audited(client, db_session, test_user, admin_auth_headers):
    conversation = Conversation(user_id=test_user.id, title='Private question')
    db_session.add(conversation)
    db_session.flush()
    db_session.add(Message(conversation_id=conversation.id, role='user', content='secret worry', citations=[], student_context={}))
    db_session.commit()
    response = client.get(f'/api/v1/admin/students/{test_user.id}/overview', headers=admin_auth_headers)
    assert response.status_code == 200 and 'secret worry' not in response.text and 'Private question' not in response.text
    events = client.get('/api/v1/admin/audit-events?action=student.', headers=admin_auth_headers).json()
    assert events[0]['action'] == 'student.overview_viewed' and events[0]['subject_user_id'] == str(test_user.id)


# --------------------------------------------------------------------------- Mentor integration and headers

def test_mentor_context_includes_academic_records_only_with_consent(db_session, test_user):
    from app.services import consent_service
    s = subject(db_session, 'CS401', 'DSA')
    mark(db_session, test_user, s, 'Q1', 8)
    mark(db_session, test_user, s, 'Q2', 9)
    facts, _ = mentor_context.build(db_session, test_user.id, 'full')
    assert 'not allowed' in facts['academic_records']
    consent_service.set_consent(db_session, test_user, 'academic_records', True, 'web')
    facts, stored = mentor_context.build(db_session, test_user.id, 'full')
    assert 'DSA (CS401): 42.5%' in facts['academic_records']['Subjects'][0]
    assert stored['academic_records'] == 'included'


def test_mentor_reply_language_instruction():
    from app.services.mentor_intent import classify

    class Settings:
        max_context = 8000
    question = 'What is recursion?'
    english = mentor_service.build_messages(question, classify(question), None, [], [], Settings())
    hindi = mentor_service.build_messages(question, classify(question), None, [], [], Settings(), language='hi')
    assert 'RESPONSE LANGUAGE' not in english[-1]['content'] and 'Hindi' in hindi[-1]['content']


def test_mentor_rejects_unknown_language(client, auth_headers):
    conversation = client.post('/api/v1/mentor/conversations', json={'title': 'x'}, headers=auth_headers).json()
    response = client.post(f"/api/v1/mentor/conversations/{conversation['id']}/messages",
                           json={'content': 'hi', 'language': 'fr'}, headers=auth_headers)
    assert response.status_code == 422


def test_security_headers(client):
    response = client.get('/health')
    assert response.headers['x-content-type-options'] == 'nosniff'
    assert response.headers['x-frame-options'] == 'DENY'
    assert response.headers['referrer-policy'] == 'no-referrer'
    api = client.get('/api/v1/users/me')
    assert api.headers['cache-control'] == 'no-store'
