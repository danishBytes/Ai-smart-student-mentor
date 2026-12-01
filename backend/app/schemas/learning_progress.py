from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProgressWrite(BaseModel):
    model_config = ConfigDict(extra='forbid')
    percent: int = Field(ge=0, le=99, strict=True)
    minutes_spent: int = Field(ge=0, le=525600, strict=True)


class CompletionWrite(BaseModel):
    model_config = ConfigDict(extra='forbid')
    minutes_spent: int = Field(ge=0, le=525600, strict=True)


class MilestoneWrite(BaseModel):
    model_config = ConfigDict(extra='forbid')
    status: Literal['in_progress', 'completed']


class ProgressRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    resource_id: UUID
    percent: int
    minutes_spent: int
    completed_at: datetime | None
    completion_source: Literal['student_report'] | None


class MilestoneRead(BaseModel):
    id: UUID
    position: int
    title: str
    kind: Literal['learning', 'reassessment', 'unresourced']
    status: Literal['recommended', 'in_progress', 'completed', 'needs_reassessment']
    skills: list[dict]
    resources: list[dict]
    estimated_effort_minutes: int | None
    remaining_effort_minutes: int | None
    scheduled_start_week: int | None
    scheduled_end_week: int | None
    priority_score: str | None
    explanations: list[str]
    started_at: datetime | None
    completed_at: datetime | None
    reassessment_required: bool


class RoadmapRead(BaseModel):
    id: UUID
    version: int
    is_active: bool
    rule_version: str
    title: str
    target_career: dict | None
    target_role: str | None
    status: str
    recommendation_status: str
    weekly_learning_hours: int | None
    preferred_learning_style: str | None
    learning_goal: str | None
    created_at: datetime
    guidance: list[str]
    milestones: list[MilestoneRead]
    review_on: date | None = None
    student_feedback: str | None = None


class ReviewWrite(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    review_on: date | None = None
    student_feedback: str | None = Field(default=None, max_length=2000)


class ProgressSummary(BaseModel):
    active_roadmap: RoadmapRead | None
    completed_resources: int
    total_reported_learning_hours: float
    total_completed_learning_hours: float
    active_completed_milestones: int
    active_total_milestones: int
    active_completion_percent: float
