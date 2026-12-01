"""Catalog management, owned intelligence records and assessment execution."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import require_admin, require_permission, require_student
from app.core.security import get_current_user
from app.models.user import User
from app.models import intelligence as m
from app.schemas import intelligence as s
from app.services import assessment_service
from app.services import skill_gap_service
from app.schemas.skill_gaps import SkillGapReport
from app.services import career_recommendation_service
from app.schemas.career_recommendations import CareerRecommendationReport

router = APIRouter(tags=['Intelligence'], dependencies=[Depends(get_current_user)])
admin = APIRouter(prefix='/admin', tags=['Intelligence administration'], dependencies=[Depends(require_permission('content.manage'))])


def get_record(db, model, record_id, **filters):
    record = db.query(model).filter_by(id=record_id, **filters).first()
    if record is None:
        raise HTTPException(404, 'Record not found')
    return record


def save(db, record):
    db.add(record)
    try:
        db.commit()
        db.refresh(record)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Duplicate record or invalid relationship/constraint') from None
    except Exception:
        db.rollback()
        raise
    return record


def replace(record, payload):
    for key, value in payload.model_dump().items():
        setattr(record, key, value)
    return record


# The catalog resources share identical CRUD and pagination semantics.
def register_catalog(path, model, write_schema, read_schema):
    def listing(db: Session = Depends(get_db), offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
        return db.query(model).filter_by(is_active=True).order_by(model.id).offset(offset).limit(limit).all()

    def admin_listing(db: Session = Depends(get_db), offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
        return db.query(model).order_by(model.id).offset(offset).limit(limit).all()

    def create(payload: write_schema, db: Session = Depends(get_db)):
        return save(db, model(**payload.model_dump()))

    def update(record_id: UUID, payload: write_schema, db: Session = Depends(get_db)):
        record = get_record(db, model, record_id)
        return save(db, replace(record, payload))

    router.add_api_route(path, listing, methods=['GET'], response_model=list[read_schema], name=f'list_{model.__tablename__}')
    admin.add_api_route(path, admin_listing, methods=['GET'], response_model=list[read_schema], name=f'admin_list_{model.__tablename__}')
    admin.add_api_route(path, create, methods=['POST'], response_model=read_schema, status_code=201, name=f'create_{model.__tablename__}')
    admin.add_api_route(path + '/{record_id}', update, methods=['PUT'], response_model=read_schema, name=f'update_{model.__tablename__}')


register_catalog('/skills', m.Skill, s.SkillWrite, s.SkillRead)
register_catalog('/careers', m.CareerRole, s.CatalogWrite, s.CareerRead)
register_catalog('/assessments', m.Assessment, s.AssessmentWrite, s.AssessmentRead)


@admin.get('/careers/{career_id}', response_model=s.CareerDetail)
def admin_career_detail(career_id: UUID, db: Session = Depends(get_db)):
    return get_record(db, m.CareerRole, career_id)


@router.get('/careers/{career_id}', response_model=s.CareerDetail)
def career_detail(career_id: UUID, db: Session = Depends(get_db)):
    return get_record(db, m.CareerRole, career_id, is_active=True)


@router.get('/assessments/{assessment_id}', response_model=s.AssessmentDetail)
def assessment_detail(assessment_id: UUID, db: Session = Depends(get_db)):
    return get_record(db, m.Assessment, assessment_id, is_active=True)


@admin.post('/careers/{career_id}/requirements', response_model=s.RequirementRead, status_code=201)
def create_requirement(career_id: UUID, payload: s.RequirementWrite, db: Session = Depends(get_db)):
    get_record(db, m.CareerRole, career_id)
    get_record(db, m.Skill, payload.skill_id)
    return save(db, m.CareerSkillRequirement(career_role_id=career_id, **payload.model_dump()))


@admin.put('/careers/{career_id}/requirements/{requirement_id}', response_model=s.RequirementRead)
def update_requirement(career_id: UUID, requirement_id: UUID, payload: s.RequirementWrite, db: Session = Depends(get_db)):
    record = get_record(db, m.CareerSkillRequirement, requirement_id, career_role_id=career_id)
    get_record(db, m.Skill, payload.skill_id)
    return save(db, replace(record, payload))


@admin.delete('/careers/{career_id}/requirements/{requirement_id}', status_code=204)
def delete_requirement(career_id: UUID, requirement_id: UUID, db: Session = Depends(get_db)):
    record = get_record(db, m.CareerSkillRequirement, requirement_id, career_role_id=career_id)
    db.delete(record)
    db.commit()


def editable_assessment(db, assessment_id):
    # Future attempt writers must acquire the same parent lock.
    record = db.query(m.Assessment).filter_by(id=assessment_id).with_for_update().first()
    if record is None:
        raise HTTPException(404, 'Record not found')
    if db.query(m.AssessmentAttempt.id).filter_by(assessment_id=assessment_id).first():
        raise HTTPException(409, 'Questions are immutable after the first attempt; create a new assessment')
    return record


@admin.get('/assessments/{assessment_id}/questions', response_model=list[s.QuestionAdmin])
def admin_questions(assessment_id: UUID, db: Session = Depends(get_db)):
    return get_record(db, m.Assessment, assessment_id).questions


@admin.post('/assessments/{assessment_id}/questions', response_model=s.QuestionAdmin, status_code=201)
def create_question(assessment_id: UUID, payload: s.QuestionWrite, db: Session = Depends(get_db)):
    editable_assessment(db, assessment_id)
    get_record(db, m.Skill, payload.skill_id)
    return save(db, m.AssessmentQuestion(assessment_id=assessment_id, **payload.model_dump()))


@admin.put('/assessments/{assessment_id}/questions/{question_id}', response_model=s.QuestionAdmin)
def update_question(assessment_id: UUID, question_id: UUID, payload: s.QuestionWrite, db: Session = Depends(get_db)):
    editable_assessment(db, assessment_id)
    record = get_record(db, m.AssessmentQuestion, question_id, assessment_id=assessment_id)
    get_record(db, m.Skill, payload.skill_id)
    return save(db, replace(record, payload))


@admin.delete('/assessments/{assessment_id}/questions/{question_id}', status_code=204)
def delete_question(assessment_id: UUID, question_id: UUID, db: Session = Depends(get_db)):
    editable_assessment(db, assessment_id)
    db.delete(get_record(db, m.AssessmentQuestion, question_id, assessment_id=assessment_id))
    db.commit()


@router.get('/users/me/assessment-attempts', response_model=list[s.AttemptRead])
def own_attempts(user: User = Depends(require_student), db: Session = Depends(get_db), offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    return db.query(m.AssessmentAttempt).filter_by(user_id=user.id).order_by(m.AssessmentAttempt.started_at.desc(), m.AssessmentAttempt.id).offset(offset).limit(limit).all()


@router.get('/users/me/assessment-attempts/{attempt_id}', response_model=s.AttemptExecution)
def own_attempt(attempt_id: UUID, user: User = Depends(require_student), db: Session = Depends(get_db)):
    return assessment_service.execution(db, assessment_service.owned_attempt(db, attempt_id, user.id))


@router.post('/assessments/{assessment_id}/attempts', response_model=s.AttemptExecution, status_code=201)
def start_assessment(assessment_id: UUID, user: User = Depends(require_student), db: Session = Depends(get_db)):
    return assessment_service.start(db, assessment_id, user.id)


@router.post('/users/me/assessment-attempts/{attempt_id}/submit', response_model=s.AttemptResult)
def submit_assessment(attempt_id: UUID, payload: s.AttemptSubmit, user: User = Depends(require_student), db: Session = Depends(get_db)):
    return assessment_service.submit(db, attempt_id, user.id, payload)


@router.put('/users/me/assessment-attempts/{attempt_id}/draft', response_model=s.AttemptExecution)
def save_assessment_draft(attempt_id: UUID, payload: s.AttemptDraft, user: User = Depends(require_student), db: Session = Depends(get_db)):
    return assessment_service.save_draft(db, attempt_id, user.id, payload)


@router.get('/users/me/assessment-attempts/{attempt_id}/result', response_model=s.AttemptResult)
def assessment_result(attempt_id: UUID, user: User = Depends(require_student), db: Session = Depends(get_db)):
    return assessment_service.result(db, assessment_service.owned_attempt(db, attempt_id, user.id))


@router.get('/users/me/skill-evidence', response_model=list[s.EvidenceRead])
def own_evidence(user: User = Depends(require_student), db: Session = Depends(get_db), offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    return db.query(m.StudentSkillEvidence).filter_by(user_id=user.id).order_by(m.StudentSkillEvidence.recorded_at.desc(), m.StudentSkillEvidence.id).offset(offset).limit(limit).all()


@router.get('/users/me/skill-evidence/{evidence_id}', response_model=s.EvidenceRead)
def own_evidence_detail(evidence_id: UUID, user: User = Depends(require_student), db: Session = Depends(get_db)):
    return get_record(db, m.StudentSkillEvidence, evidence_id, user_id=user.id)


@router.get('/intelligence/skill-gaps', response_model=SkillGapReport)
def skill_gaps(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return skill_gap_service.analyze(db, user.id)


@router.get('/intelligence/career-recommendations', response_model=CareerRecommendationReport)
def career_recommendations(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return career_recommendation_service.recommend(db, user.id)


router.include_router(admin)
