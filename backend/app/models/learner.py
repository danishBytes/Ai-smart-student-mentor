"""Academic evidence documents and public contact messages.

Document files live outside the database (see `document_service`); rows hold only metadata,
a SHA-256 digest and a random storage key, never the original file path.
"""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.intelligence import Identity

DOCUMENT_TYPES = ('id_card', 'enrolment_letter', 'marksheet', 'transcript', 'fee_receipt', 'other')
DOCUMENT_STATUSES = ('pending', 'verified', 'rejected')


class AcademicDocument(Identity, Base):
    """Evidence a college learner submits; only staff can move it out of `pending`."""
    __tablename__ = 'academic_documents'
    __table_args__ = (
        CheckConstraint("document_type IN ('id_card','enrolment_letter','marksheet','transcript','fee_receipt','other')",
                        name='ck_academic_document_type'),
        CheckConstraint("status IN ('pending','verified','rejected')", name='ck_academic_document_status'),
        CheckConstraint("(status = 'pending') = (reviewed_at IS NULL)", name='ck_academic_document_review'),
        CheckConstraint("status <> 'rejected' OR length(trim(coalesce(review_reason, ''))) > 0",
                        name='ck_academic_document_reason'),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    document_type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(150))
    original_filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(60))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(80), unique=True)
    status: Mapped[str] = mapped_column(String(20), default='pending', server_default='pending', index=True)
    review_reason: Mapped[str | None] = mapped_column(Text)
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContactMessage(Identity, Base):
    """Public contact-form submission. Stored first, so delivery never depends on SMTP alone."""
    __tablename__ = 'contact_messages'
    __table_args__ = (
        CheckConstraint("topic IN ('general','learner_support','institution','privacy','technical')",
                        name='ck_contact_topic'),
        CheckConstraint("status IN ('new','in_progress','closed')", name='ck_contact_status'),
    )
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255))
    topic: Mapped[str] = mapped_column(String(30))
    subject: Mapped[str] = mapped_column(String(150))
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default='new', server_default='new', index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    handled_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
    staff_note: Mapped[str | None] = mapped_column(Text)
