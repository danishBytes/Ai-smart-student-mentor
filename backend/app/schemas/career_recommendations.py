"""Explainable ranking results, with unknown proficiency preserved as null."""
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.skill_gaps import SkillGapRead

RULE_VERSION = 'career-recommendations-v2.0.0'
SCORE_MEANING = 'Relative ranking indicator only; not an employment probability or guarantee.'


class ScoreComponents(BaseModel):
    secondary_goal_points: Decimal = Decimal(0)
    evidence_coverage_points: Decimal = Decimal(0)
    readiness: Decimal = Decimal(0)
    raw_total: Decimal = Decimal(0)
    maximum_points: int = 101
    skill_points: Decimal
    target_preference_points: Decimal
    field_context_points: Decimal
    measured_alignment: Decimal | None


class CareerRecommendation(BaseModel):
    career_id: UUID
    career_name: str
    career_slug: str
    status: Literal['ranked', 'no_active_requirements']
    match_score: Decimal | None
    score_components: ScoreComponents
    match_explanation: list[str]
    skills_meeting_requirements: list[SkillGapRead]
    skills_with_gaps: list[SkillGapRead]
    skills_with_insufficient_or_missing_evidence: list[SkillGapRead]
    recommended_next_actions: list[str]
    evidence_coverage: Decimal
    confidence: Literal['none', 'limited', 'partial', 'high']


class CareerRecommendationReport(BaseModel):
    secondary_target_role: str | None = None
    rule_version: str = RULE_VERSION
    score_meaning: str = SCORE_MEANING
    evidence_max_age_days: int = 180
    status: Literal['ready', 'missing_profile', 'empty_career_catalog']
    target_role: str | None = None
    education_level: str | None = None
    field_of_study: str | None = None
    context_explanation: list[str] = Field(default_factory=list)
    recommendations: list[CareerRecommendation] = Field(default_factory=list)
