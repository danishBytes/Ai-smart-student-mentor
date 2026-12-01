
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, ConfigDict, field_validator
from datetime import datetime


class UserRegister(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: EmailStr | None
    username: str | None = None
    is_active: bool
    is_verified: bool

class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserNameUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    full_name: str = Field(min_length=2, max_length=100)


class StudentProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    education_level: str | None = Field(default=None, max_length=50)
    qualification: str | None = Field(default=None, max_length=100)
    institution: str | None = Field(default=None, max_length=255)
    field_of_study: str | None = Field(default=None, max_length=150)
    current_year: str | None = Field(default=None, max_length=30)
    experience_level: str | None = Field(default=None, max_length=50)
    target_role: str | None = Field(default=None, max_length=150)
    learning_goal: str | None = Field(default=None, max_length=2000)
    preferred_learning_style: str | None = Field(default=None, max_length=50)
    weekly_learning_hours: int | None = Field(default=None, ge=0, le=168, strict=True)
    bio: str | None = Field(default=None, max_length=2000)

    # Learner categories (conditional onboarding). Academic fields stay optional for school and
    # self learners; nothing here is ever treated as verified.
    learner_type: Literal["college", "school", "self"] | None = None
    age_band: Literal["under_13", "13_15", "16_17", "18_plus"] | None = None
    preferred_language: Literal["en", "hinglish", "hi"] | None = None
    school_name: str | None = Field(default=None, max_length=255)
    grade_level: str | None = Field(default=None, max_length=30)
    subjects: list[str] | None = Field(default=None, max_length=20)
    learning_interests: list[str] | None = Field(default=None, max_length=20)
    enrollment_number: str | None = Field(default=None, max_length=60)
    semester: str | None = Field(default=None, max_length=20)
    graduation_year: int | None = Field(default=None, ge=1980, le=2100, strict=True)

    @field_validator("*", mode="after")
    @classmethod
    def reject_blank_strings(cls, value):
        if isinstance(value, str) and not value:
            raise ValueError("Must not be blank; use null to clear an optional field")
        return value

    @field_validator("subjects", "learning_interests", mode="after")
    @classmethod
    def clean_tags(cls, value):
        if value is None:
            return None
        cleaned, seen = [], set()
        for item in value:
            item = item.strip()
            if not 1 <= len(item) <= 60:
                raise ValueError("Each entry must be 1-60 characters")
            if item.lower() not in seen:
                seen.add(item.lower())
                cleaned.append(item)
        return cleaned or None


class StudentProfileCompletion(StudentProfileUpdate):
    """Validate persisted data before completing onboarding."""

    education_level: str = Field(min_length=1, max_length=50)
    experience_level: str = Field(min_length=1, max_length=50)
    target_role: str = Field(min_length=1, max_length=150)
    learning_goal: str = Field(min_length=1, max_length=2000)
    weekly_learning_hours: int | None = Field(default=None, ge=1, le=168, strict=True)


class StudentProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    education_level: str | None
    qualification: str | None
    institution: str | None
    field_of_study: str | None
    current_year: str | None
    experience_level: str | None
    target_role: str | None
    learning_goal: str | None
    preferred_learning_style: str | None
    weekly_learning_hours: int | None
    bio: str | None
    learner_type: str | None = None
    age_band: str | None = None
    preferred_language: str | None = None
    school_name: str | None = None
    grade_level: str | None = None
    subjects: list[str] | None = None
    learning_interests: list[str] | None = None
    enrollment_number: str | None = None
    semester: str | None = None
    graduation_year: int | None = None
    institution_status: str = "not_submitted"
    institution_status_reason: str | None = None
    institution_reviewed_at: datetime | None = None
    guardian_consent_status: str = "not_required"
    guardian_email: str | None = None
    guardian_consented_at: datetime | None = None
    onboarding_status: str
    profile_completed_at: datetime | None
