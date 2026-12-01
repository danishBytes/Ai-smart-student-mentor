
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from app.core.security import (
    hash_password,
    verify_password,
    hash_refresh_token,
)
from app.models.refresh_session import RefreshSession
from app.models.user import User


BASE = "/api/v1/auth"
PASSWORD = "StrongPassword123"


def prepare_user(user, db, verified=True, active=True):
    user.hashed_password = hash_password(PASSWORD)
    user.is_verified = verified
    user.is_active = active
    db.commit()
    db.refresh(user)
    return user


def add_refresh_session(db, user, token="test-refresh-token",
                        expires_at=None):
    session = RefreshSession(
        user_id=user.id,
        token_hash=hash_refresh_token(token),
        expires_at=expires_at or (
            datetime.now(timezone.utc) + timedelta(days=7)
        ),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


# --------------------------------------------------
# EMAIL VERIFICATION
# --------------------------------------------------

def test_verify_email_success(client, test_user, db_session):
    test_user.is_verified = False
    db_session.commit()

    with patch(
        "app.api.v1.auth.verify_otp_from_db",
        return_value=(True, "Email verified successfully.")
    ):
        response = client.post(
            f"{BASE}/verify-email",
            json={
                "email": test_user.email,
                "otp": "123456"
            }
        )

    assert response.status_code == 200
    assert response.json()["is_verified"] is True


def test_verify_email_invalid_otp(client, test_user, db_session):
    test_user.is_verified = False
    db_session.commit()

    with patch(
        "app.api.v1.auth.verify_otp_from_db",
        return_value=(False, "Invalid OTP. Please try again.")
    ):
        response = client.post(
            f"{BASE}/verify-email",
            json={
                "email": test_user.email,
                "otp": "111111"
            }
        )

    assert response.status_code == 400


def test_verify_email_unknown_account(client):
    response = client.post(
        f"{BASE}/verify-email",
        json={
            "email": "unknown@example.com",
            "otp": "123456"
        }
    )

    assert response.status_code == 404


def test_verify_already_verified_email(client, test_user):
    response = client.post(
        f"{BASE}/verify-email",
        json={
            "email": test_user.email,
            "otp": "123456"
        }
    )

    assert response.status_code == 400


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

def test_login_success(client, test_user, db_session):
    prepare_user(test_user, db_session)

    response = client.post(
        f"{BASE}/login",
        json={
            "email": test_user.email,
            "password": PASSWORD
        }
    )

    assert response.status_code == 200

    data = response.json()
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == test_user.email


def test_login_wrong_password(client, test_user, db_session):
    prepare_user(test_user, db_session)

    response = client.post(
        f"{BASE}/login",
        json={
            "email": test_user.email,
            "password": "WrongPassword123"
        }
    )

    assert response.status_code == 401


def test_login_unknown_email(client):
    response = client.post(
        f"{BASE}/login",
        json={
            "email": "unknown@example.com",
            "password": PASSWORD
        }
    )

    assert response.status_code == 401


def test_login_unverified_user(client, test_user, db_session):
    prepare_user(test_user, db_session, verified=False)

    response = client.post(
        f"{BASE}/login",
        json={
            "email": test_user.email,
            "password": PASSWORD
        }
    )

    assert response.status_code == 403


def test_login_inactive_user(client, test_user, db_session):
    prepare_user(test_user, db_session, active=False)

    response = client.post(
        f"{BASE}/login",
        json={
            "email": test_user.email,
            "password": PASSWORD
        }
    )

    assert response.status_code == 403


# --------------------------------------------------
# REFRESH TOKEN
# --------------------------------------------------

def test_refresh_token_success(client, test_user, db_session):
    old_token = "old-refresh-token"
    old_session = add_refresh_session(
        db_session, test_user, old_token
    )

    response = client.post(
        f"{BASE}/refresh",
        json={"refresh_token": old_token}
    )

    assert response.status_code == 200

    data = response.json()
    assert data["access_token"]
    assert data["refresh_token"] != old_token

    db_session.refresh(old_session)
    assert old_session.revoked_at is not None

    new_hash = hash_refresh_token(data["refresh_token"])
    new_session = db_session.query(RefreshSession).filter_by(
        token_hash=new_hash
    ).first()

    assert new_session is not None


def test_refresh_token_invalid(client):
    response = client.post(
        f"{BASE}/refresh",
        json={"refresh_token": "invalid-token"}
    )

    assert response.status_code == 401


def test_refresh_token_expired(client, test_user, db_session):
    expired_token = "expired-refresh-token"

    add_refresh_session(
        db_session,
        test_user,
        expired_token,
        datetime.now(timezone.utc) - timedelta(days=1)
    )

    response = client.post(
        f"{BASE}/refresh",
        json={"refresh_token": expired_token}
    )

    assert response.status_code == 401


def test_refresh_token_revoked(client, test_user, db_session):
    token = "revoked-refresh-token"
    session = add_refresh_session(db_session, test_user, token)

    session.revoked_at = datetime.now(timezone.utc)
    db_session.commit()

    response = client.post(
        f"{BASE}/refresh",
        json={"refresh_token": token}
    )

    assert response.status_code == 401


def test_refresh_token_inactive_user(client, test_user, db_session):
    token = "inactive-user-refresh-token"
    add_refresh_session(db_session, test_user, token)

    test_user.is_active = False
    db_session.commit()

    response = client.post(
        f"{BASE}/refresh",
        json={"refresh_token": token}
    )

    assert response.status_code == 401


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

def test_logout_success(client, test_user, db_session):
    token = "logout-refresh-token"
    session = add_refresh_session(db_session, test_user, token)

    response = client.post(
        f"{BASE}/logout",
        json={"refresh_token": token}
    )

    assert response.status_code == 200
    assert response.json()["message"] == "Logged out successfully"

    db_session.refresh(session)
    assert session.revoked_at is not None


def test_logout_invalid_token(client):
    response = client.post(
        f"{BASE}/logout",
        json={"refresh_token": "invalid-token"}
    )

    assert response.status_code == 401


def test_logout_already_revoked_token(client, test_user, db_session):
    token = "already-revoked-token"
    session = add_refresh_session(db_session, test_user, token)

    session.revoked_at = datetime.now(timezone.utc)
    db_session.commit()

    response = client.post(
        f"{BASE}/logout",
        json={"refresh_token": token}
    )

    assert response.status_code == 401


# --------------------------------------------------
# FORGOT PASSWORD
# --------------------------------------------------

def test_forgot_password_existing_user(
    client, test_user, db_session
):
    with patch(
        "app.api.v1.auth.create_password_reset_otp",
        return_value="123456"
    ) as mock_otp, patch(
        "app.api.v1.auth.send_password_reset_email"
    ) as mock_email:

        response = client.post(
            f"{BASE}/forgot-password",
            json={"email": test_user.email}
        )

    assert response.status_code == 200
    mock_otp.assert_called_once()
    mock_email.assert_called_once_with(
        test_user.email, "123456"
    )


def test_forgot_password_unknown_user(client):
    response = client.post(
        f"{BASE}/forgot-password",
        json={"email": "unknown@example.com"}
    )

    assert response.status_code == 200
    assert "message" in response.json()


def test_forgot_password_email_failure(
    client, test_user
):
    with patch(
        "app.api.v1.auth.create_password_reset_otp",
        return_value="123456"
    ), patch(
        "app.api.v1.auth.send_password_reset_email",
        side_effect=RuntimeError("Email unavailable")
    ):
        response = client.post(
            f"{BASE}/forgot-password",
            json={"email": test_user.email}
        )

    assert response.status_code == 200


# --------------------------------------------------
# RESET PASSWORD
# --------------------------------------------------

def test_reset_password_success(
    client, test_user, db_session
):
    prepare_user(test_user, db_session)

    token = "existing-user-session"
    session = add_refresh_session(db_session, test_user, token)

    with patch(
        "app.api.v1.auth.verify_password_reset_otp",
        return_value=(True, "OTP verified successfully.")
    ):
        response = client.post(
            f"{BASE}/reset-password",
            json={
                "email": test_user.email,
                "otp": "123456",
                "new_password": "NewStrongPassword123"
            }
        )

    assert response.status_code == 200

    db_session.refresh(test_user)
    db_session.refresh(session)

    assert verify_password(
        "NewStrongPassword123",
        test_user.hashed_password
    )
    assert session.revoked_at is not None


def test_reset_password_invalid_otp(
    client, test_user
):
    with patch(
        "app.api.v1.auth.verify_password_reset_otp",
        return_value=(False, "Invalid OTP.")
    ):
        response = client.post(
            f"{BASE}/reset-password",
            json={
                "email": test_user.email,
                "otp": "111111",
                "new_password": "NewStrongPassword123"
            }
        )

    assert response.status_code == 400


def test_reset_password_unknown_user(client):
    response = client.post(
        f"{BASE}/reset-password",
        json={
            "email": "unknown@example.com",
            "otp": "123456",
            "new_password": "NewStrongPassword123"
        }
    )

    assert response.status_code == 400


def test_reset_password_inactive_user(
    client, test_user, db_session
):
    test_user.is_active = False
    db_session.commit()

    response = client.post(
        f"{BASE}/reset-password",
        json={
            "email": test_user.email,
            "otp": "123456",
            "new_password": "NewStrongPassword123"
        }
    )

    assert response.status_code == 400


# --------------------------------------------------
# RESEND OTP
# --------------------------------------------------

def test_resend_otp_success(
    client, test_user, db_session
):
    test_user.is_verified = False
    db_session.commit()

    with patch(
        "app.api.v1.auth.create_otp",
        return_value="123456"
    ) as mock_otp, patch(
        "app.api.v1.auth.send_otp_email"
    ) as mock_email:

        response = client.post(
            f"{BASE}/resend-otp",
            json={"email": test_user.email}
        )

    assert response.status_code == 200
    mock_otp.assert_called_once()
    mock_email.assert_called_once_with(
        test_user.email, "123456"
    )


def test_resend_otp_unknown_user(client):
    response = client.post(
        f"{BASE}/resend-otp",
        json={"email": "unknown@example.com"}
    )

    assert response.status_code == 404


def test_resend_otp_already_verified(client, test_user):
    response = client.post(
        f"{BASE}/resend-otp",
        json={"email": test_user.email}
    )

    assert response.status_code == 400


# --------------------------------------------------
# GOOGLE LOGIN
# --------------------------------------------------

def test_google_login_invalid_token(client):
    with patch(
        "app.api.v1.auth.verify_google_token",
        side_effect=ValueError("Invalid token")
    ):
        response = client.post(
            f"{BASE}/google",
            json={"id_token": "invalid-google-token"}
        )

    assert response.status_code == 401


def test_google_login_links_existing_user(
    client, test_user
):
    google_data = {
        "sub": "google-sub-test-123",
        "email": test_user.email,
        "name": test_user.full_name
    }

    with patch(
        "app.api.v1.auth.verify_google_token",
        return_value=google_data
    ):
        response = client.post(
            f"{BASE}/google",
            json={"id_token": "valid-google-token"}
        )

    assert response.status_code == 200
    assert response.json()["user"]["email"] == test_user.email
    assert response.json()["access_token"]


def test_google_login_creates_new_user(
    client, test_user, db_session
):
    google_data = {
        "sub": "new-google-sub-456",
        "email": "googleuser@example.com",
        "name": "Google Student"
    }

    with patch(
        "app.api.v1.auth.verify_google_token",
        return_value=google_data
    ):
        response = client.post(
            f"{BASE}/google",
            json={"id_token": "valid-google-token"}
        )

    assert response.status_code == 200
    assert response.json()["user"]["email"] == (
        "googleuser@example.com"
    )

    user = db_session.query(User).filter_by(
        email="googleuser@example.com"
    ).first()

    assert user is not None
    assert user.is_verified is True
    assert user.google_sub == "new-google-sub-456"
