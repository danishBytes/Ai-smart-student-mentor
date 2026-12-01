"""Reviewed practical evidence, separate from immutable assessment results."""
from datetime import datetime
import uuid
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.models.intelligence import Identity


class SkillPracticeEvidence(Identity, Base):
    __tablename__ = 'skill_practice_evidence'
    __table_args__ = (
        CheckConstraint("source IN ('coding','project','expert_signoff')", name='ck_practice_source'),
        CheckConstraint("status IN ('pending','approved','rejected')", name='ck_practice_status'),
        CheckConstraint("difficulty IN ('beginner','intermediate','advanced')", name='ck_practice_difficulty'),
        CheckConstraint("status = 'pending' OR (reviewed_at IS NOT NULL AND reviewer_id IS NOT NULL)", name='ck_practice_review'),
        CheckConstraint("source <> 'coding' OR status <> 'approved' OR (tests_total > 0 AND tests_passed >= 0 AND tests_passed <= tests_total)", name='ck_practice_tests'),
        CheckConstraint("reviewer_id IS NULL OR reviewer_id <> user_id", name='ck_practice_no_self_review'),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id'), index=True)
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('skills.id'), index=True)
    source: Mapped[str] = mapped_column(String(30))
    difficulty: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(String(2048))
    status: Mapped[str] = mapped_column(String(20), default='pending', server_default='pending')
    tests_passed: Mapped[int | None] = mapped_column(Integer)
    tests_total: Mapped[int | None] = mapped_column(Integer)
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id'))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rubric_version: Mapped[int] = mapped_column(Integer, default=2, server_default='2')
