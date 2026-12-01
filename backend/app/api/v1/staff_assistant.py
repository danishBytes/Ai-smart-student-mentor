"""Staff AI Assistant endpoints (faculty, administrators, super administrators only)."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core import rate_limit
from app.core.database import get_db
from app.core.permissions import require_staff
from app.services import staff_assistant

router = APIRouter(prefix='/staff/assistant', tags=['Staff assistant'])


class Ask(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    question: str = Field(min_length=2, max_length=1000)
    language: Literal['en', 'hi', 'hinglish'] | None = None


class Prepare(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    kind: Literal['document.verify', 'document.reject', 'institution.verify', 'institution.reject',
                  'account.activate', 'account.deactivate']
    target_id: UUID
    reason: str | None = Field(default=None, max_length=1000)


class Confirm(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirm_token: str = Field(min_length=20, max_length=2000)
    confirm: Literal[True]


@router.get('/capabilities')
def capabilities(user=Depends(require_staff)):
    return staff_assistant.capabilities(user)


@router.post('/ask')
def ask(payload: Ask, user=Depends(require_staff), db: Session = Depends(get_db)):
    rate_limit.enforce('staff_assistant.ask', user.id, limit=20, window=60)
    try:
        result = staff_assistant.ask(db, user, payload.question, payload.language)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


@router.post('/actions/prepare')
def prepare(payload: Prepare, user=Depends(require_staff), db: Session = Depends(get_db)):
    rate_limit.enforce('staff_assistant.action', user.id, limit=30, window=60)
    try:
        result = staff_assistant.prepare_action(db, user, payload.kind, payload.target_id, payload.reason)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


@router.post('/actions/confirm')
def confirm(payload: Confirm, user=Depends(require_staff), db: Session = Depends(get_db)):
    rate_limit.enforce('staff_assistant.action', user.id, limit=30, window=60)
    try:
        result = staff_assistant.confirm_action(db, user, payload.confirm_token)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
