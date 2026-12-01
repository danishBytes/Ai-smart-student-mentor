"""Provisioned staff accounts: username rules, password policy, temporary passwords and bootstrap.

Students register publicly with an email address. Faculty, administrators and super
administrators are never self-registered: the first super administrator is bootstrapped from
the server shell, and every later staff account is created by an authorised staff member.
"""
import re
import secrets
from datetime import datetime, timezone

from sqlalchemy import func

from app.core import audit
from app.core.security import hash_password, verify_password
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.user import User

USERNAME_PATTERN = re.compile(r'^[a-z][a-z0-9._-]{2,49}$')
RESERVED_USERNAMES = {'admin', 'administrator', 'root', 'system', 'support', 'trialshopy', 'null', 'none'}
STAFF_ROLES = ('faculty', 'admin', 'super_admin')
MIN_STAFF_PASSWORD = 12


class StaffAccountError(ValueError):
    """A provisioning rule was violated; the message is safe to show to the operator."""


def normalize_username(value: str) -> str:
    username = (value or '').strip().lower()
    if not USERNAME_PATTERN.fullmatch(username):
        raise StaffAccountError('Username must be 3-50 characters: a letter first, then lowercase letters, '
                                'digits, dots, hyphens or underscores.')
    if username in RESERVED_USERNAMES:
        raise StaffAccountError('That username is reserved. Choose a more specific one, such as admin_firstname.')
    return username


def password_problems(password: str, *, username: str | None = None, full_name: str | None = None) -> list[str]:
    problems = []
    if len(password) < MIN_STAFF_PASSWORD:
        problems.append(f'at least {MIN_STAFF_PASSWORD} characters')
    if len(password) > 128:
        problems.append('at most 128 characters')
    classes = sum(bool(re.search(p, password)) for p in (r'[a-z]', r'[A-Z]', r'\d', r'[^A-Za-z0-9]'))
    if classes < 3:
        problems.append('at least three of: lowercase, uppercase, digit, symbol')
    lowered = password.lower()
    for word in filter(None, [username, *(full_name or '').lower().split()]):
        if len(word) >= 3 and word.lower() in lowered:
            problems.append('must not contain your username or name')
            break
    if lowered in {'password1234', 'trialshopy123', 'admin@123456', 'superadmin123'}:
        problems.append('must not be a common password')
    return problems


def check_password(password: str, **context) -> None:
    problems = password_problems(password, **context)
    if problems:
        raise StaffAccountError('Password needs ' + '; '.join(problems) + '.')


def temporary_password() -> str:
    # 18 URL-safe characters plus fixed class markers so the policy is always satisfied.
    return secrets.token_urlsafe(14)[:18] + 'a7K!'


def role(db, name: str) -> Role:
    row = db.query(Role).filter_by(name=name).first()
    if row is None:
        raise StaffAccountError(f'Role "{name}" is not configured in this database.')
    return row


def username_taken(db, username: str, exclude=None) -> bool:
    query = db.query(User).filter(func.lower(User.username) == username)
    if exclude is not None:
        query = query.filter(User.id != exclude)
    return db.query(query.exists()).scalar()


def email_taken(db, email: str) -> bool:
    return db.query(db.query(User).filter(func.lower(User.email) == email.lower()).exists()).scalar()


def revoke_sessions(db, user_id) -> None:
    db.query(RefreshSession).filter_by(user_id=user_id, revoked_at=None).update(
        {'revoked_at': datetime.now(timezone.utc)}, synchronize_session=False)


def create_staff(db, *, actor, full_name: str, username: str, role_name: str, email: str | None = None,
                 permissions: list[str] | None = None, password: str | None = None) -> tuple[User, str | None]:
    """Create a staff account. Returns the account and the one-time temporary password (None when the
    caller supplied the password, as in the bootstrap command). Caller commits."""
    if role_name not in STAFF_ROLES:
        raise StaffAccountError('Staff role must be faculty, admin or super_admin.')
    username = normalize_username(username)
    full_name = (full_name or '').strip()
    if not 2 <= len(full_name) <= 100:
        raise StaffAccountError('Full name must be 2-100 characters.')
    if username_taken(db, username):
        raise StaffAccountError('That username is already in use.')
    email = (email or '').strip().lower() or None
    if email and email_taken(db, email):
        raise StaffAccountError('That email address is already linked to another account.')
    temporary = None
    if password is None:
        temporary = password = temporary_password()
    else:
        check_password(password, username=username, full_name=full_name)
    user = User(full_name=full_name, username=username, email=email, hashed_password=hash_password(password),
                role_id=role(db, role_name).id, is_active=True, is_verified=True,
                must_change_password=temporary is not None,
                staff_permissions=sorted(set(permissions)) if role_name == 'admin' and permissions is not None else None)
    db.add(user)
    db.flush()
    audit.record(db, actor, 'staff.created', subject_user_id=user.id, resource_type='user', resource_id=user.id,
                 role=role_name, username=username, permissions=user.staff_permissions)
    return user, temporary


def reset_password(db, *, actor, user: User) -> str:
    temporary = temporary_password()
    user.hashed_password = hash_password(temporary)
    user.must_change_password = True
    revoke_sessions(db, user.id)
    audit.record(db, actor, 'staff.password_reset', subject_user_id=user.id, resource_type='user', resource_id=user.id)
    return temporary


def change_own_password(db, *, user: User, current: str, new: str) -> None:
    if not user.hashed_password or not verify_password(current, user.hashed_password):
        raise StaffAccountError('Your current password is incorrect.')
    if current == new:
        raise StaffAccountError('Choose a password different from your current one.')
    check_password(new, username=user.username, full_name=user.full_name)
    user.hashed_password = hash_password(new)
    user.must_change_password = False
    revoke_sessions(db, user.id)
    audit.record(db, user, 'staff.password_changed', subject_user_id=user.id, resource_type='user', resource_id=user.id)


def super_admin_count(db) -> int:
    return db.query(User).join(Role).filter(Role.name == 'super_admin').count()


def bootstrap_super_admin(db, *, full_name: str, username: str, password: str, email: str | None = None) -> User:
    """One-time creation of the first super administrator. Refuses when one already exists."""
    # Serialize concurrent bootstrap attempts on the role row.
    db.query(Role).filter_by(name='super_admin').with_for_update().first()
    if super_admin_count(db):
        raise StaffAccountError('A super administrator already exists. Use `python -m app.commands.staff_access` '
                                'for recovery instead of creating another one.')
    user, _ = create_staff(db, actor=None, full_name=full_name, username=username, role_name='super_admin',
                           email=email, password=password)
    audit.record(db, None, 'staff.super_admin_bootstrapped', subject_user_id=user.id, resource_type='user',
                 resource_id=user.id, channel='cli')
    return user
