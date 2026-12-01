"""Resource catalog only; reuses the existing skills catalog."""
import uuid
from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, Text, event
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.models.intelligence import Identity
from app.schemas.learning_resources import ResourceWrite


class LearningResource(Identity, Base):
    __tablename__ = 'learning_resources'
    __table_args__ = (
        CheckConstraint('length(trim(title)) > 0', name='ck_resource_title'),
        CheckConstraint("url ~ '^https?://[^[:space:]]+$'", name='ck_resource_url'),
        CheckConstraint("resource_type IN ('article','video','course','book','exercise','project','documentation')", name='ck_resource_type'),
        CheckConstraint("difficulty IN ('beginner','intermediate','advanced')", name='ck_resource_difficulty'),
        CheckConstraint('estimated_duration_minutes > 0 AND estimated_duration_minutes <= 525600', name='ck_resource_duration'),
        CheckConstraint("language ~ '^[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8})*$'", name='ck_resource_language'),
        CheckConstraint("access IN ('free','paid','freemium','subscription','unknown')", name='ck_resource_access'),
    )
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    url: Mapped[str] = mapped_column(String(2048))
    resource_type: Mapped[str] = mapped_column(String(30))
    difficulty: Mapped[str] = mapped_column(String(20))
    estimated_duration_minutes: Mapped[int] = mapped_column(Integer)
    language: Mapped[str] = mapped_column(String(35))
    access: Mapped[str] = mapped_column(String(20), default='unknown', server_default='unknown')
    cost_information: Mapped[str | None] = mapped_column(String(1000))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default='true', index=True)


class ResourceSkill(Base):
    __tablename__ = 'resource_skills'
    resource_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('learning_resources.id', ondelete='CASCADE'), primary_key=True)
    skill_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('skills.id'), primary_key=True, index=True)


@event.listens_for(LearningResource, 'before_insert')
@event.listens_for(LearningResource, 'before_update')
def validate_resource(mapper, connection, target):
    values = {key: getattr(target, key) for key in ResourceWrite.model_fields}
    for key, default in [('access', 'unknown'), ('is_active', True)]:
        if values[key] is None:
            values[key] = default
    validated = ResourceWrite.model_validate(values)
    for key, value in validated.model_dump().items():
        setattr(target, key, value)
