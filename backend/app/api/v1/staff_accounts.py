"""Staff account provisioning.

Rules (enforced here, not in the UI):
- Only a super administrator creates, changes or resets administrator accounts and grants permissions.
- An administrator holding `faculty.provision` may create, rename, (de)activate and reset faculty accounts.
- No HTTP route creates or edits a super administrator; the first one is bootstrapped from the server shell.
- Nobody changes their own role, permissions or active state.
Temporary passwords are generated server-side, returned exactly once, and force a change at first sign-in.
"""
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, EmailStr, Field, StrictBool, field_validator
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core import audit
from app.core.database import get_db
from app.core.permissions import ADMIN_PERMISSIONS, has_permission, require_admin
from app.models.role import Role
from app.models.user import User
from app.services import staff_account_service as staff

router = APIRouter(prefix='/staff-accounts', tags=['Staff accounts'])


def known_permissions(value):
    if value is not None:
        unknown = set(value) - set(ADMIN_PERMISSIONS)
        if unknown:
            raise ValueError('Unknown permissions: ' + ', '.join(sorted(unknown)))
    return value


class StaffRead(BaseModel):
    id: UUID
    full_name: str
    username: str | None
    email: str | None
    role: str
    is_active: bool
    must_change_password: bool
    permissions: list[str] | None
    last_login_at: datetime | None
    created_at: datetime


class StaffCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    full_name: str = Field(min_length=2, max_length=100)
    username: str = Field(min_length=3, max_length=50)
    role: Literal['admin', 'faculty']
    email: EmailStr | None = None
    permissions: list[str] | None = None

    @field_validator('permissions')
    @classmethod
    def known(cls, value):
        return known_permissions(value)


class StaffUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    username: str | None = Field(default=None, min_length=3, max_length=50)
    is_active: StrictBool | None = None
    role: Literal['admin', 'faculty'] | None = None
    permissions: list[str] | None = None

    @field_validator('permissions')
    @classmethod
    def known(cls, value):
        return known_permissions(value)


def view(user: User) -> StaffRead:
    return StaffRead(id=user.id, full_name=user.full_name, username=user.username, email=user.email,
                     role=user.role.name, is_active=user.is_active, must_change_password=user.must_change_password,
                     permissions=sorted(user.staff_permissions) if user.staff_permissions is not None else (
                         sorted(ADMIN_PERMISSIONS) if user.role.name == 'admin' else None),
                     last_login_at=user.last_login_at, created_at=user.created_at)


def manageable_roles(actor: User) -> set[str]:
    if actor.role.name == 'super_admin':
        return {'admin', 'faculty'}
    return {'faculty'} if has_permission(actor, 'faculty.provision') else set()


def deny(message='You do not have permission to manage this account'):
    raise HTTPException(403, message)


def load_target(db, actor, user_id) -> User:
    target = db.query(User).filter_by(id=user_id).populate_existing().with_for_update().first()
    if target is None or target.role.name not in staff.STAFF_ROLES:
        raise HTTPException(404, 'Staff account not found')
    if target.id == actor.id:
        deny('Use your own account settings to change your password; other self-changes are not allowed')
    if target.role.name not in manageable_roles(actor):
        deny()
    return target


@router.get('/permissions')
def permission_catalog(actor=Depends(require_admin)):
    return [{'name': name, 'description': text} for name, text in ADMIN_PERMISSIONS.items()]


@router.get('', response_model=list[StaffRead])
def list_staff(actor=Depends(require_admin), db: Session = Depends(get_db),
               search: str = Query('', max_length=100), role: Literal['faculty', 'admin', 'super_admin'] | None = None):
    roles = manageable_roles(actor) | ({'super_admin'} if actor.role.name == 'super_admin' else set())
    if not roles:
        deny()
    if role:
        roles &= {role}
    query = db.query(User).join(Role).filter(Role.name.in_(roles))
    term = search.strip()
    if term:
        query = query.filter(or_(User.full_name.icontains(term, autoescape=True),
                                 User.username.icontains(term, autoescape=True)))
    return [view(row) for row in query.order_by(User.created_at.desc(), User.id).limit(200)]


@router.post('', status_code=201)
def create_staff(payload: StaffCreate, actor=Depends(require_admin), db: Session = Depends(get_db)):
    if payload.role not in manageable_roles(actor):
        deny('Only a super administrator can create administrator accounts')
    if payload.role != 'admin' and payload.permissions is not None:
        raise HTTPException(422, 'Permissions apply to administrator accounts only')
    try:
        user, temporary = staff.create_staff(
            db, actor=actor, full_name=payload.full_name, username=payload.username, role_name=payload.role,
            email=payload.email, permissions=payload.permissions if payload.role == 'admin' else None)
        db.flush()
        result = {'account': view(user), 'temporary_password': temporary}
        db.commit()
    except staff.StaffAccountError as error:
        db.rollback()
        raise HTTPException(409 if 'already' in str(error) else 422, str(error)) from None
    return result


@router.patch('/{user_id}', response_model=StaffRead)
def update_staff(user_id: UUID, payload: StaffUpdate, actor=Depends(require_admin), db: Session = Depends(get_db)):
    try:
        target = load_target(db, actor, user_id)
        changes = payload.model_dump(exclude_unset=True)
        superadmin = actor.role.name == 'super_admin'
        if ('role' in changes or 'permissions' in changes) and not superadmin:
            deny('Only a super administrator can change staff roles or permissions')
        changed = {}
        if changes.get('full_name') and changes['full_name'] != target.full_name:
            target.full_name = changes['full_name']
            changed['full_name'] = True
        if changes.get('username'):
            username = staff.normalize_username(changes['username'])
            if username != target.username:
                if staff.username_taken(db, username, exclude=target.id):
                    raise HTTPException(409, 'That username is already in use.')
                target.username = username
                changed['username'] = username
        if changes.get('role') and changes['role'] != target.role.name:
            target.role = staff.role(db, changes['role'])
            if changes['role'] != 'admin':
                target.staff_permissions = None
            changed['role'] = changes['role']
        if 'permissions' in changes:
            if target.role.name != 'admin':
                raise HTTPException(422, 'Permissions apply to administrator accounts only')
            new = sorted(set(changes['permissions'])) if changes['permissions'] is not None else None
            if new != target.staff_permissions:
                target.staff_permissions = new
                changed['permissions'] = new
        if changes.get('is_active') is not None and changes['is_active'] != target.is_active:
            target.is_active = changes['is_active']
            changed['is_active'] = target.is_active
        if changed:
            if {'role', 'permissions', 'is_active', 'username'} & set(changed):
                staff.revoke_sessions(db, target.id)
            audit.record(db, actor, 'staff.updated', subject_user_id=target.id, resource_type='user',
                         resource_id=target.id, changes=changed)
        db.flush()
        output = view(target)
        db.commit()
        return output
    except staff.StaffAccountError as error:
        db.rollback()
        raise HTTPException(422, str(error)) from None
    except Exception:
        db.rollback()
        raise


@router.post('/{user_id}/reset-password')
def reset_staff_password(user_id: UUID, actor=Depends(require_admin), db: Session = Depends(get_db)):
    try:
        target = load_target(db, actor, user_id)
        temporary = staff.reset_password(db, actor=actor, user=target)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {'temporary_password': temporary, 'message': 'Share this temporary password privately. '
            'It is shown once, all existing sessions were signed out, and a new password is required at next sign-in.'}
