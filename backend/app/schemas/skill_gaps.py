"""Read-only, provisional skill gap results."""
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from app.schemas.intelligence import CareerRead, Level


class SampleRead(BaseModel):
    rubric_version: int = 1
    difficulty: str | None = None
    recomputed_level: Level | None = None
    attempt_id: UUID
    assessment_id: UUID
    completed_at: datetime | None
    evidence_id: UUID | None
    recorded_at: datetime | None
    evidence_source: str | None
    question_count: int
    stored_level: Level | None
    disposition: Literal['selected', 'superseded', 'insufficient_questions', 'stale',
                         'invalid_provenance', 'missing_evidence']


class SkillGapRead(BaseModel):
    rubric_version: int = 2
    proficiency_explanation: list[str] = Field(default_factory=list)
    practical_evidence: list[dict] = Field(default_factory=list)
    skill_id: UUID
    skill_slug: str
    skill_name: str
    required_level: Level
    importance_weight: Decimal
    measured_level: Level | None
    gap: int | None
    status: Literal['requirement_met', 'skill_gap', 'no_assessment_evidence', 'insufficient_evidence']
    evidence_status: Literal['available', 'no_assessment_evidence', 'insufficient_evidence']
    priority_score: Decimal | None
    priority_rank: int | None = None
    evidence: list[SampleRead]


class GapSummary(BaseModel):
    total_skills: int = 0
    requirement_met: int = 0
    skill_gap: int = 0
    no_assessment_evidence: int = 0
    insufficient_evidence: int = 0


class SkillGapReport(BaseModel):
    rule_version: str = 'skill-gaps-v2.0.0'
    status: Literal['ready', 'missing_profile', 'missing_target_role', 'unmapped_career', 'no_active_requirements']
    target_role: str | None = None
    career: CareerRead | None = None
    evidence_max_age_days: int = 180
    summary: GapSummary = Field(default_factory=GapSummary)
    skills: list[SkillGapRead] = Field(default_factory=list)
