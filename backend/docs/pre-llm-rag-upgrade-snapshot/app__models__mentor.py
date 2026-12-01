"""Mentor knowledge and conversations; existing intelligence catalogs remain authoritative."""
import uuid
from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, JSON, UniqueConstraint, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.models.intelligence import Identity


class KnowledgeDocument(Identity, Base):
    __tablename__ = 'mentor_documents'
    title: Mapped[str] = mapped_column(String(200))
    origin: Mapped[str] = mapped_column(String(2048))
    content: Mapped[str] = mapped_column(Text)
    document_type: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    embedding_model: Mapped[str] = mapped_column(String(200))


class KnowledgeChunk(Identity, Base):
    __tablename__ = 'mentor_chunks'
    __table_args__ = (UniqueConstraint('document_id', 'position', name='uq_mentor_chunk_position'),)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('mentor_documents.id', ondelete='CASCADE'), index=True)
    position: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list] = mapped_column(JSON)


class Conversation(Identity, Base):
    __tablename__ = 'mentor_conversations'
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    title: Mapped[str] = mapped_column(String(200))


class Message(Identity, Base):
    __tablename__ = 'mentor_messages'
    __table_args__ = (CheckConstraint("role IN ('user','assistant')", name='ck_mentor_message_role'),)
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('mentor_conversations.id', ondelete='CASCADE'), index=True)
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    citations: Mapped[list] = mapped_column(JSON, default=list)
    student_context: Mapped[dict] = mapped_column(JSON, default=dict)


class MentorRequest(Identity, Base):
    """Committed before provider calls, so failed requests also consume quota."""
    __tablename__ = 'mentor_requests'
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
