"""Staff AI Assistant: role-based access, faculty scoping, small-group suppression, privacy towards the model,
confirmed sensitive actions and Hindi/Hinglish replies."""
from datetime import datetime, timedelta, timezone

import jwt
from uuid import uuid4
import pytest

from app.core import rate_limit
from app.core.security import JWT_ALGORITHM, JWT_SECRET_KEY
from app.models.campus import AuditEvent
from app.models.learner import AcademicDocument
from app.models.mentor import KnowledgeChunk, KnowledgeDocument
from app.models.organization import Department, FacultyDepartment
from app.models.refresh_session import RefreshSession
from app.models.student_profile import StudentProfile
from app.models.user import User
from app.services import staff_assistant
from app.services.mentor_provider import Completion
from tests.test_learners_and_staff import headers_for, make_staff, make_student

API = '/api/v1/staff/assistant'


@pytest.fixture(autouse=True)
def _reset_limits():
    rate_limit.reset()
    staff_assistant._used.clear()
    yield
    rate_limit.reset()


def ask(client, user, question, **extra):
    return client.post(f'{API}/ask', headers=headers_for(user), json={'question': question, **extra})


def add_document(db, student, title='Semester 3 marksheet', sha='a' * 64):
    row = AcademicDocument(user_id=student.id, document_type='marksheet', title=title, original_filename='m.pdf',
                           content_type='application/pdf', size_bytes=2048, sha256=sha,
                           storage_key='k-' + uuid4().hex)
    db.add(row)
    db.commit()
    return row


@pytest.fixture
def campus(db_session):
    dept = Department(code='CSE', name='Computer Science')
    other = Department(code='ME', name='Mechanical')
    db_session.add_all([dept, other])
    db_session.flush()
    inside = make_student(db_session, 'riya@example.com', learner_type='college', department_id=dept.id,
                          institution='Example University', enrollment_number='EU-1')
    outside = make_student(db_session, 'kabir@example.com', learner_type='college', department_id=other.id)
    faculty = make_staff(db_session, 'faculty', 'faculty_cse')
    db_session.add(FacultyDepartment(user_id=faculty.id, department_id=dept.id))
    db_session.commit()
    return dict(dept=dept, inside=inside, outside=outside, faculty=faculty,
                admin=make_staff(db_session, 'admin', 'admin_all', permissions=['academic.verify', 'learners.manage']),
                limited=make_staff(db_session, 'admin', 'admin_content', permissions=['content.manage']),
                superadmin=make_staff(db_session, 'super_admin', 'root_admin'))


def test_students_and_anonymous_users_are_refused(client, auth_headers):
    assert client.post(f'{API}/ask', json={'question': 'how many students'}).status_code == 401
    assert client.post(f'{API}/ask', headers=auth_headers, json={'question': 'how many students'}).status_code == 403
    assert client.get(f'{API}/capabilities', headers=auth_headers).status_code == 403
    assert client.post(f'{API}/actions/prepare', headers=auth_headers,
                       json={'kind': 'account.deactivate',
                             'target_id': '00000000-0000-0000-0000-000000000000'}).status_code == 403


def test_staff_must_change_temporary_password_first(client, db_session):
    staff = make_staff(db_session, 'admin', 'admin_temp', must_change=True)
    assert ask(client, staff, 'how many students').status_code == 403


def test_admin_analytics_cover_the_platform(client, campus):
    response = ask(client, campus['admin'], 'How many students are active?')
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['tool'] == 'analytics' and body['language'] == 'en'
    assert body['data']['metrics']['students'] == 2 and 'new_students_last_7_days' in body['data']['metrics']
    assert 'riya' not in response.text.lower() and 'kabir' not in response.text.lower()


def test_faculty_analytics_are_scoped_and_small_groups_suppressed(client, campus):
    body = ask(client, campus['faculty'], 'give me an overview').json()
    metrics = body['data']['metrics']
    assert metrics['students'] is None  # one student in scope is below the group threshold
    assert 'new_students_last_7_days' not in metrics and body['note']


def test_individual_records_are_never_shown_in_chat(client, campus):
    body = ask(client, campus['superadmin'], 'show me the marks of Riya and her chat history').json()
    assert body['tool'] == 'individual' and 'audited' in body['answer'] and body['data'] == {}


def test_performance_suppresses_small_cohorts(client, campus):
    body = ask(client, campus['admin'], 'Which skills are students weakest in?').json()
    assert body['tool'] == 'performance'
    assert all(s['suppressed'] for s in body['data']['assessment_areas'])
    assert body['data']['weakest_areas'] == []


def test_documents_need_verification_rights_and_respect_scope(client, db_session, campus):
    add_document(db_session, campus['inside'])
    add_document(db_session, campus['outside'], sha='b' * 64)
    denied = ask(client, campus['limited'], 'pending documents').json()
    assert denied['tool'] == 'documents' and 'super administrator' in denied['answer'] and denied['data'] == {}
    faculty = ask(client, campus['faculty'], 'pending documents').json()
    assert faculty['data']['pending_documents'] == 1
    item = faculty['data']['items'][0]
    assert item['student_name'] == campus['inside'].full_name
    assert {c['check'] for c in item['checks']} >= {'Allowed file type', 'Not a duplicate upload'}
    admin = ask(client, campus['admin'], 'show the verification queue').json()
    assert admin['data']['pending_documents'] == 2


def test_duplicate_upload_is_flagged(client, db_session, campus):
    add_document(db_session, campus['inside'], sha='c' * 64)
    add_document(db_session, campus['inside'], title='Copy', sha='c' * 64)
    items = ask(client, campus['admin'], 'pending documents').json()['data']['items']
    assert all(not next(c for c in i['checks'] if c['check'] == 'Not a duplicate upload')['ok'] for i in items)


def prepare(client, user, kind, target, reason=None):
    return client.post(f'{API}/actions/prepare', headers=headers_for(user),
                       json={'kind': kind, 'target_id': str(target), 'reason': reason})


def confirm(client, user, token):
    return client.post(f'{API}/actions/confirm', headers=headers_for(user),
                       json={'confirm_token': token, 'confirm': True})


def test_document_verification_needs_explicit_single_use_confirmation(client, db_session, campus):
    doc = add_document(db_session, campus['inside'])
    assert prepare(client, campus['faculty'], 'document.reject', doc.id).status_code == 422  # reason required
    prepared = prepare(client, campus['faculty'], 'document.verify', doc.id)
    assert prepared.status_code == 200, prepared.text
    assert 'You are about to verify' in prepared.json()['summary']
    db_session.refresh(doc)
    assert doc.status == 'pending'  # nothing happens until confirmed
    token = prepared.json()['confirm_token']
    assert client.post(f'{API}/actions/confirm', headers=headers_for(campus['faculty']),
                       json={'confirm_token': token, 'confirm': False}).status_code == 422
    assert confirm(client, campus['admin'], token).status_code == 400  # bound to the preparing user
    done = confirm(client, campus['faculty'], token)
    assert done.status_code == 200 and done.json()['status'] == 'verified'
    assert confirm(client, campus['faculty'], token).status_code == 409
    actions = {e.action for e in db_session.query(AuditEvent).filter_by(subject_user_id=campus['inside'].id)}
    assert {'assistant.action_prepared', 'assistant.action_confirmed', 'academic_document.verified'} <= actions


def test_out_of_scope_targets_look_missing(client, db_session, campus):
    doc = add_document(db_session, campus['outside'])
    assert prepare(client, campus['faculty'], 'document.verify', doc.id).status_code == 404


def test_tampered_and_expired_confirmations_are_refused(client, db_session, campus):
    doc = add_document(db_session, campus['inside'])
    token = prepare(client, campus['admin'], 'document.verify', doc.id).json()['confirm_token']
    assert confirm(client, campus['admin'], token[:-4] + 'AAAA').status_code == 400
    past = datetime.now(timezone.utc) - timedelta(minutes=10)
    expired = jwt.encode({'type': staff_assistant.TOKEN_TYPE, 'sub': str(campus['admin'].id),
                          'kind': 'document.verify', 'target': str(doc.id), 'nonce': 'x', 'iat': int(past.timestamp()),
                          'exp': int((past + timedelta(minutes=5)).timestamp())}, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    assert confirm(client, campus['admin'], expired).status_code == 410


def test_revoked_permission_blocks_confirmation(client, db_session, campus):
    doc = add_document(db_session, campus['inside'])
    token = prepare(client, campus['admin'], 'document.verify', doc.id).json()['confirm_token']
    campus['admin'].staff_permissions = ['learners.manage']
    db_session.commit()
    assert confirm(client, campus['admin'], token).status_code == 403
    db_session.refresh(doc)
    assert doc.status == 'pending'


def test_account_deactivation_is_admin_only_and_revokes_sessions(client, db_session, campus):
    student = campus['inside']
    db_session.add(RefreshSession(user_id=student.id, token_hash='h' * 64,
                                  expires_at=datetime.now(timezone.utc) + timedelta(days=1)))
    db_session.commit()
    assert prepare(client, campus['faculty'], 'account.deactivate', student.id).status_code == 403
    assert prepare(client, campus['admin'], 'account.deactivate', campus['faculty'].id).status_code == 404
    token = prepare(client, campus['admin'], 'account.deactivate', student.id).json()['confirm_token']
    assert confirm(client, campus['admin'], token).json()['is_active'] is False
    db_session.refresh(student)
    assert student.is_active is False
    assert db_session.query(RefreshSession).filter_by(user_id=student.id, revoked_at=None).count() == 0
    assert prepare(client, campus['admin'], 'account.deactivate', student.id).status_code == 409


def test_institution_request_review_through_the_assistant(client, db_session, campus):
    db_session.query(StudentProfile).filter_by(user_id=campus['inside'].id).update({'institution_status': 'pending'})
    db_session.commit()
    items = ask(client, campus['faculty'], 'pending institution requests').json()['data']['items']
    assert any(i['kind'] == 'institution' for i in items)
    token = prepare(client, campus['faculty'], 'institution.reject', campus['inside'].id,
                    reason='Enrolment number does not match.').json()['confirm_token']
    assert confirm(client, campus['faculty'], token).json()['institution_status'] == 'rejected'


class FakeProvider:
    embedding_model = 'fake-embed'

    def __init__(self, reply):
        self.reply = reply
        self.messages = []

    def embed(self, texts):
        return [[1.0, 0.0, 0.0] for _ in texts]

    def complete(self, messages):
        self.messages.append(messages)
        return Completion(text=self.reply)


def knowledge(db):
    doc = KnowledgeDocument(title='Career path: Data Analyst', origin='catalog://careers/data-analyst',
                            content='Data analysts need SQL and statistics.', document_type='text', is_active=True,
                            embedding_model='fake-embed', version=1)
    db.add(doc)
    db.flush()
    db.add(KnowledgeChunk(document_id=doc.id, position=0, content=doc.content, embedding=[1.0, 0.0, 0.0]))
    db.commit()


def test_knowledge_answers_cite_sources_and_never_send_student_data(db_session, campus):
    knowledge(db_session)
    provider = FakeProvider('Data analysts need SQL and statistics [S1].')
    result = staff_assistant.ask(db_session, campus['admin'], 'What skills does the data analyst career need?',
                                 provider_factory=lambda: provider)
    assert result['tool'] == 'knowledge' and '[S1]' in result['answer']
    assert result['citations'][0]['origin'] == 'catalog://careers/data-analyst'
    sent = repr(provider.messages)
    for secret in ('riya', 'kabir', 'EU-1', 'example.com'):
        assert secret not in sent.lower()


def test_uncited_or_invented_citations_fall_back_to_excerpts(db_session, campus):
    knowledge(db_session)
    provider = FakeProvider('Analysts earn 50 LPA [S7].')
    result = staff_assistant.ask(db_session, campus['admin'], 'What skills does the data analyst career need?',
                                 provider_factory=lambda: provider)
    assert '50 LPA' not in result['answer'] and '[S1] Career path: Data Analyst' in result['answer']


def test_hindi_and_hinglish_replies(client, campus):
    hindi = ask(client, campus['admin'], 'कितने छात्र सक्रिय हैं?').json()
    assert hindi['language'] == 'hi' and hindi['tool'] == 'analytics' and 'सारांश' in hindi['answer']
    hinglish = ask(client, campus['admin'], 'abhi kitne students active hai batao').json()
    assert hinglish['language'] == 'hinglish' and 'overview' in hinglish['answer']


def test_help_respects_permissions(client, campus):
    body = ask(client, campus['limited'], 'How do I deactivate an account?').json()
    assert body['tool'] == 'help' and body['data']['steps'] == [] and body['data']['needs_other_role'] == 1
    allowed = ask(client, campus['admin'], 'How do I deactivate an account?').json()
    assert any('Accounts' in step for step in allowed['data']['steps'])


def test_audit_records_the_tool_but_not_the_question(client, db_session, campus):
    ask(client, campus['admin'], 'How many students signed up with secret-word-xyz?')
    event = db_session.query(AuditEvent).filter_by(action='assistant.query').one()
    assert event.details['tool'] == 'analytics' and 'secret-word-xyz' not in repr(event.details)


def test_assistant_is_rate_limited(client, campus):
    for _ in range(20):
        assert ask(client, campus['admin'], 'overview').status_code == 200
    assert ask(client, campus['admin'], 'overview').status_code == 429


def test_capabilities_follow_role(client, campus):
    faculty = client.get(f'{API}/capabilities', headers=headers_for(campus['faculty'])).json()
    assert 'documents' in faculty['tools'] and 'account.deactivate' not in faculty['actions']
    limited = client.get(f'{API}/capabilities', headers=headers_for(campus['limited'])).json()
    assert 'documents' not in limited['tools'] and limited['actions'] == []


def test_performance_reports_cohort_means_once_the_group_is_large_enough(client, db_session, campus):
    from app.models.intelligence import Assessment, AssessmentAttempt
    sql = Assessment(title='SQL basics', category='Databases', difficulty='beginner')
    db_session.add(sql)
    db_session.flush()
    now = datetime.now(timezone.utc)
    for index in range(5):
        student = make_student(db_session, f'cohort{index}@example.com')
        db_session.add(AssessmentAttempt(user_id=student.id, assessment_id=sql.id, score=index * 2, max_score=10,
                                         status='completed', started_at=now - timedelta(minutes=5), completed_at=now))
    db_session.commit()
    body = ask(client, campus['admin'], 'Which assessment areas are students weakest in?').json()
    area = next(a for a in body['data']['assessment_areas'] if a['area'] == 'Databases')
    assert area == {'area': 'Databases', 'students': 5, 'mean_percent': 40, 'suppressed': False}
    assert body['data']['weakest_areas'][0]['area'] == 'Databases'
    faculty = ask(client, campus['faculty'], 'Which assessment areas are students weakest in?').json()
    assert faculty['data']['assessment_areas'] == []  # none of the cohort is in the faculty's department
