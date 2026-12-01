
import uuid
from datetime import datetime

from sqlalchemy import (
    String,
    Text,
    Integer,
    DateTime,
    ForeignKey,
    JSON,
    CheckConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.core.database import Base


class StudentProfile(Base):
    __tablename__ = "student_profiles"
    __table_args__ = (
        CheckConstraint("learner_type IS NULL OR learner_type IN ('college','school','self')", name="ck_profile_learner_type"),
        CheckConstraint("age_band IS NULL OR age_band IN ('under_13','13_15','16_17','18_plus')", name="ck_profile_age_band"),
        CheckConstraint("institution_status IN ('not_submitted','pending','verified','rejected')",
                        name="ck_profile_institution_status"),
        CheckConstraint("guardian_consent_status IN ('not_required','pending','confirmed')", name="ck_profile_guardian_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )

    education_level: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    qualification: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    institution: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    field_of_study: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    current_year: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    experience_level: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    target_role: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    learning_goal: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    preferred_learning_style: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    weekly_learning_hours: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    bio: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # Structured, student-declared portfolio data (self-reported; never treated as measured proficiency).
    technical_skills: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    projects: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    portfolio_links: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    learning_interests: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    target_roles: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)

    # Learner category drives conditional onboarding: 'college', 'school' or 'self'. NULL for
    # profiles created before learner categories existed (they keep the original rules).
    learner_type: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    age_band: Mapped[str | None] = mapped_column(String(20), nullable=True)
    preferred_language: Mapped[str | None] = mapped_column(String(20), nullable=True)
    school_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    grade_level: Mapped[str | None] = mapped_column(String(30), nullable=True)
    subjects: Mapped[list | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    enrollment_number: Mapped[str | None] = mapped_column(String(60), nullable=True)
    semester: Mapped[str | None] = mapped_column(String(20), nullable=True)
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Institution association is decided by staff only; students can never set these.
    institution_status: Mapped[str] = mapped_column(
        String(20), default="not_submitted", server_default="not_submitted", nullable=False)
    institution_status_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    institution_reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    institution_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Guardian consent for learners under 18, confirmed by the guardian through an emailed link.
    guardian_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    guardian_consent_status: Mapped[str] = mapped_column(
        String(20), default="not_required", server_default="not_required", nullable=False)
    guardian_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    guardian_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    guardian_consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Set by administrators from institutional records; scopes faculty access.
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("departments.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    onboarding_status: Mapped[str] = mapped_column(
        String(30),
        default="not_started",
        server_default="not_started",
        nullable=False,
    )

    profile_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user = relationship("User", back_populates="student_profile", foreign_keys=[user_id])
