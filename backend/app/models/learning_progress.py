"""Versioned plans and explicit student reports; never skill evidence."""
import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, Text, ForeignKey, Index, Integer, JSON, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.intelligence import Identity


class LearningRoadmap(Identity, Base):
    __tablename__ = 'learning_roadmaps'
    __table_args__ = (
        UniqueConstraint('user_id', 'version', name='uq_roadmap_version'),
        Index('uq_roadmap_active', 'user_id', unique=True, postgresql_where=text('is_active')),
        CheckConstraint('version > 0', name='ck_roadmap_version'),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    version: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    fingerprint: Mapped[str] = mapped_column(String(64))
    context: Mapped[dict] = mapped_column(JSON)
    archived_view: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    # Agreed with the student; carried forward when the plan is regenerated.
    review_on: Mapped[date | None] = mapped_column(Date)
    student_feedback: Mapped[str | None] = mapped_column(Text)


class LearningMilestone(Identity, Base):
    __tablename__ = 'learning_milestones'
    __table_args__ = (
        UniqueConstraint('roadmap_id', 'position', name='uq_milestone_position'),
        CheckConstraint('position > 0', name='ck_milestone_position'),
    )
    roadmap_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('learning_roadmaps.id', ondelete='CASCADE'), index=True)
    position: Mapped[int] = mapped_column(Integer)
    plan: Mapped[dict] = mapped_column(JSON)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ResourceProgress(Identity, Base):
    __tablename__ = 'student_resource_progress'
    __table_args__ = (
        UniqueConstraint('user_id', 'resource_id', name='uq_student_resource_progress'),
        CheckConstraint('percent BETWEEN 0 AND 100', name='ck_progress_percent'),
        CheckConstraint('minutes_spent BETWEEN 0 AND 525600', name='ck_progress_minutes'),
        CheckConstraint("completion_source IS NULL OR completion_source = 'student_report'", name='ck_progress_source'),
        CheckConstraint('(percent < 100 AND completed_at IS NULL AND completion_source IS NULL) OR '
                        '(percent = 100 AND completed_at IS NOT NULL AND completion_source IS NOT NULL)', name='ck_progress_completion'),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    resource_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('learning_resources.id'), index=True)
    percent: Mapped[int] = mapped_column(Integer, default=0)
    minutes_spent: Mapped[int] = mapped_column(Integer, default=0)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completion_source: Mapped[str | None] = mapped_column(String(30))
