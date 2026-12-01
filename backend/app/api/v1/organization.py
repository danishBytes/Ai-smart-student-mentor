"""Institution configuration, departments, faculty scoping and kiosk device monitoring."""
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import audit, rate_limit
from app.core.database import get_db
from app.core.permissions import require_admin, require_permission, require_staff
from app.models.organization import Department, FacultyDepartment, KioskDevice
from app.models.student_profile import StudentProfile
from app.models.user import User
from app.services import scope_service

router = APIRouter(tags=['Institution and kiosks'])


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


def blank_to_none(value):
    return value or None


# --------------------------------------------------------------------------- institution settings

class InstitutionWrite(Strict):
    name: str = Field(min_length=2, max_length=200)
    short_name: str | None = Field(default=None, max_length=40)
    support_contact: str | None = Field(default=None, max_length=200)
    privacy_contact: str | None = Field(default=None, max_length=200)
    kiosk_idle_seconds: int = Field(default=90, ge=30, le=600, strict=True)
    aggregate_min_group_size: int = Field(default=5, ge=5, le=100, strict=True)

    _blank = field_validator('short_name', 'support_contact', 'privacy_contact')(blank_to_none)


def institution_view(row):
    return dict(name=row.name, short_name=row.short_name, support_contact=row.support_contact,
                privacy_contact=row.privacy_contact, kiosk_idle_seconds=row.kiosk_idle_seconds,
                aggregate_min_group_size=row.aggregate_min_group_size, updated_at=row.updated_at)


@router.get('/institution')
def public_institution(db: Session = Depends(get_db)):
    """Public, non-personal configuration used by the kiosk and website."""
    row = scope_service.settings(db)
    db.commit()
    return dict(name=row.name, short_name=row.short_name, support_contact=row.support_contact,
                privacy_contact=row.privacy_contact, kiosk_idle_seconds=row.kiosk_idle_seconds)


@router.get('/admin/institution')
def get_institution(user=Depends(require_permission('institution.manage')), db: Session = Depends(get_db)):
    row = scope_service.settings(db)
    db.commit()
    return institution_view(row)


@router.put('/admin/institution')
def put_institution(payload: InstitutionWrite, user=Depends(require_permission('institution.manage')), db: Session = Depends(get_db)):
    row = scope_service.settings(db)
    changed = sorted(k for k, v in payload.model_dump().items() if getattr(row, k) != v)
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    row.updated_at = datetime.now(timezone.utc)
    row.updated_by_id = user.id
    audit.record(db, user, 'institution.updated', resource_type='institution_settings', resource_id=1, fields=changed)
    db.commit()
    return institution_view(row)


# --------------------------------------------------------------------------- departments

class DepartmentWrite(Strict):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=200)
    is_active: bool = True

    @field_validator('code')
    @classmethod
    def valid_code(cls, value):
        value = value.upper()
        if not re.fullmatch(r'[A-Z0-9][A-Z0-9-]{1,19}', value):
            raise ValueError('Use 2-20 letters, digits or hyphens')
        return value


def department_view(row, db=None):
    data = dict(id=row.id, code=row.code, name=row.name, is_active=row.is_active)
    if db is not None:
        data.update(students=db.query(StudentProfile).filter_by(department_id=row.id).count(),
                    faculty=db.query(FacultyDepartment).filter_by(department_id=row.id).count())
    return data


@router.get('/admin/departments')
def list_departments(user=Depends(require_staff), db: Session = Depends(get_db)):
    """Administrators see every department; faculty see only their own."""
    admin = scope_service.is_admin(user)
    return [department_view(d, db if admin else None) for d in scope_service.departments_of(db, user)]


@router.post('/admin/departments', status_code=201)
def create_department(payload: DepartmentWrite, user=Depends(require_permission('institution.manage')), db: Session = Depends(get_db)):
    if db.query(Department).filter_by(code=payload.code).first():
        raise HTTPException(409, 'A department with this code already exists')
    row = Department(**payload.model_dump())
    db.add(row)
    db.flush()
    audit.record(db, user, 'department.created', resource_type='department', resource_id=row.id, code=row.code)
    db.commit()
    return department_view(row, db)


@router.put('/admin/departments/{department_id}')
def update_department(department_id: UUID, payload: DepartmentWrite, user=Depends(require_permission('institution.manage')),
                      db: Session = Depends(get_db)):
    row = db.get(Department, department_id)
    if row is None:
        raise HTTPException(404, 'Department not found')
    clash = db.query(Department).filter(Department.code == payload.code, Department.id != row.id).first()
    if clash:
        raise HTTPException(409, 'A department with this code already exists')
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    audit.record(db, user, 'department.updated', resource_type='department', resource_id=row.id, code=row.code,
                 is_active=row.is_active)
    db.commit()
    return department_view(row, db)


# --------------------------------------------------------------------------- faculty and student scoping

class FacultyDepartmentsWrite(Strict):
    department_ids: list[UUID] = Field(default_factory=list, max_length=50)


def faculty_view(db, user):
    departments = db.query(Department).join(FacultyDepartment, FacultyDepartment.department_id == Department.id).filter(
        FacultyDepartment.user_id == user.id).order_by(Department.code).all()
    return dict(id=user.id, full_name=user.full_name, email=user.email, is_active=user.is_active,
                departments=[dict(id=d.id, code=d.code, name=d.name) for d in departments])


@router.get('/admin/faculty')
def list_faculty(user=Depends(require_permission('institution.manage')), db: Session = Depends(get_db)):
    from app.models.role import Role
    rows = db.query(User).join(Role).filter(Role.name == 'faculty').order_by(User.full_name, User.id).limit(500).all()
    return [faculty_view(db, row) for row in rows]


@router.put('/admin/faculty/{user_id}/departments')
def set_faculty_departments(user_id: UUID, payload: FacultyDepartmentsWrite, user=Depends(require_permission('institution.manage')),
                            db: Session = Depends(get_db)):
    member = db.query(User).filter_by(id=user_id).with_for_update().first()
    if member is None or member.role is None or member.role.name != 'faculty':
        raise HTTPException(404, 'Faculty member not found')
    wanted = set(payload.department_ids)
    found = {d.id for d in db.query(Department).filter(Department.id.in_(wanted))} if wanted else set()
    if found != wanted:
        raise HTTPException(422, 'Unknown department')
    current = {row.department_id: row for row in db.query(FacultyDepartment).filter_by(user_id=member.id)}
    for department_id, row in current.items():
        if department_id not in wanted:
            db.delete(row)
    for department_id in wanted - set(current):
        db.add(FacultyDepartment(user_id=member.id, department_id=department_id))
    audit.record(db, user, 'faculty.scope_updated', subject_user_id=member.id, resource_type='faculty_departments',
                 resource_id=member.id, departments=sorted(str(d) for d in wanted))
    db.commit()
    return faculty_view(db, member)


class StudentDepartmentWrite(Strict):
    department_id: UUID | None = None


@router.put('/admin/students/{user_id}/department')
def set_student_department(user_id: UUID, payload: StudentDepartmentWrite, user=Depends(require_permission('learners.manage')),
                           db: Session = Depends(get_db)):
    student = db.query(User).filter_by(id=user_id).first()
    if student is None or student.role is None or student.role.name != 'student':
        raise HTTPException(404, 'Student not found')
    profile = db.query(StudentProfile).filter_by(user_id=user_id).with_for_update().first()
    if profile is None:
        raise HTTPException(409, 'The student has not started a profile yet')
    if payload.department_id is not None and db.get(Department, payload.department_id) is None:
        raise HTTPException(422, 'Unknown department')
    profile.department_id = payload.department_id
    audit.record(db, user, 'student.department_set', subject_user_id=user_id, resource_type='student_profile',
                 resource_id=profile.id, department_id=str(payload.department_id) if payload.department_id else None)
    db.commit()
    return dict(user_id=user_id, department_id=profile.department_id)


@router.get('/staff/me/scope')
def my_scope(user=Depends(require_staff), db: Session = Depends(get_db)):
    admin = scope_service.is_admin(user)
    return dict(role=user.role.name, unrestricted=admin,
                departments=[department_view(d) for d in scope_service.departments_of(db, user)],
                note='Administrators see every department.' if admin else
                'You see support requests and aggregates only for the departments assigned to you, '
                'plus requests assigned to you.')


# --------------------------------------------------------------------------- kiosk devices

ONLINE_SECONDS, STALE_SECONDS = 180, 900


def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


class KioskWrite(Strict):
    name: str = Field(min_length=2, max_length=100)
    location: str | None = Field(default=None, max_length=200)

    _blank = field_validator('location')(blank_to_none)


class KioskHeartbeat(Strict):
    app_version: str = Field(max_length=40, pattern=r'^[A-Za-z0-9._+-]+$')
    session_active: bool
    language: Literal['en', 'hi']
    speech_recognition: bool
    speech_synthesis: bool
    online: bool = True
    screen: str | None = Field(default=None, max_length=20, pattern=r'^\d{2,5}x\d{2,5}$')
    errors_since_last: int = Field(default=0, ge=0, le=10000, strict=True)
    last_error_code: str | None = Field(default=None, max_length=60, pattern=r'^[a-z0-9_.:-]+$')
    uptime_seconds: int | None = Field(default=None, ge=0, le=10 ** 8, strict=True)


def kiosk_status(row, now=None):
    now = now or datetime.now(timezone.utc)
    if not row.is_active:
        return 'deactivated'
    if row.last_heartbeat_at is None:
        return 'never_seen'
    age = (now - row.last_heartbeat_at).total_seconds()
    if age <= ONLINE_SECONDS:
        return 'degraded' if (row.last_status or {}).get('errors_since_last') else 'online'
    return 'stale' if age <= STALE_SECONDS else 'offline'


def kiosk_view(row):
    return dict(id=row.id, name=row.name, location=row.location, is_active=row.is_active, status=kiosk_status(row),
                last_heartbeat_at=row.last_heartbeat_at, last_status=row.last_status, heartbeat_count=row.heartbeat_count,
                created_at=row.created_at)


@router.get('/admin/kiosks')
def list_kiosks(user=Depends(require_permission('institution.manage')), db: Session = Depends(get_db)):
    rows = db.query(KioskDevice).order_by(KioskDevice.name, KioskDevice.id).limit(500).all()
    views = [kiosk_view(r) for r in rows]
    counts = {}
    for view in views:
        counts[view['status']] = counts.get(view['status'], 0) + 1
    return dict(devices=views, counts=counts, thresholds=dict(online_seconds=ONLINE_SECONDS, stale_seconds=STALE_SECONDS))


def issue_token(row):
    token = 'kd_' + secrets.token_urlsafe(32)
    row.token_hash = token_digest(token)
    return token


@router.post('/admin/kiosks', status_code=201)
def register_kiosk(payload: KioskWrite, user=Depends(require_permission('institution.manage')), db: Session = Depends(get_db)):
    row = KioskDevice(name=payload.name, location=payload.location, registered_by_id=user.id, token_hash='')
    token = issue_token(row)
    db.add(row)
    db.flush()
    audit.record(db, user, 'kiosk.registered', resource_type='kiosk_device', resource_id=row.id)
    db.commit()
    return {**kiosk_view(row), 'device_token': token,
            'notice': 'Shown once. Open /kiosk#device=<token> on the kiosk to store it there.'}


@router.post('/admin/kiosks/{device_id}/rotate-token')
def rotate_kiosk_token(device_id: UUID, user=Depends(require_permission('institution.manage')), db: Session = Depends(get_db)):
    row = db.get(KioskDevice, device_id)
    if row is None:
        raise HTTPException(404, 'Kiosk not found')
    token = issue_token(row)
    audit.record(db, user, 'kiosk.token_rotated', resource_type='kiosk_device', resource_id=row.id)
    db.commit()
    return {**kiosk_view(row), 'device_token': token}


class KioskUpdate(Strict):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    location: str | None = Field(default=None, max_length=200)
    is_active: bool | None = None


@router.patch('/admin/kiosks/{device_id}')
def update_kiosk(device_id: UUID, payload: KioskUpdate, user=Depends(require_permission('institution.manage')), db: Session = Depends(get_db)):
    row = db.get(KioskDevice, device_id)
    if row is None:
        raise HTTPException(404, 'Kiosk not found')
    for key, value in payload.model_dump(exclude_unset=True).items():
        if key == 'name' and value is None:
            continue
        setattr(row, key, value or None if key == 'location' else value)
    audit.record(db, user, 'kiosk.updated', resource_type='kiosk_device', resource_id=row.id, is_active=row.is_active)
    db.commit()
    return kiosk_view(row)


@router.post('/kiosk/heartbeat')
def kiosk_heartbeat(payload: KioskHeartbeat, request: Request, db: Session = Depends(get_db),
                    x_kiosk_token: str | None = Header(default=None, max_length=100)):
    """Operational status only: never student identity, answers or audio."""
    rate_limit.enforce('kiosk-heartbeat-ip', rate_limit.client_ip(request), limit=120, window=60)
    if not x_kiosk_token or not 20 <= len(x_kiosk_token) <= 100:
        raise HTTPException(401, 'Unknown kiosk device')
    row = db.query(KioskDevice).filter_by(token_hash=token_digest(x_kiosk_token)).with_for_update().first()
    if row is None or not row.is_active:
        raise HTTPException(401, 'Unknown kiosk device')
    rate_limit.enforce('kiosk-heartbeat', str(row.id), limit=6, window=60)
    row.last_heartbeat_at = datetime.now(timezone.utc)
    row.last_status = payload.model_dump()
    row.heartbeat_count += 1
    idle = scope_service.settings(db).kiosk_idle_seconds
    db.commit()
    return dict(status='ok', next_heartbeat_seconds=60, kiosk_idle_seconds=idle)
