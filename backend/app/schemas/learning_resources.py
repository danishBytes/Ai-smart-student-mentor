from decimal import Decimal
from typing import Literal
from uuid import UUID
import ipaddress

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator
from app.schemas.skill_gaps import SkillGapReport, SkillGapRead


class ResourceWrite(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True, extra='forbid')
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1, max_length=10000)
    url: str = Field(max_length=2048)
    resource_type: Literal['article', 'video', 'course', 'book', 'exercise', 'project', 'documentation']
    difficulty: Literal['beginner', 'intermediate', 'advanced']
    estimated_duration_minutes: int = Field(gt=0, le=525600, strict=True)
    language: str = Field(min_length=2, max_length=35, pattern=r'^[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8})*$')
    access: Literal['free', 'paid', 'freemium', 'subscription', 'unknown'] = 'unknown'
    cost_information: str | None = Field(default=None, min_length=1, max_length=1000)
    is_active: bool = True

    @field_validator('url')
    @classmethod
    def valid_url(cls, value):
        if any(c.isspace() or ord(c) < 32 for c in value) or '\\' in value:
            raise ValueError('URL must not contain whitespace, controls or backslashes')
        url = HttpUrl(value)
        host = (url.host or '').lower().rstrip('.')
        if url.username or url.password or '.' not in host or host.endswith(('.localhost', '.local', '.internal')):
            raise ValueError('Use a public HTTP(S) URL without credentials')
        try:
            address = ipaddress.ip_address(host.strip('[]'))
        except ValueError:
            address = None
        if address is not None and not address.is_global:
            raise ValueError('Private and reserved IP addresses are not resource URLs')
        return str(url)


class ResourceRead(ResourceWrite):
    id: UUID


class ResourceRecommendation(BaseModel):
    rank: int = 0
    resource: ResourceRead
    score: Decimal
    gap_points: Decimal
    difficulty_fit: Decimal
    time_fit: Decimal
    preference_fit: Decimal
    estimated_weeks: int | None
    skill_coverage: list[SkillGapRead]
    explanations: list[str]


class LearningResourceReport(BaseModel):
    rule_version: str = 'learning-resources-v1.0.0'
    status: Literal['ready', 'missing_profile', 'missing_target_role', 'unmapped_career',
                    'no_active_requirements', 'empty_resource_catalog', 'missing_evidence',
                    'no_measured_gaps', 'no_matching_resources', 'no_available_time']
    skill_gap_context: SkillGapReport
    weekly_learning_hours: int | None = None
    preferred_learning_style: str | None = None
    excluded_invalid_resources: int = 0
    recommendations: list[ResourceRecommendation] = Field(default_factory=list)
    guidance: list[str] = Field(default_factory=list)
