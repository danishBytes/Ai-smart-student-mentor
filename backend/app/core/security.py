import os
import secrets
import hashlib
import hmac
import json
from uuid import UUID

from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from dotenv import load_dotenv

from fastapi import Depends, HTTPException, status
from fastapi.security import (
    OAuth2PasswordBearer,
    HTTPBearer,
    HTTPAuthorizationCredentials,
)
from jwt.exceptions import InvalidTokenError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.user import User


load_dotenv()

password_hash = PasswordHash.recommended()


# JWT CONFIGURATION

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")

ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
)

REFRESH_TOKEN_EXPIRE_DAYS = int(
    os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7")
)


if not JWT_SECRET_KEY:
    raise RuntimeError("JWT_SECRET_KEY is missing from .env")


# --------------------------------------------------
# PASSWORD HASHING
# --------------------------------------------------

def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


# --------------------------------------------------
# ACCESS TOKEN
# --------------------------------------------------

def credential_stamp(user: User) -> str:
    """Invalidate issued access tokens when credentials or authorization change.

    HMAC keeps the password hash and permission data out of readable JWT claims.
    """
    state = [str(user.id), user.hashed_password, user.username, user.role_id,
             sorted(user.staff_permissions) if user.staff_permissions is not None else None,
             user.must_change_password, user.is_active]
    return hmac.new(JWT_SECRET_KEY.encode(), json.dumps(state).encode(), hashlib.sha256).hexdigest()


def create_access_token(user: User, *, session_id=None) -> str:

    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user.id),
        "exp": expires_at,
        "type": "access",
        "credentials": credential_stamp(user),
    }
    if session_id is not None:
        payload['sid'] = str(session_id)

    return jwt.encode(
        payload,
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM
    )


# --------------------------------------------------
# REFRESH TOKEN
# --------------------------------------------------

def generate_refresh_token() -> str:
    """
    Generate a cryptographically secure random refresh token.
    """

    return secrets.token_urlsafe(64)


def hash_refresh_token(token: str) -> str:
    """
    Store only the SHA-256 hash of the refresh token.
    """

    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


def get_refresh_token_expiry() -> datetime:

    return datetime.now(timezone.utc) + timedelta(
        days=REFRESH_TOKEN_EXPIRE_DAYS
    )


# --------------------------------------------------
# AUTHENTICATION
# --------------------------------------------------

# 1. OAuth2 scheme (Used by Swagger for Username/Password)
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/token",
    auto_error=False
)

# 2. HTTP Bearer scheme (Used for manual JWT paste)
bearer_scheme = HTTPBearer(
    auto_error=False
)


def get_current_user(
    oauth_token: str | None = Depends(oauth2_scheme),
    bearer_credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db)
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    # Accept token from either authentication scheme
    # HTTPBearer takes precedence if both are provided
    token = (
        bearer_credentials.credentials
        if bearer_credentials
        else oauth_token
    )

    if not token:
        raise credentials_exception

    try:
        payload = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=[JWT_ALGORITHM]
        )

        user_id = UUID(payload.get("sub", ""))
        token_type = payload.get("type")

        if not user_id or token_type != "access":
            raise credentials_exception

    except (InvalidTokenError, ValueError, TypeError, AttributeError):
        raise credentials_exception

    user = db.query(User).filter(
        User.id == user_id
    ).first()

    if user is None or not user.is_active:
        raise credentials_exception

    stamp = payload.get('credentials')
    if not isinstance(stamp, str) or not hmac.compare_digest(stamp, credential_stamp(user)):
        raise credentials_exception
    if 'sid' in payload:
        from app.models.refresh_session import RefreshSession
        try:
            session_id = UUID(payload['sid'])
        except (ValueError, TypeError, AttributeError):
            raise credentials_exception from None
        session = db.get(RefreshSession, session_id)
        if (session is None or session.user_id != user.id or session.revoked_at is not None
                or session.expires_at <= datetime.now(timezone.utc)):
            raise credentials_exception

    return user


def get_current_user_optional(
    oauth_token: str | None = Depends(oauth2_scheme),
    bearer_credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db)
):
    """The signed-in user when a valid token is sent, otherwise None (public endpoints)."""
    if not (oauth_token or bearer_credentials):
        return None
    try:
        return get_current_user(oauth_token, bearer_credentials, db)
    except HTTPException:
        return None
