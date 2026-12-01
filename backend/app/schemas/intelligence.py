import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictStr, field_validator, model_validator

Text150 = Annotated[str, Field(min_length=1, max_length=150)]
Level = Annotated[int, Field(ge=0, le=5, strict=True)]


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, from_attributes=True)


class CatalogWrite(Input):
    name: Text150
    slug: Text150
    description: str | None = Field(default=None, max_length=5000)
    is_active: bool = True

    @field_validator('slug', mode='before')
    @classmethod
    def canonical_slug(cls, value):
        if not isinstance(value, str):
            raise ValueError('Slug must be a string')
        value = re.sub(r'[\s_-]+', '-', value.strip().lower())
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', value):
            raise ValueError('Use ASCII letters, digits and hyphens')
        return value


class SkillWrite(CatalogWrite):
    category: Annotated[str, Field(min_length=1, max_length=100)]


class SkillRead(SkillWrite):
    id: UUID


class CareerRead(CatalogWrite):
    id: UUID


class RequirementWrite(Input):
    skill_id: UUID
    required_level: Level
    importance_weight: Decimal = Field(gt=0, le=1, max_digits=6, decimal_places=5, allow_inf_nan=False)


class RequirementRead(RequirementWrite):
    id: UUID
    career_role_id: UUID


class CareerDetail(CareerRead):
    requirements: list[RequirementRead]


class AssessmentWrite(Input):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    category: str = Field(min_length=1, max_length=100)
    difficulty: Literal['beginner', 'intermediate', 'advanced']
    is_active: bool = True


class AssessmentRead(AssessmentWrite):
    id: UUID


class QuestionPublic(Input):
    id: UUID
    assessment_id: UUID
    skill_id: UUID
    question_text: str
    question_type: Literal['single_choice', 'true_false']
    options: list[str] | None
    points: int


class QuestionWrite(Input):
    skill_id: UUID
    question_text: str = Field(min_length=1, max_length=10000)
    question_type: Literal['single_choice', 'true_false']
    options: list[Annotated[str, Field(min_length=1, max_length=1000)]] | None = Field(default=None, max_length=20)
    correct_answer: StrictStr | StrictBool
    points: int = Field(gt=0, le=10000, strict=True)
    explanation: str | None = Field(default=None, max_length=5000)

    @model_validator(mode='after')
    def validate_answer(self):
        if self.question_type == 'single_choice':
            if not self.options or len(self.options) < 2 or len(set(self.options)) != len(self.options):
                raise ValueError('Single-choice questions need at least two distinct options')
            if type(self.correct_answer) is not str or self.correct_answer not in self.options:
                raise ValueError('Correct answer must be one of the options')
        elif self.options is not None or type(self.correct_answer) is not bool:
            raise ValueError('True/false questions require a boolean answer and no options')
        return self


class QuestionAdmin(QuestionWrite):
    id: UUID
    assessment_id: UUID


class AssessmentDetail(AssessmentRead):
    questions: list[QuestionPublic]


class ResponseRead(Input):
    id: UUID
    question_id: UUID
    submitted_answer: str | bool
    awarded_points: int
    is_correct: bool


class AttemptRead(Input):
    rubric_version: int = 1
    difficulty_snapshot: str | None = None
    id: UUID
    user_id: UUID
    assessment_id: UUID
    score: int
    max_score: int
    status: str
    started_at: datetime
    completed_at: datetime | None


class AttemptDetail(AttemptRead):
    responses: list[ResponseRead]


class EvidenceRead(Input):
    rubric_version: int = 1
    id: UUID
    user_id: UUID
    skill_id: UUID
    assessment_attempt_id: UUID
    measured_level: Level
    evidence_source: str
    recorded_at: datetime


class AnswerSubmit(Input):
    # Answers are exact values, including whitespace; never coerce 1 to True.
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=False)
    question_id: UUID
    submitted_answer: StrictStr | StrictBool


class AttemptSubmit(Input):
    answers: list[AnswerSubmit]


class AttemptDraft(AttemptSubmit):
    revision: int = Field(ge=0, strict=True)


class AttemptExecution(AttemptDetail):
    questions: list[QuestionPublic]
    draft_answers: list[AnswerSubmit] = Field(default_factory=list)
    draft_revision: int = 0


class QuestionReview(Input):
    """Per-question feedback, returned only for a completed attempt."""
    question_id: UUID
    question_text: str
    question_type: Literal['single_choice', 'true_false']
    options: list[str] | None
    skill_name: str
    submitted_answer: str | bool | None
    correct_answer: str | bool
    is_correct: bool
    explanation: str | None


class AttemptResult(AttemptDetail):
    evidence: list[EvidenceRead]
    # Readable names for the skills in `evidence` and `review` (keyed by skill id).
    skill_names: dict[UUID, str] = Field(default_factory=dict)
    review: list[QuestionReview] = Field(default_factory=list)
