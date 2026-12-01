from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_student
from app.models.learning_progress import LearningRoadmap
from app.models.user import User
from app.schemas.learning_progress import (
    CompletionWrite, MilestoneWrite, ProgressRead, ProgressSummary, ProgressWrite, RoadmapRead,
)
from app.services import learning_progress_service as service

router = APIRouter(prefix='/learning-progress', tags=['Learning progress'])


@router.post('/roadmaps', response_model=RoadmapRead)
def generate(user: User = Depends(require_student), db: Session = Depends(get_db)):
    roadmap = service.ensure_active(db, user.id, create=True)
    result = service.render(db, roadmap)
    db.commit()
    return result


@router.get('/roadmaps/active', response_model=RoadmapRead | None)
def active(user: User = Depends(require_student), db: Session = Depends(get_db)):
    roadmap = service.ensure_active(db, user.id)
    result = service.render(db, roadmap) if roadmap else None
    db.commit()
    return result


@router.get('/roadmaps/history', response_model=list[RoadmapRead])
def history(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
            user: User = Depends(require_student), db: Session = Depends(get_db)):
    rows = db.query(LearningRoadmap).filter_by(user_id=user.id, is_active=False).order_by(
        LearningRoadmap.version.desc()).offset(offset).limit(limit).all()
    return [service.render(db, row) for row in rows]


@router.get('/roadmaps/{roadmap_id}', response_model=RoadmapRead)
def detail(roadmap_id: UUID, user: User = Depends(require_student), db: Session = Depends(get_db)):
    return service.render(db, service.owned_roadmap(db, user.id, roadmap_id))


@router.patch('/milestones/{milestone_id}', response_model=RoadmapRead)
def milestone(milestone_id: UUID, payload: MilestoneWrite,
              user: User = Depends(require_student), db: Session = Depends(get_db)):
    result = service.update_milestone(db, user.id, milestone_id, payload.status)
    db.commit()
    return result


@router.put('/milestones/{milestone_id}/resources/{resource_id}', response_model=ProgressRead)
def resource_progress(milestone_id: UUID, resource_id: UUID, payload: ProgressWrite,
                      user: User = Depends(require_student), db: Session = Depends(get_db)):
    result = service.record_resource(db, user.id, milestone_id, resource_id, payload)
    db.commit()
    return result


@router.post('/milestones/{milestone_id}/resources/{resource_id}/complete', response_model=ProgressRead)
def resource_complete(milestone_id: UUID, resource_id: UUID, payload: CompletionWrite,
                      user: User = Depends(require_student), db: Session = Depends(get_db)):
    result = service.record_resource(db, user.id, milestone_id, resource_id, payload, complete=True)
    db.commit()
    return result


@router.get('/summary', response_model=ProgressSummary)
def summary(user: User = Depends(require_student), db: Session = Depends(get_db)):
    result = service.summary(db, user.id)
    db.commit()
    return result
