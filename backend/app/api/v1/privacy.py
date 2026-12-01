"""Student data rights: export everything held about me, and delete my account."""
import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core import rate_limit
from app.core.database import get_db
from app.core.permissions import require_student
from app.core.security import verify_password
from app.services import privacy_service

router = APIRouter(tags=['Privacy'])
CONFIRMATION = 'DELETE MY ACCOUNT'


@router.get('/users/me/export')
def export_my_data(request: Request, user=Depends(require_student), db: Session = Depends(get_db)):
    rate_limit.enforce('data-export', str(user.id), limit=5, window=3600)
    data = privacy_service.export(db, user)
    db.commit()
    return Response(content=json.dumps(jsonable_encoder(data), ensure_ascii=False, indent=2),
                    media_type='application/json', headers={
                        'Content-Disposition': 'attachment; filename="trialshopy-my-data.json"',
                        'Cache-Control': 'no-store'})


class DeleteAccount(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirmation: str = Field(max_length=40)
    password: str | None = Field(default=None, max_length=128)


@router.post('/users/me/delete-account', status_code=204)
def delete_my_account(payload: DeleteAccount, request: Request, user=Depends(require_student),
                      db: Session = Depends(get_db)):
    """Irreversible. Password accounts must re-enter the password; all accounts must type the confirmation."""
    rate_limit.check('account-delete', str(user.id), limit=5, window=900)
    if payload.confirmation != CONFIRMATION:
        raise HTTPException(422, f'Type "{CONFIRMATION}" to confirm')
    if user.hashed_password and not (payload.password and verify_password(payload.password, user.hashed_password)):
        rate_limit.hit('account-delete', str(user.id), limit=5, window=900)
        raise HTTPException(403, 'Password is incorrect')
    try:
        privacy_service.delete_account(db, user)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return Response(status_code=204)
