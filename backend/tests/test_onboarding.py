from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from sqlalchemy.exc import IntegrityError
from app.models.student_profile import StudentProfile

URL = "/api/v1/users/me/profile"
COMPLETE = {
    "education_level": "Graduate",
    "experience_level": "Fresher",
    "target_role": "Backend developer",
    "learning_goal": "Build and deploy an API",
    "weekly_learning_hours": 8,
}


def test_draft_upsert_and_partial_update(client, auth_headers, db_session, test_user):
    first = client.put(URL + "/draft", headers=auth_headers, json={"target_role": "  Developer  "})
    assert first.status_code == 201
    assert first.json()["onboarding_status"] == "in_progress"
    assert first.json()["target_role"] == "Developer"
    assert first.json()["profile_completed_at"] is None
    second = client.put(URL + "/draft", headers=auth_headers, json={"bio": "About me"})
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["target_role"] == "Developer"
    assert db_session.query(StudentProfile).filter_by(user_id=test_user.id).count() == 1
    updated = client.patch(URL, headers=auth_headers, json={"bio": None})
    assert updated.json()["bio"] is None
    assert updated.json()["target_role"] == "Developer"


def test_creation_and_empty_patch_remain_not_started(client, auth_headers):
    created = client.post(URL, headers=auth_headers, json={})
    assert created.status_code == 201
    assert created.json()["onboarding_status"] == "not_started"
    assert client.patch(URL, headers=auth_headers, json={}).json()["onboarding_status"] == "not_started"
    assert client.patch(URL, headers=auth_headers, json={"bio": "Hello"}).json()["onboarding_status"] == "in_progress"


@pytest.mark.parametrize("field", [field for field in COMPLETE if field != "weekly_learning_hours"])
def test_completion_missing_required_field(client, auth_headers, field):
    payload = {key: value for key, value in COMPLETE.items() if key != field}
    client.put(URL + "/draft", headers=auth_headers, json=payload)
    response = client.post(URL + "/complete", headers=auth_headers)
    assert response.status_code == 422
    assert ["body", field] in [error["loc"] for error in response.json()["detail"]]
    stored = client.get(URL, headers=auth_headers).json()
    assert stored["onboarding_status"] == "in_progress"
    assert stored["profile_completed_at"] is None


def test_complete_timestamp_idempotence_and_edits(client, auth_headers):
    client.post(URL, headers=auth_headers, json=COMPLETE)
    before = datetime.now(timezone.utc)
    response = client.post(URL + "/complete", headers=auth_headers)
    assert response.status_code == 200
    completed = response.json()
    assert completed["onboarding_status"] == "completed"
    timestamp = datetime.fromisoformat(completed["profile_completed_at"].replace("Z", "+00:00"))
    assert before <= timestamp <= datetime.now(timezone.utc)
    assert client.post(URL + "/complete", headers=auth_headers).json() == completed
    edited = client.patch(URL, headers=auth_headers, json={"bio": "Hello"}).json()
    assert edited["profile_completed_at"] == completed["profile_completed_at"]
    assert edited["onboarding_status"] == "completed"
    invalidated = client.patch(URL, headers=auth_headers, json={"target_role": None}).json()
    assert invalidated["onboarding_status"] == "in_progress"
    assert invalidated["profile_completed_at"] is None
    restored = client.patch(URL, headers=auth_headers, json={"target_role": "Developer"}).json()
    assert restored["onboarding_status"] == "in_progress"
    assert client.post(URL + "/complete", headers=auth_headers).json()["onboarding_status"] == "completed"
    replaced = client.put(URL, headers=auth_headers, json={"bio": "Replacement"}).json()
    assert replaced["onboarding_status"] == "in_progress"
    assert replaced["profile_completed_at"] is None


@pytest.mark.parametrize("hours", [-1, 169, 1.5, True, "8", "invalid"])
def test_invalid_draft_hours(client, auth_headers, hours):
    assert client.put(URL + "/draft", headers=auth_headers, json={"weekly_learning_hours": hours}).status_code == 422


def test_zero_hours_valid_draft_but_not_completion(client, auth_headers):
    response = client.put(URL + "/draft", headers=auth_headers, json={**COMPLETE, "weekly_learning_hours": 0})
    assert response.status_code == 201
    response = client.post(URL + "/complete", headers=auth_headers)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "weekly_learning_hours"]


@pytest.mark.parametrize("field,limit", [
    ("education_level", 50), ("qualification", 100), ("institution", 255),
    ("field_of_study", 150), ("current_year", 30), ("experience_level", 50),
    ("target_role", 150), ("learning_goal", 2000), ("preferred_learning_style", 50), ("bio", 2000),
])
def test_string_validation(client, auth_headers, field, limit):
    for value in (" \t\n", "x" * (limit + 1)):
        assert client.put(URL + "/draft", headers=auth_headers, json={field: value}).status_code == 422


@pytest.mark.parametrize("method,path", [("post", ""), ("put", ""), ("patch", ""), ("put", "/draft")])
@pytest.mark.parametrize("field,value", [("user_id", "fake"), ("onboarding_status", "completed"), ("profile_completed_at", "2026-01-01T00:00:00Z")])
def test_server_fields_rejected(client, auth_headers, method, path, field, value):
    response = getattr(client, method)(URL + path, headers=auth_headers, json={field: value})
    assert response.status_code == 422


@pytest.mark.parametrize("method,path", [("put", "/draft"), ("post", "/complete")])
def test_new_endpoints_require_authentication(client, method, path):
    assert getattr(client, method)(URL + path, json={}).status_code == 401


def test_completion_missing_profile(client, auth_headers):
    assert client.post(URL + "/complete", headers=auth_headers).status_code == 404


def test_cross_user_writes(client, auth_headers, second_auth_headers):
    original = client.post(URL, headers=auth_headers, json=COMPLETE).json()
    for method, path in [("put", ""), ("patch", ""), ("delete", ""), ("post", "/complete")]:
        kwargs = {"json": {"bio": "Other"}} if method in ("put", "patch") else {}
        assert getattr(client, method)(URL + path, headers=second_auth_headers, **kwargs).status_code == 404
    other = client.put(URL + "/draft", headers=second_auth_headers, json=COMPLETE).json()
    assert other["user_id"] != original["user_id"]
    client.post(URL + "/complete", headers=second_auth_headers)
    assert client.get(URL, headers=auth_headers).json() == original


def test_completion_flush_failure_rolls_back(client, auth_headers, db_session):
    client.put(URL + "/draft", headers=auth_headers, json=COMPLETE)
    def fail_after_flush():
        db_session.flush()
        raise RuntimeError("simulated commit failure")

    with patch.object(db_session, "commit", side_effect=fail_after_flush):
        with pytest.raises(RuntimeError, match="simulated commit failure"):
            client.post(URL + "/complete", headers=auth_headers)
    stored = client.get(URL, headers=auth_headers).json()
    assert stored["onboarding_status"] == "in_progress"
    assert stored["profile_completed_at"] is None
    assert client.post(URL + "/complete", headers=auth_headers).status_code == 200


def test_database_unique_conflict_returns_409(client, auth_headers, db_session):
    class UniqueViolation(Exception):
        sqlstate = "23505"

    with patch.object(db_session, "commit", side_effect=IntegrityError("insert", {}, UniqueViolation())), patch.object(db_session, "rollback", wraps=db_session.rollback) as rollback:
        response = client.post(URL, headers=auth_headers, json={})
        assert response.status_code == 409
        rollback.assert_called_once()
    assert client.get(URL, headers=auth_headers).status_code == 404
    assert client.post(URL, headers=auth_headers, json={}).status_code == 201


def test_database_enforces_one_profile_per_user(db_session, test_user):
    db_session.add(StudentProfile(user_id=test_user.id))
    db_session.commit()
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(StudentProfile(user_id=test_user.id))
            db_session.flush()
    assert db_session.query(StudentProfile).filter_by(user_id=test_user.id).count() == 1


def test_legacy_invalid_values_cannot_complete(client, auth_headers, db_session, test_user):
    profile = StudentProfile(user_id=test_user.id, **{**COMPLETE, "education_level": "   "})
    db_session.add(profile)
    db_session.commit()
    response = client.post(URL + "/complete", headers=auth_headers)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "education_level"]


def test_invalid_edit_leaves_completed_profile_unchanged(client, auth_headers):
    client.put(URL + "/draft", headers=auth_headers, json=COMPLETE)
    completed = client.post(URL + "/complete", headers=auth_headers).json()
    assert client.patch(URL, headers=auth_headers, json={"target_role": "   "}).status_code == 422
    assert client.get(URL, headers=auth_headers).json() == completed
    saved = client.put(URL + "/draft", headers=auth_headers, json={"institution": "University"})
    assert saved.status_code == 200
    assert saved.json()["onboarding_status"] == "completed"
    assert saved.json()["profile_completed_at"] == completed["profile_completed_at"]


def test_empty_profile_reports_all_required_fields(client, auth_headers):
    client.post(URL, headers=auth_headers, json={})
    response = client.post(URL + "/complete", headers=auth_headers)
    assert response.status_code == 422
    assert {error["loc"][-1] for error in response.json()["detail"]} == set(COMPLETE) - {"weekly_learning_hours"}


def test_unknown_weekly_hours_allow_completion_and_remain_unknown(client, auth_headers):
    payload = {key: value for key, value in COMPLETE.items() if key != "weekly_learning_hours"}
    client.put(URL + "/draft", headers=auth_headers, json=payload)
    completed = client.post(URL + "/complete", headers=auth_headers)
    assert completed.status_code == 200
    assert completed.json()["weekly_learning_hours"] is None
    assert completed.json()["onboarding_status"] == "completed"
    client.patch(URL, headers=auth_headers, json={"weekly_learning_hours": 8})
    cleared = client.patch(URL, headers=auth_headers, json={"weekly_learning_hours": None})
    assert cleared.status_code == 200
    assert cleared.json()["weekly_learning_hours"] is None
    assert cleared.json()["onboarding_status"] == "completed"
