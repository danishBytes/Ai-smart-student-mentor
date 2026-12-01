"""Practical evidence submission and scoped, audited staff decisions."""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.orm import Session
from app.core import audit
from app.core.database import get_db
from app.core.permissions import require_permission, require_student
from app.models.intelligence import Skill
from app.models.skill_practice import SkillPracticeEvidence
from app.models.user import User
from app.services import learner_service, skill_gap_service
from app.api.v1.portfolio import safe_url

router = APIRouter(tags=['Practical skill evidence'])
reviewer = require_permission('academic.verify', faculty=True)


class Submission(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    skill_id: UUID
    source: Literal['coding', 'project']
    difficulty: Literal['beginner', 'intermediate', 'advanced']
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=20, max_length=20000)
    url: str | None = Field(default=None, max_length=2048)
    _url = field_validator('url')(safe_url)


class Decision(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    status: Literal['approved', 'rejected']
    review_note: str = Field(min_length=10, max_length=4000)
    tests_passed: int | None = Field(default=None, ge=0, le=100000, strict=True)
    tests_total: int | None = Field(default=None, ge=1, le=100000, strict=True)

    @model_validator(mode='after')
    def test_counts(self):
        if (self.tests_passed is None) != (self.tests_total is None):
            raise ValueError('Supply both test counts or neither')
        if self.tests_total is not None and self.tests_passed > self.tests_total:
            raise ValueError('Passed tests cannot exceed total tests')
        return self


def view(row, db):
    student, skill = db.get(User, row.user_id), db.get(Skill, row.skill_id)
    return {key: getattr(row, key) for key in ('id', 'user_id', 'skill_id', 'source', 'difficulty', 'title',
            'description', 'url', 'status', 'tests_passed', 'tests_total', 'review_note', 'reviewer_id',
            'reviewed_at', 'created_at', 'rubric_version')} | {
                'student_name': student.full_name, 'skill_name': skill.name}


@router.get('/users/me/practical-evidence')
def mine(user=Depends(require_student), db: Session = Depends(get_db)):
    return [view(r, db) for r in db.query(SkillPracticeEvidence).filter_by(user_id=user.id)
            .order_by(SkillPracticeEvidence.created_at.desc()).limit(200)]


@router.post('/users/me/practical-evidence', status_code=201)
def submit(payload: Submission, user=Depends(require_student), db: Session = Depends(get_db)):
    skill = db.get(Skill, payload.skill_id)
    if skill is None or not skill.is_active:
        raise HTTPException(404, 'Active skill not found')
    row = SkillPracticeEvidence(user_id=user.id, **payload.model_dump())
    db.add(row)
    db.flush()
    audit.record(db, user, 'skill_practice.submitted', subject_user_id=user.id,
                 resource_type='skill_practice', resource_id=row.id, source=row.source)
    db.commit()
    return view(row, db)


@router.get('/staff/practical-evidence')
def queue(status: Literal['pending', 'approved', 'rejected'] = 'pending', user=Depends(reviewer),
          db: Session = Depends(get_db), offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
    query = db.query(SkillPracticeEvidence).filter_by(status=status)
    scope = learner_service.visible_student_filter(db, user, SkillPracticeEvidence.user_id)
    if scope is not None:
        query = query.filter(scope)
    rows = query.order_by(SkillPracticeEvidence.created_at, SkillPracticeEvidence.id).offset(offset).limit(limit).all()
    audit.record(db, user, 'skill_practice.queue_viewed', resource_type='skill_practice', count=len(rows))
    db.commit()
    return [view(r, db) for r in rows]


@router.post('/staff/practical-evidence/{evidence_id}/review')
def review(evidence_id: UUID, payload: Decision, user=Depends(reviewer), db: Session = Depends(get_db)):
    row = db.query(SkillPracticeEvidence).filter_by(id=evidence_id).with_for_update().first()
    if row is None or not learner_service.staff_can_see_student(db, user, row.user_id):
        raise HTTPException(404, 'Evidence not found')
    if row.user_id == user.id:
        raise HTTPException(403, 'You cannot review your own evidence')
    if row.status != 'pending':
        raise HTTPException(409, 'Evidence has already been reviewed; submit new evidence for another review')
    if row.source == 'coding' and payload.status == 'approved' and payload.tests_total is None:
        raise HTTPException(422, 'Coding approval requires independently verified test-case counts and a review note')
    if row.source != 'coding' and payload.tests_total is not None:
        raise HTTPException(422, 'Test-case counts apply only to coding exercises')
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    row.reviewer_id, row.reviewed_at = user.id, datetime.now(timezone.utc)
    audit.record(db, user, 'skill_practice.reviewed', subject_user_id=row.user_id,
                 resource_type='skill_practice', resource_id=row.id, decision=row.status, source=row.source)
    db.commit()
    return view(row, db)


class Signoff(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    skill_id: UUID
    reason: str = Field(min_length=20, max_length=4000)


@router.post('/staff/students/{student_id}/expert-signoff', status_code=201)
def signoff(student_id: UUID, payload: Signoff, user=Depends(reviewer), db: Session = Depends(get_db)):
    from types import SimpleNamespace
    if not learner_service.staff_can_see_student(db, user, student_id):
        raise HTTPException(404, 'Student not found')
    student, skill = db.get(User, student_id), db.get(Skill, payload.skill_id)
    if student is None or student.role.name != 'student' or skill is None:
        raise HTTPException(404, 'Student or skill not found')
    if student.id == user.id:
        raise HTTPException(403, 'You cannot sign off your own skills')
    requirement = SimpleNamespace(required_level=5, importance_weight=1)
    report = skill_gap_service.evaluate_requirements(db, student_id, [(requirement, skill)], now=datetime.now(timezone.utc))
    if report.skills[0].measured_level is None or report.skills[0].measured_level < 4:
        raise HTTPException(409, 'Level 4 prerequisites must be satisfied before expert sign-off')
    row = SkillPracticeEvidence(user_id=student_id, skill_id=skill.id, source='expert_signoff', difficulty='advanced',
                                title='Explicit expert sign-off', description=payload.reason, review_note=payload.reason,
                                status='approved', reviewer_id=user.id, reviewed_at=datetime.now(timezone.utc))
    db.add(row)
    db.flush()
    report = skill_gap_service.evaluate_requirements(db, student_id, [(requirement, skill)], now=datetime.now(timezone.utc))
    if report.skills[0].measured_level != 5:
        db.rollback()
        raise HTTPException(409, 'Expert prerequisites are incomplete: two advanced projects and three advanced attempts spanning 60 days are required')
    audit.record(db, user, 'skill_practice.expert_signed', subject_user_id=student_id,
                 resource_type='skill_practice', resource_id=row.id)
    db.commit()
    return view(row, db)
