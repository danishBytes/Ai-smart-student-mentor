"""Original-assignment campus features: academic records, consent, audit, QR sharing, referrals.

Academic records always carry provenance (`source`, `source_reference`, `synced_at`).
`synthetic_demo` marks clearly labelled development data; no real institutional
integration exists until a university grants API access.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text,
                        UniqueConstraint, func)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.intelligence import Identity

ACADEMIC_SOURCES = ('synthetic_demo', 'manual_import', 'institution_api')
ASSESSMENT_TYPES = ('quiz', 'assignment', 'internal', 'midterm', 'endterm', 'lab', 'project')


class AcademicSubject(Identity, Base):
    __tablename__ = 'academic_subjects'
    __table_args__ = (
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9-]{1,19}$'", name='ck_subject_code'),
        CheckConstraint('length(trim(name)) > 0', name='ck_subject_name'),
        CheckConstraint('semester IS NULL OR semester BETWEEN 1 AND 16', name='ck_subject_semester'),
    )
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    programme: Mapped[str | None] = mapped_column(String(200))
    semester: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default='true')


class AcademicMark(Identity, Base):
    __tablename__ = 'academic_marks'
    __table_args__ = (
        UniqueConstraint('user_id', 'subject_id', 'assessment_name', 'assessed_on', name='uq_academic_mark'),
        CheckConstraint('max_score > 0 AND score >= 0 AND score <= max_score', name='ck_mark_score'),
        CheckConstraint("assessment_type IN ('quiz','assignment','internal','midterm','endterm','lab','project')",
                        name='ck_mark_type'),
        CheckConstraint("source IN ('synthetic_demo','manual_import','institution_api')", name='ck_mark_source'),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    subject_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('academic_subjects.id'), index=True)
    assessment_name: Mapped[str] = mapped_column(String(200))
    assessment_type: Mapped[str] = mapped_column(String(20))
    score: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    max_score: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    assessed_on: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(30))
    source_reference: Mapped[str | None] = mapped_column(String(200))
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    subject: Mapped['AcademicSubject'] = relationship()


class AttendanceRecord(Identity, Base):
    __tablename__ = 'academic_attendance'
    __table_args__ = (
        UniqueConstraint('user_id', 'subject_id', 'period_start', name='uq_attendance_period'),
        CheckConstraint('sessions_held > 0 AND sessions_attended >= 0 AND sessions_attended <= sessions_held',
                        name='ck_attendance_counts'),
        CheckConstraint('period_end >= period_start', name='ck_attendance_period'),
        CheckConstraint("source IN ('synthetic_demo','manual_import','institution_api')", name='ck_attendance_source'),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    subject_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('academic_subjects.id'), index=True)
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    sessions_held: Mapped[int] = mapped_column(Integer)
    sessions_attended: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(30))
    source_reference: Mapped[str | None] = mapped_column(String(200))
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    subject: Mapped['AcademicSubject'] = relationship()


class AcademicEnrolment(Identity, Base):
    """Authoritative subject enrolment from an import/connector.

    Lets analytics report an enrolled subject with no assessments as missing instead of omitting it.
    """
    __tablename__ = 'academic_enrolments'
    __table_args__ = (
        UniqueConstraint('user_id', 'subject_id', 'term', name='uq_academic_enrolment'),
        CheckConstraint("source IN ('synthetic_demo','manual_import','institution_api')", name='ck_enrolment_source'),
        CheckConstraint('length(trim(term)) > 0', name='ck_enrolment_term'),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    subject_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('academic_subjects.id'), index=True)
    term: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(30))
    source_reference: Mapped[str | None] = mapped_column(String(200))
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    subject: Mapped['AcademicSubject'] = relationship()


class ConsentRecord(Identity, Base):
    """Append-only consent history; the latest row per purpose is authoritative."""
    __tablename__ = 'consent_records'
    __table_args__ = (
        CheckConstraint("purpose IN ('academic_records','kiosk_session','share_with_mentor')", name='ck_consent_purpose'),
        CheckConstraint("channel IN ('web','kiosk')", name='ck_consent_channel'),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    purpose: Mapped[str] = mapped_column(String(40))
    granted: Mapped[bool] = mapped_column(Boolean)
    notice_version: Mapped[str] = mapped_column(String(40))
    channel: Mapped[str] = mapped_column(String(20))


class AuditEvent(Base):
    """Who did what to whose data. Holds identifiers and action names only, no content."""
    __tablename__ = 'audit_events'
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'), index=True)
    actor_role: Mapped[str | None] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(80), index=True)
    subject_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'), index=True)
    resource_type: Mapped[str | None] = mapped_column(String(60))
    resource_id: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class RoadmapShareLink(Identity, Base):
    """Only a SHA-256 hash of the random token is stored; the token is shown once."""
    __tablename__ = 'roadmap_share_links'
    __table_args__ = (CheckConstraint('expires_at > created_at', name='ck_share_expiry'),)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    roadmap_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('learning_roadmaps.id', ondelete='CASCADE'), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    channel: Mapped[str] = mapped_column(String(20), default='web')
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_accessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    access_count: Mapped[int] = mapped_column(Integer, default=0, server_default='0')


class MentorReferral(Identity, Base):
    """Student-initiated request for human support; the intervention queue for staff."""
    __tablename__ = 'mentor_referrals'
    __table_args__ = (
        CheckConstraint("category IN ('academic','career','wellbeing','accessibility','other')", name='ck_referral_category'),
        CheckConstraint("status IN ('open','in_review','closed')", name='ck_referral_status'),
        CheckConstraint("(status = 'closed') = (closed_at IS NOT NULL)", name='ck_referral_closed'),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    category: Mapped[str] = mapped_column(String(30))
    message: Mapped[str] = mapped_column(Text)
    share_progress_report: Mapped[bool] = mapped_column(Boolean, default=False)
    preferred_contact: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default='open', server_default='open', index=True)
    assigned_to_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    # Snapshot of the student's department when the request was raised; scopes faculty visibility.
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('departments.id', ondelete='SET NULL'), index=True)
    staff_note: Mapped[str | None] = mapped_column(Text)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
