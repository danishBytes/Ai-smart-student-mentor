from uuid import UUID
from fastapi import APIRouter, Depends, Query
from sqlalchemy import String, func
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import require_student, require_admin, require_permission
from app.models.user import User
from app.schemas.learning_resources import LearningResourceReport, ResourceWrite, ResourceRead
from app.models.learning_resource import LearningResource, ResourceSkill
from app.models.intelligence import Assessment, AssessmentQuestion, Skill
from app.api.v1.intelligence import get_record, save, replace
from pydantic import BaseModel, Field
from app.services.learning_resource_service import recommend

router = APIRouter(tags=['Intelligence'])


@router.get('/intelligence/learning-resources', response_model=LearningResourceReport)
def learning_resources(user: User = Depends(require_student), db: Session = Depends(get_db)):
    return recommend(db, user.id)


@router.get('/learning-resources', response_model=list[ResourceRead])
def catalog(user=Depends(require_student), db: Session = Depends(get_db),
            offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    return db.query(LearningResource).filter_by(is_active=True).order_by(LearningResource.title, LearningResource.id).offset(offset).limit(limit).all()


admin = APIRouter(prefix='/admin/learning-resources', dependencies=[Depends(require_permission('content.manage'))])


@admin.get('', response_model=list[ResourceRead])
def admin_catalog(db: Session = Depends(get_db), offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)):
    return db.query(LearningResource).order_by(LearningResource.title, LearningResource.id).offset(offset).limit(limit).all()


@admin.post('', response_model=ResourceRead, status_code=201)
def create_resource(payload: ResourceWrite, db: Session = Depends(get_db)):
    return save(db, LearningResource(**payload.model_dump()))


@admin.put('/{resource_id}', response_model=ResourceRead)
def update_resource(resource_id: UUID, payload: ResourceWrite, db: Session = Depends(get_db)):
    return save(db, replace(get_record(db, LearningResource, resource_id), payload))


class SkillLinks(BaseModel):
    skill_ids: list[UUID] = Field(max_length=100)


@admin.get('/{resource_id}/skills', response_model=SkillLinks)
def resource_skills(resource_id: UUID, db: Session = Depends(get_db)):
    get_record(db, LearningResource, resource_id)
    return {'skill_ids': [r.skill_id for r in db.query(ResourceSkill).filter_by(resource_id=resource_id).order_by(ResourceSkill.skill_id).all()]}


@admin.put('/{resource_id}/skills', response_model=SkillLinks)
def set_resource_skills(resource_id: UUID, payload: SkillLinks, db: Session = Depends(get_db)):
    # Serialize replacements and validate every target before deleting any links.
    get_record(db, LearningResource, resource_id)
    db.query(LearningResource).filter_by(id=resource_id).with_for_update().one()
    ids = sorted(set(payload.skill_ids), key=str)
    for skill_id in ids:
        get_record(db, Skill, skill_id)
    db.query(ResourceSkill).filter_by(resource_id=resource_id).delete()
    db.add_all([ResourceSkill(resource_id=resource_id, skill_id=skill_id) for skill_id in ids])
    db.commit()
    return {'skill_ids': ids}


router.include_router(admin)


# ---------------------------------------------------------------- public catalog (no sign-in)

@router.get('/public/catalog', tags=['Public catalog'])
def public_catalog(db: Session = Depends(get_db)):
    """Active catalog entries for the public Resources page. Catalog data only; never learner data.
    Answer keys are not included."""
    skills = {row.id: row for row in db.query(Skill).filter_by(is_active=True)}
    links = {}
    for link in db.query(ResourceSkill).filter(ResourceSkill.skill_id.in_(list(skills) or [None])):
        links.setdefault(link.resource_id, []).append(link.skill_id)
    resources = []
    for row in db.query(LearningResource).filter_by(is_active=True).order_by(LearningResource.title).limit(500):
        linked = [skills[s] for s in links.get(row.id, []) if s in skills]
        resources.append(dict(id=row.id, title=row.title, description=row.description, url=row.url,
                              resource_type=row.resource_type, difficulty=row.difficulty,
                              estimated_duration_minutes=row.estimated_duration_minutes, access=row.access,
                              cost_information=row.cost_information,
                              skills=[s.name for s in linked], categories=sorted({s.category for s in linked})))
    counts = dict(db.query(AssessmentQuestion.assessment_id, func.count()).group_by(AssessmentQuestion.assessment_id))
    question_skill = dict(db.query(AssessmentQuestion.assessment_id, func.min(AssessmentQuestion.skill_id.cast(String)))
                          .group_by(AssessmentQuestion.assessment_id))
    assessments = []
    for row in db.query(Assessment).filter_by(is_active=True).order_by(Assessment.category, Assessment.title):
        if not counts.get(row.id):
            continue
        skill = next((s for s in skills.values() if str(s.id) == question_skill.get(row.id)), None)
        assessments.append(dict(id=row.id, title=row.title, description=row.description, category=row.category,
                                difficulty=row.difficulty, question_count=counts[row.id], skill=skill.name if skill else None))
    categories = sorted({s.category for s in skills.values()})
    return {'categories': categories, 'resources': resources, 'assessments': assessments}
