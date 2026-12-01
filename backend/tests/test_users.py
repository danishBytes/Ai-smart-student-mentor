import pytest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import jwt

from app.core.security import (
    JWT_SECRET_KEY,
    JWT_ALGORITHM,
    create_access_token,
    hash_password,
    verify_password,
)


# --------------------------------------------------
# AUTH / USER ENDPOINT TESTS
# --------------------------------------------------

def test_get_current_user_without_token(client):
    response = client.get("/api/v1/users/me")
    assert response.status_code == 401


def test_get_current_user_with_valid_token(client, auth_headers):
    response = client.get(
        "/api/v1/users/me",
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.json()["email"] == "teststudent@example.com"
    assert response.json()["full_name"] == "Test Student"


# --------------------------------------------------
# STUDENT PROFILE TESTS
# --------------------------------------------------

def test_create_student_profile(client, auth_headers):
    payload = {
        "education_level": "Graduate",
        "qualification": "Bachelor's Degree",
        "institution": "BBD University",
        "field_of_study": "Artificial Intelligence",
        "experience_level": "Fresher",
        "target_role": "AI Engineer",
        "weekly_learning_hours": 30,
    }

    response = client.post(
        "/api/v1/users/me/profile",
        json=payload,
        headers=auth_headers,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["target_role"] == "AI Engineer"
    assert data["institution"] == "BBD University"
    assert data["weekly_learning_hours"] == 30
    assert data["onboarding_status"] == "not_started"


def test_get_student_profile(client, auth_headers):
    payload = {
        "education_level": "Graduate",
        "qualification": "Bachelor's Degree",
        "institution": "BBD University",
        "field_of_study": "Artificial Intelligence",
        "experience_level": "Fresher",
        "target_role": "AI Engineer",
        "weekly_learning_hours": 30,
    }

    create_response = client.post(
        "/api/v1/users/me/profile",
        json=payload,
        headers=auth_headers,
    )

    assert create_response.status_code == 201

    response = client.get(
        "/api/v1/users/me/profile",
        headers=auth_headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["institution"] == "BBD University"
    assert data["target_role"] == "AI Engineer"
    assert data["weekly_learning_hours"] == 30


def test_put_student_profile(client, auth_headers):
    create_response = client.post(
        "/api/v1/users/me/profile",
        json={
            "institution": "BBD University",
            "target_role": "AI Engineer",
            "weekly_learning_hours": 30,
        },
        headers=auth_headers,
    )

    assert create_response.status_code == 201

    payload = {
        "education_level": "Graduate",
        "qualification": "Bachelor's Degree",
        "institution": "New University",
        "field_of_study": "Computer Science",
        "experience_level": "Fresher",
        "target_role": "Python Backend Developer",
        "weekly_learning_hours": 40,
    }

    response = client.put(
        "/api/v1/users/me/profile",
        json=payload,
        headers=auth_headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["institution"] == "New University"
    assert data["target_role"] == "Python Backend Developer"
    assert data["weekly_learning_hours"] == 40
    assert data["learning_goal"] is None


def test_patch_student_profile(client, auth_headers):
    create_response = client.post(
        "/api/v1/users/me/profile",
        json={
            "institution": "BBD University",
            "target_role": "AI Engineer",
            "weekly_learning_hours": 30,
        },
        headers=auth_headers,
    )

    assert create_response.status_code == 201

    response = client.patch(
        "/api/v1/users/me/profile",
        json={"target_role": "Python Backend Developer"},
        headers=auth_headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["target_role"] == "Python Backend Developer"
    assert data["institution"] == "BBD University"
    assert data["weekly_learning_hours"] == 30


def test_delete_student_profile(client, auth_headers):
    create_response = client.post(
        "/api/v1/users/me/profile",
        json={
            "institution": "BBD University",
            "target_role": "AI Engineer",
        },
        headers=auth_headers,
    )

    assert create_response.status_code == 201

    response = client.delete(
        "/api/v1/users/me/profile",
        headers=auth_headers,
    )

    assert response.status_code == 204
    assert response.content == b""

    get_response = client.get(
        "/api/v1/users/me/profile",
        headers=auth_headers,
    )

    assert get_response.status_code == 404


def test_create_duplicate_student_profile(client, auth_headers):
    payload = {
        "institution": "BBD University",
        "target_role": "AI Engineer",
    }

    first_response = client.post(
        "/api/v1/users/me/profile",
        json=payload,
        headers=auth_headers,
    )

    assert first_response.status_code == 201

    second_response = client.post(
        "/api/v1/users/me/profile",
        json=payload,
        headers=auth_headers,
    )

    assert second_response.status_code == 409
    assert second_response.json()["detail"] == "Student profile already exists"


def test_student_profile_not_found(client, auth_headers):
    get_response = client.get(
        "/api/v1/users/me/profile",
        headers=auth_headers,
    )
    assert get_response.status_code == 404

    put_response = client.put(
        "/api/v1/users/me/profile",
        json={"target_role": "AI Engineer"},
        headers=auth_headers,
    )
    assert put_response.status_code == 404

    patch_response = client.patch(
        "/api/v1/users/me/profile",
        json={"target_role": "AI Engineer"},
        headers=auth_headers,
    )
    assert patch_response.status_code == 404

    delete_response = client.delete(
        "/api/v1/users/me/profile",
        headers=auth_headers,
    )
    assert delete_response.status_code == 404


# --------------------------------------------------
# VALIDATION TESTS
# --------------------------------------------------

def test_create_profile_with_invalid_learning_hours(client, auth_headers):
    payload = {
        "institution": "BBD University",
        "target_role": "AI Engineer",
        "weekly_learning_hours": 200,
    }

    response = client.post(
        "/api/v1/users/me/profile",
        json=payload,
        headers=auth_headers,
    )

    assert response.status_code == 422


def test_create_profile_with_invalid_data_type(client, auth_headers):
    payload = {
        "institution": "BBD University",
        "target_role": "AI Engineer",
        "weekly_learning_hours": "thirty",
    }

    response = client.post(
        "/api/v1/users/me/profile",
        json=payload,
        headers=auth_headers,
    )

    assert response.status_code == 422


@pytest.mark.parametrize("hours", [0, 168])
def test_create_profile_with_boundary_learning_hours(
    client, auth_headers, hours
):
    payload = {
        "institution": "BBD University",
        "target_role": "AI Engineer",
        "weekly_learning_hours": hours,
    }

    response = client.post(
        "/api/v1/users/me/profile",
        json=payload,
        headers=auth_headers,
    )

    assert response.status_code == 201
    assert response.json()["weekly_learning_hours"] == hours


@pytest.mark.parametrize("hours", [-1, 169])
def test_create_profile_with_out_of_range_hours(
    client, auth_headers, hours
):
    payload = {
        "institution": "BBD University",
        "target_role": "AI Engineer",
        "weekly_learning_hours": hours,
    }

    response = client.post(
        "/api/v1/users/me/profile",
        json=payload,
        headers=auth_headers,
    )

    assert response.status_code == 422


# --------------------------------------------------
# UNAUTHENTICATED ACCESS TESTS
# --------------------------------------------------

def test_create_student_profile_without_token(client):
    response = client.post(
        "/api/v1/users/me/profile",
        json={
            "institution": "BBD University",
            "target_role": "AI Engineer",
        },
    )
    assert response.status_code == 401


def test_get_student_profile_without_token(client):
    response = client.get("/api/v1/users/me/profile")
    assert response.status_code == 401


def test_put_student_profile_without_token(client):
    response = client.put(
        "/api/v1/users/me/profile",
        json={"target_role": "AI Engineer"},
    )
    assert response.status_code == 401


def test_patch_student_profile_without_token(client):
    response = client.patch(
        "/api/v1/users/me/profile",
        json={"target_role": "Python Backend Developer"},
    )
    assert response.status_code == 401


def test_delete_student_profile_without_token(client):
    response = client.delete("/api/v1/users/me/profile")
    assert response.status_code == 401


# --------------------------------------------------
# MULTI-USER SECURITY TEST
# --------------------------------------------------

def test_student_cannot_access_another_students_profile(
    client, auth_headers, second_auth_headers
):
    create_response = client.post(
        "/api/v1/users/me/profile",
        json={
            "institution": "BBD University",
            "target_role": "AI Engineer",
        },
        headers=auth_headers,
    )

    assert create_response.status_code == 201

    response = client.get(
        "/api/v1/users/me/profile",
        headers=second_auth_headers,
    )

    assert response.status_code == 404


# --------------------------------------------------
# ROLE-BASED ACCESS TESTS
# --------------------------------------------------

def test_student_cannot_access_admin_dashboard(client, auth_headers):
    response = client.get(
        "/api/v1/admin/dashboard",
        headers=auth_headers,
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You do not have permission to access this resource"
    )


def test_admin_can_access_admin_dashboard(client, admin_auth_headers):
    response = client.get(
        "/api/v1/admin/dashboard",
        headers=admin_auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Admin access granted"
    assert response.json()["admin"] == "Test Admin"
    assert response.json()["role"] == "admin"


def test_admin_cannot_access_super_admin_dashboard(
    client, admin_auth_headers
):
    response = client.get(
        "/api/v1/super-admin/dashboard",
        headers=admin_auth_headers,
    )

    assert response.status_code == 403


def test_super_admin_can_access_super_admin_dashboard(
    client, super_admin_auth_headers
):
    response = client.get(
        "/api/v1/super-admin/dashboard",
        headers=super_admin_auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Super Admin access granted"
    assert response.json()["admin"] == "Test Super Admin"
    assert response.json()["role"] == "super_admin"


def test_student_cannot_access_super_admin_dashboard(
    client, auth_headers
):
    response = client.get(
        "/api/v1/super-admin/dashboard",
        headers=auth_headers,
    )

    assert response.status_code == 403


def test_super_admin_can_access_admin_dashboard(
    client, super_admin_auth_headers
):
    response = client.get(
        "/api/v1/admin/dashboard",
        headers=super_admin_auth_headers,
    )

    assert response.status_code == 200
    assert response.json()["role"] == "super_admin"


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/v1/admin/dashboard",
        "/api/v1/super-admin/dashboard",
    ],
)
def test_protected_dashboard_without_token(client, endpoint):
    response = client.get(endpoint)
    assert response.status_code == 401


# --------------------------------------------------
# TOKEN VALIDATION TESTS
# --------------------------------------------------

def test_get_current_user_with_expired_token(client, test_user):
    expired_payload = {
        "sub": str(test_user.id),
        "exp": datetime.now(timezone.utc) - timedelta(minutes=5),
        "type": "access",
    }

    expired_token = jwt.encode(
        expired_payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )

    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid or expired authentication token"
    )


def test_get_current_user_with_tampered_token(client, auth_headers):
    original_token = auth_headers["Authorization"].split(" ")[1]
    tampered_token = original_token[:-5] + "abcde"

    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {tampered_token}"},
    )

    assert response.status_code == 401


def test_get_current_user_with_refresh_token(client, test_user):
    refresh_payload = {
        "sub": str(test_user.id),
        "exp": datetime.now(timezone.utc) + timedelta(days=7),
        "type": "refresh",
    }

    refresh_token = jwt.encode(
        refresh_payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )

    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {refresh_token}"},
    )

    assert response.status_code == 401


def test_get_current_user_with_malformed_token(client):
    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": "Bearer this-is-not-a-jwt"},
    )

    assert response.status_code == 401


def test_get_current_user_with_wrong_signature(client, test_user):
    payload = {
        "sub": str(test_user.id),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
        "type": "access",
    }

    token = jwt.encode(
        payload,
        "incorrect-test-secret-key-for-testing-123456",
        algorithm=JWT_ALGORITHM,
    )

    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_get_current_user_without_subject(client):
    payload = {
        "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
        "type": "access",
    }

    token = jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )

    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_get_current_user_without_token_type(client, test_user):
    payload = {
        "sub": str(test_user.id),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
    }

    token = jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )

    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_get_current_user_with_nonexistent_user(client):
    payload = {
        "sub": str(uuid4()),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
        "type": "access",
    }

    token = jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )

    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_inactive_user_cannot_access_profile(
    client, db_session, test_user
):
    test_user.is_active = False
    db_session.commit()

    token = create_access_token(test_user)

    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


# --------------------------------------------------
# PASSWORD HASHING TESTS
# --------------------------------------------------

def test_password_is_hashed():
    password = "StrongPassword123"
    hashed = hash_password(password)

    assert hashed != password
    assert verify_password(password, hashed) is True


def test_wrong_password_fails_verification():
    password = "StrongPassword123"
    wrong_password = "WrongPassword123"
    hashed = hash_password(password)

    assert verify_password(wrong_password, hashed) is False


# --------------------------------------------------
# AUTHENTICATION / REGISTRATION TESTS
# --------------------------------------------------

@patch("app.api.v1.auth.send_otp_email")
@patch("app.api.v1.auth.create_otp", return_value="123456")
def test_user_registration_success(
    mock_create_otp,
    mock_send_email,
    client,
    db_session,
    test_user,  # <--- Added this fixture to ensure role exists
):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "New Student",
            "email": "newstudent@example.com",
            "password": "StrongPassword123",
        },
    )

    assert response.status_code == 201
    assert response.json()["email"] == "newstudent@example.com"
    assert response.json()["is_verified"] is False

    mock_create_otp.assert_called_once()
    mock_send_email.assert_called_once_with(
        "newstudent@example.com", "123456"
    )


def test_duplicate_email_registration(client, test_user):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Another Student",
            "email": test_user.email,
            "password": "StrongPassword123",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Email is already registered"


def test_registration_with_invalid_data(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "A",
            "email": "invalid-email",
            "password": "123",
        },
    )

    assert response.status_code == 422