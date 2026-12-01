"""Structured student portfolio (self-reported) and explainable career-role comparison.

Portfolio data is what the student declares about themselves. It is always labelled self-reported
and never converted into measured proficiency: the comparison view uses only assessment evidence
for skill levels (the existing skill-gap engine) and lists declared skills separately.
"""
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_student
from app.models import intelligence as m
from app.models.student_profile import StudentProfile
from app.models.user import User
from app.services import skill_gap_service
from app.services.skill_gap_service import match_career

router = APIRouter(tags=['Student portfolio'])


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


def safe_url(value):
    if value is None:
        return None
    if len(value) > 2048 or any(c.isspace() or ord(c) < 32 for c in value):
        raise ValueError('Invalid URL')
    parts = urlsplit(value)
    if parts.scheme not in ('http', 'https') or not parts.hostname or '.' not in parts.hostname:
        raise ValueError('Use a full http(s) address')
    if parts.username or parts.password:
        raise ValueError('URLs must not contain credentials')
    return value


def unique(values, key=lambda v: v):
    seen = set()
    for value in values:
        k = key(value).casefold()
        if k in seen:
            raise ValueError('Duplicate entries are not allowed')
        seen.add(k)
    return values


Name = Field(min_length=1, max_length=80)


class DeclaredSkill(Strict):
    name: str = Name
    # The student's own estimate, shown as self-reported; never used as measured proficiency.
    self_assessed_level: Literal['beginner', 'intermediate', 'advanced'] | None = None


class Project(Strict):
    title: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    role: str | None = Field(default=None, max_length=80)
    url: str | None = Field(default=None, max_length=2048)
    skills: list[str] = Field(default_factory=list, max_length=15)

    _url = field_validator('url')(safe_url)

    @field_validator('skills')
    @classmethod
    def skill_names(cls, values):
        values = [v.strip() for v in values]
        if any(not v or len(v) > 80 for v in values):
            raise ValueError('Skill names must be 1-80 characters')
        return unique(values)


class PortfolioLink(Strict):
    label: str = Field(min_length=1, max_length=60)
    url: str = Field(max_length=2048)

    _url = field_validator('url')(safe_url)


class PortfolioWrite(Strict):
    technical_skills: list[DeclaredSkill] = Field(default_factory=list, max_length=50)
    projects: list[Project] = Field(default_factory=list, max_length=20)
    portfolio_links: list[PortfolioLink] = Field(default_factory=list, max_length=10)
    learning_interests: list[str] = Field(default_factory=list, max_length=20)
    target_roles: list[str] = Field(default_factory=list, max_length=5)

    @field_validator('learning_interests', 'target_roles')
    @classmethod
    def short_strings(cls, values):
        values = [v.strip() for v in values]
        if any(not v or len(v) > 150 for v in values):
            raise ValueError('Entries must be 1-150 characters')
        return unique(values)

    @model_validator(mode='after')
    def no_duplicate_skills(self):
        unique(self.technical_skills, key=lambda s: s.name)
        unique(self.portfolio_links, key=lambda link: link.url)
        return self


FIELDS = tuple(PortfolioWrite.model_fields)


def portfolio_view(profile):
    data = {name: (getattr(profile, name) or []) if profile else [] for name in FIELDS}
    return {**data, 'primary_target_role': profile.target_role if profile else None,
            'note': 'Everything here is self-reported by you. Skill levels used in gap analysis and comparisons '
                    'come only from Trialshopy assessments.'}


@router.get('/users/me/portfolio')
def get_portfolio(user=Depends(require_student), db: Session = Depends(get_db)):
    return portfolio_view(db.query(StudentProfile).filter_by(user_id=user.id).first())


@router.put('/users/me/portfolio')
def put_portfolio(payload: PortfolioWrite, user=Depends(require_student), db: Session = Depends(get_db)):
    """Replaces only the portfolio fields; onboarding fields and status are untouched."""
    db.query(User).filter_by(id=user.id).with_for_update().one()
    profile = db.query(StudentProfile).filter_by(user_id=user.id).first()
    if profile is None:
        raise HTTPException(409, 'Complete the first onboarding step before adding portfolio details')
    for name, value in payload.model_dump().items():
        setattr(profile, name, value or None)
    db.commit()
    return portfolio_view(profile)


# --------------------------------------------------------------------------- career comparison

@router.get('/intelligence/career-comparison')
def career_comparison(career_ids: list[UUID] = Query(default=[], max_length=3), user=Depends(require_student),
                      db: Session = Depends(get_db)):
    """Compare up to 3 catalog roles using the same evidence rules as the skill-gap engine.

    With no ids, compares the primary target role and the additional target roles from the portfolio
    that exactly match catalog roles. No fit percentage is invented: the view reports how many required
    skills are met, have a measured gap, or have no assessment evidence yet.
    """
    profile = db.query(StudentProfile).filter_by(user_id=user.id).first()
    unmatched = []
    if career_ids:
        careers = db.query(m.CareerRole).filter(m.CareerRole.id.in_(career_ids), m.CareerRole.is_active.is_(True)).all()
        if len(careers) != len(set(career_ids)):
            raise HTTPException(404, 'One or more careers were not found')
    else:
        names = [profile.target_role] if profile and profile.target_role else []
        names += list(profile.target_roles or []) if profile else []
        careers, seen = [], set()
        active = db.query(m.CareerRole).filter_by(is_active=True).all()
        for name in names:
            career = match_career(active, name)
            if career is None:
                unmatched.append(name)
            elif career.id not in seen:
                seen.add(career.id)
                careers.append(career)
        careers = careers[:3]
    declared = {s['name'].casefold(): s for s in (profile.technical_skills or [])} if profile else {}
    now = datetime.now(timezone.utc)
    roles = []
    for career in careers:
        requirements = db.query(m.CareerSkillRequirement, m.Skill).join(m.Skill).filter(
            m.CareerSkillRequirement.career_role_id == career.id, m.Skill.is_active.is_(True)
        ).order_by(m.Skill.slug, m.Skill.id).all()
        report = skill_gap_service.evaluate_requirements(db, user.id, requirements, now=now)
        skills = [dict(skill_id=s.skill_id, skill=s.skill_name, required_level=s.required_level,
                       measured_level=s.measured_level, gap=s.gap, status=s.status,
                       importance_weight=float(s.importance_weight),
                       declared_by_student=s.skill_name.casefold() in declared,
                       self_assessed_level=(declared.get(s.skill_name.casefold()) or {}).get('self_assessed_level'))
                  for s in report.skills]
        summary = report.summary.model_dump()
        explanation = []
        if not requirements:
            explanation.append('This role has no skill requirements in the catalog yet, so it cannot be compared.')
        else:
            explanation.append(f"{summary['requirement_met']} of {summary['total_skills']} required skills are met "
                               'according to your assessments.')
            if summary['skill_gap']:
                explanation.append(f"{summary['skill_gap']} skills have a measured gap.")
            unassessed = summary['no_assessment_evidence'] + summary['insufficient_evidence']
            if unassessed:
                explanation.append(f'{unassessed} skills have no usable assessment evidence yet; they are not counted '
                                   'as met or as gaps.')
        roles.append(dict(career_id=career.id, name=career.name, slug=career.slug, status=report.status,
                          summary=summary, skills=skills, explanation=explanation))
    shared = set.intersection(*[{s['skill'] for s in r['skills']} for r in roles]) if len(roles) > 1 else set()
    return dict(rule_version='career-comparison-v1', roles=roles,
                shared_skills=sorted(shared), unmatched_target_roles=unmatched,
                evidence_max_age_days=skill_gap_service.MAX_AGE_DAYS,
                note='Measured levels come only from Trialshopy assessments (latest valid evidence within '
                     f'{skill_gap_service.MAX_AGE_DAYS} days). Skills you declared yourself are marked but never '
                     'counted as met.')
