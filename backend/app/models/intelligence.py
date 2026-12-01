import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Integer, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class Identity:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Catalog(Identity):
    name: Mapped[str] = mapped_column(String(150))
    slug: Mapped[str] = mapped_column(String(150), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default='true', index=True)


class Skill(Catalog, Base):
    __tablename__ = 'skills'
    __table_args__ = (CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name='ck_skill_slug'), CheckConstraint("length(trim(name)) > 0", name='ck_skill_name'))
    category: Mapped[str] = mapped_column(String(100), index=True)


class CareerRole(Catalog, Base):
    __tablename__ = 'career_roles'
    __table_args__ = (CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name='ck_career_slug'), CheckConstraint("length(trim(name)) > 0", name='ck_career_name'))
    requirements: Mapped[list['CareerSkillRequirement']] = relationship(back_populates='career_role', cascade='all, delete-orphan')


class CareerSkillRequirement(Identity, Base):
    __tablename__ = 'career_skill_requirements'
    __table_args__ = (
        UniqueConstraint('career_role_id', 'skill_id', name='uq_career_skill'),
        CheckConstraint('required_level BETWEEN 0 AND 5', name='ck_requirement_level'),
        CheckConstraint('importance_weight > 0 AND importance_weight <= 1', name='ck_requirement_weight'),
    )
    career_role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('career_roles.id', ondelete='CASCADE'), index=True)
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('skills.id'), index=True)
    required_level: Mapped[int] = mapped_column(Integer)
    importance_weight: Mapped[Decimal] = mapped_column(Numeric(6, 5))
    career_role: Mapped['CareerRole'] = relationship(back_populates='requirements')
    skill: Mapped['Skill'] = relationship()


class Assessment(Identity, Base):
    __tablename__ = 'assessments'
    __table_args__ = (CheckConstraint("difficulty IN ('beginner', 'intermediate', 'advanced')", name='ck_assessment_difficulty'), CheckConstraint("length(trim(title)) > 0", name='ck_assessment_title'))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(100), index=True)
    difficulty: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default='true', index=True)
    questions: Mapped[list['AssessmentQuestion']] = relationship(back_populates='assessment', order_by='AssessmentQuestion.created_at, AssessmentQuestion.id')


class AssessmentQuestion(Identity, Base):
    __tablename__ = 'assessment_questions'
    __table_args__ = (
        UniqueConstraint('id', 'assessment_id', name='uq_question_assessment'),
        CheckConstraint('points > 0', name='ck_question_points'),
        CheckConstraint("length(trim(question_text)) > 0", name='ck_question_text'),
        CheckConstraint("question_type IN ('single_choice', 'true_false')", name='ck_question_type'),
        CheckConstraint("COALESCE((question_type = 'single_choice' AND jsonb_typeof(options) = 'array' AND jsonb_array_length(options) >= 2 AND jsonb_typeof(correct_answer) = 'string' AND options @> jsonb_build_array(correct_answer)) OR (question_type = 'true_false' AND options IS NULL AND jsonb_typeof(correct_answer) = 'boolean'), false)", name='ck_question_answer'),
    )
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('assessments.id'), index=True)
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('skills.id'), index=True)
    question_text: Mapped[str] = mapped_column(Text)
    question_type: Mapped[str] = mapped_column(String(30))
    options: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))
    correct_answer: Mapped[object] = mapped_column(JSONB, nullable=False)
    points: Mapped[int] = mapped_column(Integer)
    explanation: Mapped[str | None] = mapped_column(Text)
    assessment: Mapped['Assessment'] = relationship(back_populates='questions')
    skill: Mapped['Skill'] = relationship()


class AssessmentAttempt(Identity, Base):
    __tablename__ = 'assessment_attempts'
    __table_args__ = (
        UniqueConstraint('id', 'assessment_id', name='uq_attempt_assessment'),
        UniqueConstraint('id', 'user_id', name='uq_attempt_user'),
        CheckConstraint('max_score >= 0 AND score >= 0 AND score <= max_score', name='ck_attempt_score'),
        CheckConstraint("status IN ('in_progress', 'completed', 'abandoned')", name='ck_attempt_status'),
        CheckConstraint("(status = 'in_progress' AND completed_at IS NULL) OR (status IN ('completed', 'abandoned') AND completed_at IS NOT NULL AND completed_at >= started_at)", name='ck_attempt_completion'),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id'), index=True)
    assessment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('assessments.id'), index=True)
    rubric_version: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    difficulty_snapshot: Mapped[str | None] = mapped_column(String(20))
    score: Mapped[int] = mapped_column(Integer, default=0, server_default='0')
    max_score: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default='in_progress', server_default='in_progress')
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user = relationship('User')
    assessment: Mapped['Assessment'] = relationship()
    responses: Mapped[list['AssessmentResponse']] = relationship(back_populates='attempt', foreign_keys='[AssessmentResponse.attempt_id, AssessmentResponse.assessment_id]')


class AssessmentDraft(Base):
    __tablename__ = 'assessment_drafts'
    __table_args__ = (CheckConstraint('revision > 0', name='ck_draft_revision'),)
    attempt_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('assessment_attempts.id', ondelete='CASCADE'), primary_key=True)
    answers: Mapped[list] = mapped_column(JSONB, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)


class AssessmentResponse(Identity, Base):
    __tablename__ = 'assessment_responses'
    __table_args__ = (
        UniqueConstraint('attempt_id', 'question_id', name='uq_attempt_question'),
        ForeignKeyConstraint(['attempt_id', 'assessment_id'], ['assessment_attempts.id', 'assessment_attempts.assessment_id']),
        ForeignKeyConstraint(['question_id', 'assessment_id'], ['assessment_questions.id', 'assessment_questions.assessment_id']),
        CheckConstraint('awarded_points >= 0', name='ck_response_points'),
        CheckConstraint('is_correct OR awarded_points = 0', name='ck_response_incorrect_points'),
    )
    attempt_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    # Redundant by design: composite foreign keys enforce assessment consistency.
    assessment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    question_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    submitted_answer: Mapped[object] = mapped_column(JSONB, nullable=False)
    awarded_points: Mapped[int] = mapped_column(Integer)
    is_correct: Mapped[bool] = mapped_column(Boolean)
    attempt: Mapped['AssessmentAttempt'] = relationship(back_populates='responses', foreign_keys=[attempt_id, assessment_id])
    question: Mapped['AssessmentQuestion'] = relationship(viewonly=True)


class StudentSkillEvidence(Identity, Base):
    __tablename__ = 'student_skill_evidence'
    __table_args__ = (
        ForeignKeyConstraint(['assessment_attempt_id', 'user_id'], ['assessment_attempts.id', 'assessment_attempts.user_id']),
        UniqueConstraint('assessment_attempt_id', 'skill_id', name='uq_evidence_attempt_skill'),
        CheckConstraint('measured_level BETWEEN 0 AND 5', name='ck_evidence_level'),
        CheckConstraint("evidence_source = 'assessment'", name='ck_evidence_source'),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id'), index=True)
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('skills.id'), index=True)
    assessment_attempt_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    measured_level: Mapped[int] = mapped_column(Integer)
    rubric_version: Mapped[int] = mapped_column(Integer, default=1, server_default='1')
    evidence_source: Mapped[str] = mapped_column(String(30), default='assessment', server_default='assessment')
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    user = relationship('User', foreign_keys=[user_id], viewonly=True)
    skill: Mapped['Skill'] = relationship()
    assessment_attempt: Mapped['AssessmentAttempt'] = relationship()
