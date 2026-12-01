"""Execution tests use rollback fixtures or a disposable PostgreSQL schema."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Event
from time import monotonic, sleep
from uuid import uuid4, UUID

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models import intelligence as m
from app.models.role import Role
from app.models.user import User
from app.schemas import intelligence as s
from app.services import assessment_service as service
from tests.conftest import test_engine

BASE = '/api/v1'
ATTEMPTS = BASE + '/users/me/assessment-attempts'


def make_assessment(db):
    skills = [m.Skill(name=f'Skill {i}', slug=f'skill-{uuid4().hex}', category='test') for i in range(3)]
    assessment = m.Assessment(title='Execution test', category='test', difficulty='beginner')
    db.add_all([*skills, assessment])
    db.flush()
    questions = []
    for index, skill in enumerate(skills):
        for number in range(1 if index == 2 else 3):
            choice = number == 0
            questions.append(m.AssessmentQuestion(
                assessment_id=assessment.id, skill_id=skill.id, question_text=f'Question {index}/{number}',
                question_type='single_choice' if choice else 'true_false',
                options=['A', 'B'] if choice else None, correct_answer='A' if choice else True,
                points=2 if choice else 1, explanation='PRIVATE EXPLANATION',
            ))
    db.add_all(questions)
    db.commit()
    return assessment, questions, skills


@pytest.fixture
def assessment(db_session):
    return make_assessment(db_session)


def start(client, headers, assessment):
    response = client.post(f'{BASE}/assessments/{assessment[0].id}/attempts', headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def answers(assessment):
    return {'answers': [{'question_id': str(q.id), 'submitted_answer': q.correct_answer} for q in assessment[1]]}


def test_draft_roundtrip_conflict_and_submission(client, auth_headers, second_auth_headers, assessment, db_session):
    attempt = start(client, auth_headers, assessment)
    path = f"{ATTEMPTS}/{attempt['id']}"
    boolean = next(q for q in assessment[1] if q.question_type == 'true_false')
    payload = {'revision': 0, 'answers': [{'question_id': str(boolean.id), 'submitted_answer': False}]}
    assert client.put(path + '/draft', headers=second_auth_headers, json=payload).status_code == 404
    saved = client.put(path + '/draft', headers=auth_headers, json=payload)
    assert saved.status_code == 200, saved.text
    assert saved.json()['draft_revision'] == 1
    restored = client.get(path, headers=auth_headers).json()
    assert restored['draft_answers'] == payload['answers']
    assert restored['responses'] == [] and restored['score'] == 0
    assert db_session.query(m.StudentSkillEvidence).count() == 0
    assert client.put(path + '/draft', headers=auth_headers, json=payload).status_code == 409
    assert client.post(path + '/submit', headers=auth_headers, json=answers(assessment)).status_code == 200
    assert db_session.query(m.AssessmentDraft).count() == 0
    assert client.put(path + '/draft', headers=auth_headers, json={**payload, 'revision': 1}).status_code == 409


@pytest.mark.parametrize('kind', ['duplicate', 'unknown', 'wrong_type', 'invalid_option'])
def test_invalid_draft_is_atomic(client, auth_headers, assessment, kind):
    attempt = start(client, auth_headers, assessment)
    path = f"{ATTEMPTS}/{attempt['id']}/draft"
    payload = {'revision': 0, 'answers': answers(assessment)['answers'][:1]}
    assert client.put(path, headers=auth_headers, json=payload).status_code == 200
    payload['revision'] = 1
    if kind == 'duplicate':
        payload['answers'] *= 2
    elif kind == 'unknown':
        payload['answers'][0]['question_id'] = str(uuid4())
    elif kind == 'wrong_type':
        payload['answers'][0]['submitted_answer'] = 1
    else:
        payload['answers'][0]['submitted_answer'] = 'not a valid option'
    assert client.put(path, headers=auth_headers, json=payload).status_code == 422
    restored = client.get(path.removesuffix('/draft'), headers=auth_headers).json()
    assert restored['draft_revision'] == 1
    assert restored['draft_answers'] == answers(assessment)['answers'][:1]


def test_empty_draft_clears_saved_answers(client, auth_headers, assessment):
    attempt = start(client, auth_headers, assessment)
    path = f"{ATTEMPTS}/{attempt['id']}/draft"
    assert client.put(path, headers=auth_headers, json={'revision': 0, **answers(assessment)}).status_code == 200
    cleared = client.put(path, headers=auth_headers, json={'revision': 1, 'answers': []})
    assert cleared.status_code == 200
    assert cleared.json()['draft_answers'] == [] and cleared.json()['draft_revision'] == 2


def test_lifecycle(client, auth_headers, assessment, db_session):
    attempt = start(client, auth_headers, assessment)
    path = f"{ATTEMPTS}/{attempt['id']}"
    assert attempt['status'] == 'in_progress' and attempt['score'] == 0
    assert attempt['max_score'] == 10 and len(attempt['questions']) == 7
    assert attempt['responses'] == []
    for response in [attempt, client.get(path, headers=auth_headers).json()]:
        assert 'correct_answer' not in str(response) and 'explanation' not in str(response)
    assert client.get(path + '/result', headers=auth_headers).status_code == 409
    payload = answers(assessment)
    # One skill perfect, one entirely incorrect, third insufficient.
    for item in payload['answers'][3:6]:
        item['submitted_answer'] = 'B' if type(item['submitted_answer']) is str else False
    response = client.post(path + '/submit', headers=auth_headers, json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    assert (result['score'], result['max_score'], result['status']) == (6, 10, 'completed')
    assert sum(r['awarded_points'] for r in result['responses']) == 6
    assert sum(r['is_correct'] for r in result['responses']) == 4
    assert {e['skill_id']: e['measured_level'] for e in result['evidence']} == {
        str(assessment[2][0].id): 1, str(assessment[2][1].id): 0,
    }
    for evidence in result['evidence']:
        assert evidence['assessment_attempt_id'] == attempt['id']
        assert evidence['user_id'] == attempt['user_id']
        assert evidence['evidence_source'] == 'assessment'
        assert datetime.fromisoformat(evidence['recorded_at']) == datetime.fromisoformat(result['completed_at'])
    retrieved = client.get(path + '/result', headers=auth_headers)
    assert s.AttemptResult.model_validate(retrieved.json()) == s.AttemptResult.model_validate(result)
    assert client.post(path + '/submit', headers=auth_headers, json=payload).status_code == 409
    assert db_session.query(m.AssessmentResponse).count() == 7
    # Retakes append evidence, preserving previous provenance.
    other = start(client, auth_headers, assessment)
    assert client.post(f"{ATTEMPTS}/{other['id']}/submit", headers=auth_headers, json=answers(assessment)).status_code == 200
    assert db_session.query(m.StudentSkillEvidence).count() == 4


def test_inactive_empty_missing(client, auth_headers, assessment, db_session):
    assessment[0].is_active = False
    db_session.commit()
    for identifier in [assessment[0].id, uuid4()]:
        assert client.post(f'{BASE}/assessments/{identifier}/attempts', headers=auth_headers).status_code == 404
    empty = m.Assessment(title='Empty', category='test', difficulty='beginner')
    db_session.add(empty)
    db_session.commit()
    assert client.post(f'{BASE}/assessments/{empty.id}/attempts', headers=auth_headers).status_code == 409
    assert db_session.query(m.AssessmentAttempt).count() == 0


@pytest.mark.parametrize('change', ['unknown', 'foreign', 'duplicate', 'missing', 'empty', 'numeric', 'string_boolean', 'invalid_option', 'whitespace', 'score', 'points', 'correctness', 'level'])
def test_invalid_submission(client, auth_headers, assessment, db_session, change):
    attempt = start(client, auth_headers, assessment)
    payload = answers(assessment)
    if change == 'unknown':
        payload['answers'][0]['question_id'] = str(uuid4())
    elif change == 'foreign':
        payload['answers'][0]['question_id'] = str(make_assessment(db_session)[1][0].id)
    elif change == 'duplicate':
        payload['answers'].append(payload['answers'][0])
    elif change == 'missing':
        payload['answers'].pop()
    elif change == 'empty':
        payload['answers'] = []
    elif change in ('numeric', 'string_boolean'):
        payload['answers'][1]['submitted_answer'] = 1 if change == 'numeric' else 'true'
    elif change in ('invalid_option', 'whitespace'):
        payload['answers'][0]['submitted_answer'] = 'C' if change == 'invalid_option' else ' A '
    elif change == 'score':
        payload['score'] = 100
    else:
        payload['answers'][0][{'points': 'awarded_points', 'correctness': 'is_correct', 'level': 'measured_level'}[change]] = 1
    response = client.post(f"{ATTEMPTS}/{attempt['id']}/submit", headers=auth_headers, json=payload)
    assert response.status_code == 422, response.text
    assert db_session.query(m.AssessmentResponse).count() == 0
    assert db_session.query(m.StudentSkillEvidence).count() == 0
    assert db_session.get(m.AssessmentAttempt, UUID(attempt['id'])).status == 'in_progress'


def test_access(client, auth_headers, second_auth_headers, admin_auth_headers, assessment):
    attempt = start(client, auth_headers, assessment)
    path = f"{ATTEMPTS}/{attempt['id']}"
    for headers, status in [({}, 401), (admin_auth_headers, 403), (second_auth_headers, 404)]:
        assert client.get(path, headers=headers).status_code == status
        assert client.get(path + '/result', headers=headers).status_code == status
        assert client.post(path + '/submit', headers=headers, json=answers(assessment)).status_code == status
    for headers, status in [({}, 401), (admin_auth_headers, 403)]:
        assert client.post(f'{BASE}/assessments/{assessment[0].id}/attempts', headers=headers).status_code == status


def test_retired_assessment_can_finish(client, auth_headers, admin_auth_headers, assessment, db_session):
    attempt = start(client, auth_headers, assessment)
    assessment[0].is_active = False
    db_session.commit()
    q = assessment[1][0]
    assert client.delete(f'{BASE}/admin/assessments/{assessment[0].id}/questions/{q.id}', headers=admin_auth_headers).status_code == 409
    assert client.post(f"{ATTEMPTS}/{attempt['id']}/submit", headers=auth_headers, json=answers(assessment)).status_code == 200


@pytest.mark.parametrize('count,score,maximum,expected', [(2,2,2,None), (3,0,0,None), (3,0,10,0), (3,3,10,0), (3,4,10,1), (3,7,10,1), (3,8,10,2), (3,10,10,2)])
def test_evidence_boundaries(count, score, maximum, expected):
    assert service.evidence_level(count, score, maximum) == expected


def test_unsupported_type(client, auth_headers, assessment, db_session, monkeypatch):
    attempt = start(client, auth_headers, assessment)
    payload = answers(assessment)
    # Database constraints prevent persisting this type. Exercise the runtime guard
    # with detached content as defense against future types being added to storage.
    questions = assessment[1]
    for q in questions:
        db_session.expunge(q)
    questions[0].question_type = 'essay'
    monkeypatch.setattr(service, 'questions_for', lambda *_: questions)
    assert client.post(f'{BASE}/assessments/{assessment[0].id}/attempts', headers=auth_headers).status_code == 409
    assert client.post(f"{ATTEMPTS}/{attempt['id']}/submit", headers=auth_headers, json=payload).status_code == 409
    assert db_session.query(m.AssessmentResponse).count() == 0


@pytest.mark.parametrize('failure_stage', ['evidence', 'commit'])
def test_atomic_rollback(client, auth_headers, assessment, db_session, monkeypatch, failure_stage):
    attempt = start(client, auth_headers, assessment)
    path = f"{ATTEMPTS}/{attempt['id']}"
    def fail(*_):
        raise RuntimeError('Injected storage failure')
    with monkeypatch.context() as patch:
        if failure_stage == 'evidence':
            original = db_session.add
            def add(record, *args, **kwargs):
                if isinstance(record, m.StudentSkillEvidence):
                    db_session.flush()  # Responses and completed attempt reached PostgreSQL.
                    fail()
                return original(record, *args, **kwargs)
            patch.setattr(db_session, 'add', add)
        else:
            patch.setattr(db_session, 'commit', fail)
        with pytest.raises(RuntimeError, match='Injected storage failure'):
            client.post(path + '/submit', headers=auth_headers, json=answers(assessment))
    assert db_session.query(m.AssessmentResponse).count() == 0
    assert db_session.query(m.StudentSkillEvidence).count() == 0
    stored = db_session.get(m.AssessmentAttempt, UUID(attempt['id']))
    assert stored.status == 'in_progress' and stored.completed_at is None and stored.score == 0
    assert client.post(path + '/submit', headers=auth_headers, json=answers(assessment)).status_code == 200


def test_concurrent_submission():
    # Real independent transactions cannot see the rollback-only fixture records.
    # Isolate all committed test fixtures in a unique schema and remove it afterward.
    assert test_engine.url.database in ('trialshopy_dev_db', 'trialshopy_test_db')
    assert test_engine.url.host in ('localhost', '127.0.0.1')
    schema = 'execution_test_' + uuid4().hex
    with test_engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_engine(test_engine.url.update_query_dict({'options': f'-csearch_path={schema}'}))
    release, ready = Event(), Event()
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            role = Role(name='student')
            db.add(role)
            db.flush()
            user = User(full_name='Concurrency fixture', email='concurrency@example.test', role_id=role.id)
            db.add(user)
            db.commit()
            data = make_assessment(db)
            user_id = user.id
            payload = s.AttemptSubmit.model_validate(answers(data))
            attempt_id = service.start(db, data[0].id, user_id).id

        def worker(first):
            with Session(engine) as db:
                if first:
                    def pause(_):
                        ready.set()
                        assert release.wait(10), 'Timed out waiting to release first submit'
                    event.listen(db, 'before_commit', pause)
                try:
                    return service.submit(db, attempt_id, user_id, payload).score
                except HTTPException as error:
                    return error.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(worker, True)
            try:
                assert ready.wait(10)
                second = pool.submit(worker, False)
                deadline = monotonic() + 5
                blocked = False
                while monotonic() < deadline:
                    with engine.connect() as connection:
                        blocked = connection.execute(text(
                            "SELECT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname = current_database() "
                            "AND wait_event_type = 'Lock' AND query LIKE '%assessment_attempts%FOR UPDATE%')"
                        )).scalar()
                    if blocked:
                        break
                    sleep(0.02)
                assert blocked, 'Second transaction never waited on the attempt row lock'
            finally:
                release.set()
            assert first.result(timeout=10) == 10
            assert second.result(timeout=10) == 409
        with Session(engine) as db:
            assert db.query(m.AssessmentResponse).count() == 7
            assert db.query(m.StudentSkillEvidence).count() == 2
            assert db.get(m.AssessmentAttempt, attempt_id).status == 'completed'
    finally:
        release.set()
        engine.dispose()
        with test_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
