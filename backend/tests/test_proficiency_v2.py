from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4
from decimal import Decimal
import pytest
from app.services.proficiency_service import calculate, collapse_retakes
from app.services.assessment_service import evidence_level
from app.models import intelligence as m
from app.models.student_profile import StudentProfile
from app.models.skill_practice import SkillPracticeEvidence
from app.services.career_recommendation_service import recommend
from tests.test_career_recommendations import role
from tests.test_learners_and_staff import make_staff, headers_for, staff_login
from tests.test_platform_hardening import department, assign, place

NOW = datetime(2026, 11, 23, 12, tzinfo=timezone.utc)


def sample(difficulty='intermediate', score=80, count=5, days=0, assessment=None):
    return dict(id=uuid4(), assessment_id=assessment or uuid4(), at=NOW - timedelta(days=days),
                difficulty=difficulty, score=score, maximum=100, count=count)


def practical(source='project', difficulty='advanced', status='approved', days=0, passed=7, total=10):
    return SimpleNamespace(id=uuid4(), source=source, difficulty=difficulty, status=status,
                           reviewer_id=uuid4(), user_id=uuid4(), reviewed_at=NOW - timedelta(days=days),
                           tests_passed=passed, tests_total=total)


@pytest.mark.parametrize('difficulty,count,score,expected', [
    ('beginner', 2, 100, None), ('beginner', 3, 39, 0), ('beginner', 3, 40, 1),
    ('beginner', 3, 100, 1), ('beginner', 4, 100, 1), ('beginner', 5, 79, 1), ('beginner', 5, 80, 2),
    ('intermediate', 3, 39, 0), ('intermediate', 3, 40, 1), ('intermediate', 4, 100, 1),
    ('intermediate', 5, 69, 1), ('intermediate', 5, 70, 2), ('intermediate', 5, 79, 2),
    ('intermediate', 5, 80, 2), ('advanced', 3, 100, None), ('advanced', 3, 39, 0),
])
def test_foundational_thresholds(difficulty, count, score, expected):
    assert calculate([sample(difficulty, score, count)], [], now=NOW)[0] == expected


@pytest.mark.parametrize('intermediate,advanced,expected', [(79, 100, 2), (80, 59, 2), (80, 60, 3), (80, 80, 3)])
def test_proficient_requires_both(intermediate, advanced, expected):
    assert calculate([sample(score=intermediate), sample('advanced', advanced)], [], now=NOW)[0] == expected


@pytest.mark.parametrize('passed,status,expected', [(6, 'approved', 2), (7, 'approved', 3), (10, 'pending', 2), (10, 'rejected', 2)])
def test_coding_success_and_explicit_approval(passed, status, expected):
    assert calculate([sample()], [practical('coding', passed=passed, status=status)], now=NOW)[0] == expected


@pytest.mark.parametrize('days,status,advanced,expected', [(13, 'approved', 80, 3), (14, 'approved', 79, 3),
                                                         (14, 'pending', 80, 3), (14, 'approved', 80, 4)])
def test_advanced_requires_project_and_spacing(days, status, advanced, expected):
    assert calculate([sample(days=days), sample('advanced', advanced)], [practical(status=status)], now=NOW)[0] == expected


@pytest.mark.parametrize('span,attempts,projects,signoff,expected', [(59, 3, 2, True, 4), (60, 2, 2, True, 4),
    (60, 3, 1, True, 4), (60, 3, 2, False, 4), (60, 3, 2, True, 5)])
def test_expert_never_automatic(span, attempts, projects, signoff, expected):
    samples = [sample(days=61)] + [sample('advanced', days=d) for d in [span, 30, 0][:attempts]]
    work = [practical() for _ in range(projects)] + ([practical('expert_signoff')] if signoff else [])
    assert calculate(samples, work, now=NOW)[0] == expected


@pytest.mark.parametrize('days,expected', [(180, 2), (181, None), (-1, None)])
def test_freshness(days, expected):
    assert calculate([sample(days=days)], [], now=NOW)[0] == expected


def test_expired_project_and_self_review_do_not_qualify():
    samples = [sample(days=14), sample('advanced')]
    work = practical(days=181)
    assert calculate(samples, [work], now=NOW)[0] == 3
    work = practical()
    work.reviewer_id = work.user_id
    assert calculate(samples, [work], now=NOW)[0] == 3


def test_retakes_and_newer_same_difficulty_supersede():
    aid = uuid4()
    first, retake, next_day = sample(assessment=aid, days=1), sample(assessment=aid, days=.1), sample(assessment=aid)
    assert len(collapse_retakes([first, retake, next_day])) == 2
    assert collapse_retakes([first, retake])[0]['id'] == retake['id']
    assert calculate([sample(days=2), sample(score=39)], [], now=NOW)[0] == 0
    assert calculate([sample(days=2), sample('beginner', score=39)], [], now=NOW)[0] == 2


def test_historical_rubric_is_still_reproducible():
    assert evidence_level(3, 80, 100, version=1) == 2
    assert evidence_level(3, 80, 100, version=2) == 1
    assert evidence_level(5, 70, 100, version=2, difficulty='intermediate') == 2


def test_primary_secondary_and_field_components(db_session, test_user):
    skill = m.Skill(name='Programming', slug='programming', category='Computer Science')
    db_session.add(skill); db_session.flush()
    primary = role(db_session, 'primary', [skill])
    secondary = role(db_session, 'secondary', [skill])
    other = role(db_session, 'other', [skill])
    db_session.add(StudentProfile(user_id=test_user.id, target_role=primary.name, target_roles=[secondary.name],
                                  field_of_study='Computer Science'))
    db_session.commit()
    rows = {r.career_id: r for r in recommend(db_session, test_user.id).recommendations}
    assert rows[primary.id].score_components.target_preference_points == 15
    assert rows[secondary.id].score_components.secondary_goal_points == 8
    assert rows[other.id].score_components.secondary_goal_points == 0
    for row in rows.values():
        assert row.score_components.readiness == row.score_components.evidence_coverage_points == 0
        assert row.score_components.field_context_points == 3
        assert row.match_score == row.score_components.raw_total * 100 / 101
    assert rows[primary.id].match_score > rows[secondary.id].match_score > rows[other.id].match_score


def test_practical_api_permissions_scope_and_history(client, db_session, test_user, auth_headers, second_auth_headers):
    skill = m.Skill(name='Python', slug='python', category='Programming')
    db_session.add(skill); db_session.commit()
    faculty = make_staff(db_session, 'faculty', 'reviewer_one')
    outsider = make_staff(db_session, 'faculty', 'reviewer_two')
    dept = department(db_session, 'TEST'); assign(db_session, faculty, dept); place(db_session, test_user, dept)
    submission = dict(skill_id=str(skill.id), source='coding', difficulty='advanced', title='Parser exercise',
                      description='Implemented a parser with a reproducible test suite.')
    created = client.post('/api/v1/users/me/practical-evidence', headers=auth_headers, json=submission)
    assert created.status_code == 201, created.text
    item = created.json(); path = f"/api/v1/staff/practical-evidence/{item['id']}/review"
    assert client.get('/api/v1/users/me/practical-evidence', headers=second_auth_headers).json() == []
    decision = dict(status='approved', review_note='Ran the attached test suite and inspected the solution.', tests_passed=7, tests_total=10)
    assert client.post(path, headers=auth_headers, json=decision).status_code == 403
    assert client.post(path, headers=headers_for(outsider), json=decision).status_code == 404
    assert client.post(path, headers=headers_for(faculty), json={**decision, 'tests_passed': 11}).status_code == 422
    assert client.post(path, headers=headers_for(faculty), json=decision).status_code == 200
    assert client.post(path, headers=headers_for(faculty), json=decision).status_code == 409
    stored = db_session.get(SkillPracticeEvidence, item['id'])
    assert stored.reviewer_id == faculty.id and stored.rubric_version == 2
    roster = client.get('/api/v1/staff/students', headers=headers_for(faculty)).json()
    assert [r['id'] for r in roster['items']] == [str(test_user.id)]
    assert client.get('/api/v1/staff/students', headers=headers_for(outsider)).json()['items'] == []
    assert client.get(f'/api/v1/staff/students/{test_user.id}/progress', headers=headers_for(outsider)).status_code == 404
    assert client.get(f'/api/v1/staff/students/{test_user.id}/progress', headers=headers_for(faculty)).status_code == 403


def test_password_reset_and_logout_revoke_access_immediately(client, db_session, super_admin_auth_headers):
    member = make_staff(db_session, 'faculty', 'revocation_test')
    session = staff_login(client, member.username).json()
    headers = {'Authorization': 'Bearer ' + session['access_token']}
    assert client.get('/api/v1/users/me', headers=headers).status_code == 200
    reset = client.post(f'/api/v1/staff-accounts/{member.id}/reset-password', headers=super_admin_auth_headers)
    assert reset.status_code == 200
    assert client.get('/api/v1/users/me', headers=headers).status_code == 401
    newer = staff_login(client, member.username, reset.json()['temporary_password']).json()
    headers = {'Authorization': 'Bearer ' + newer['access_token']}
    client.post('/api/v1/auth/logout', json={'refresh_token': newer['refresh_token']})
    assert client.get('/api/v1/users/me', headers=headers).status_code == 401
