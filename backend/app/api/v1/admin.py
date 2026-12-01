from datetime import datetime, timezone
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.permissions import require_admin, require_permission
from app.core.database import get_db
from app.models.user import User
from app.models.role import Role
from app.models.refresh_session import RefreshSession
from app.models.intelligence import Assessment, AssessmentAttempt, Skill, CareerRole
from app.models.learning_resource import LearningResource

router = APIRouter(
    prefix="/admin",
    tags=["Admin"]
)


@router.get("/dashboard")
def admin_dashboard(
    current_user: User = Depends(require_admin), db: Session = Depends(get_db)
):
    return {
        "message": "Admin access granted",
        "admin": current_user.full_name,
        "role": current_user.role.name,
        "counts": {
            "students": db.query(User).join(Role).filter(Role.name == 'student').count(),
            "active_students": db.query(User).join(Role).filter(Role.name == 'student', User.is_active.is_(True)).count(),
            "completed_attempts": db.query(AssessmentAttempt).filter_by(status='completed').count(),
            "skills": db.query(Skill).filter_by(is_active=True).count(),
            "careers": db.query(CareerRole).filter_by(is_active=True).count(),
            "assessments": db.query(Assessment).filter_by(is_active=True).count(),
            "resources": db.query(LearningResource).filter_by(is_active=True).count(),
        },
    }


class AccountRead(BaseModel):
    id: UUID
    full_name: str
    email: str | None
    role: str
    is_active: bool
    is_verified: bool
    created_at: datetime


class AccountUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    is_active: StrictBool | None = None
    role: Literal['student', 'faculty', 'admin'] | None = None


def account(row):
    return AccountRead(id=row.id, full_name=row.full_name, email=row.email,
                       role=row.role.name, is_active=row.is_active,
                       is_verified=row.is_verified, created_at=row.created_at)


@router.get('/users', response_model=list[AccountRead])
def users(current_user=Depends(require_permission('learners.manage')), db: Session = Depends(get_db),
          search: str = Query('', max_length=200), offset: int = Query(0, ge=0),
          limit: int = Query(50, ge=1, le=100)):
    query = db.query(User).join(Role)
    if current_user.role.name != 'super_admin':
        query = query.filter(Role.name == 'student')
    if search.strip():
        query = query.filter(or_(User.full_name.icontains(search.strip(), autoescape=True),
                                 User.email.icontains(search.strip(), autoescape=True)))
    return [account(row) for row in query.order_by(User.created_at.desc(), User.id).offset(offset).limit(limit)]


@router.patch('/users/{user_id}', response_model=AccountRead)
def update_account(user_id: UUID, payload: AccountUpdate, current_user=Depends(require_permission('learners.manage')), db: Session = Depends(get_db)):
    try:
        # Role rows serialize account access changes, including simultaneous demotions.
        db.query(Role).order_by(Role.id).with_for_update().all()
        actor = db.query(User).filter_by(id=current_user.id).populate_existing().one()
        db.refresh(actor, ['role'])
        if not actor.is_active or actor.role.name not in ('admin', 'super_admin'):
            raise HTTPException(403, 'Administrator access required')
        row = db.query(User).filter_by(id=user_id).populate_existing().with_for_update().first()
        if row is None:
            raise HTTPException(404, 'Account not found')
        if row.id == actor.id or row.role.name == 'super_admin':
            raise HTTPException(403, 'Self changes and super administrator changes are not allowed here')
        if actor.role.name != 'super_admin' and (row.role.name != 'student' or payload.role is not None):
            raise HTTPException(403, 'Only super administrators can change staff access or roles')
        changed = False
        if payload.role is not None and row.role.name != payload.role:
            role = db.query(Role).filter_by(name=payload.role).first()
            if role is None:
                raise HTTPException(409, 'Requested role is not configured')
            row.role = role
            changed = True
        if payload.is_active is not None and row.is_active != payload.is_active:
            row.is_active = payload.is_active
            changed = True
        if changed:
            db.query(RefreshSession).filter_by(user_id=row.id, revoked_at=None).update(
                {'revoked_at': datetime.now(timezone.utc)})
        db.flush()
        output = account(row)
        db.commit()
        return output
    except Exception:
        db.rollback()
        raise
