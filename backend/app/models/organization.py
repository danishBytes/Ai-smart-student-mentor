"""Institution configuration, departments, faculty scoping and kiosk devices.

One deployment serves one institution (single-tenant). Departments scope faculty access:
a faculty member sees only students, referrals and aggregates of the departments they are
assigned to. Administrators remain deployment-wide.
"""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.intelligence import Identity


class InstitutionSettings(Base):
    """Single configuration row (id = 1)."""
    __tablename__ = 'institution_settings'
    __table_args__ = (
        CheckConstraint('id = 1', name='ck_institution_single_row'),
        CheckConstraint('kiosk_idle_seconds BETWEEN 30 AND 600', name='ck_institution_idle'),
        CheckConstraint('aggregate_min_group_size BETWEEN 5 AND 100', name='ck_institution_min_group'),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    name: Mapped[str] = mapped_column(String(200), default='Trialshopy campus')
    short_name: Mapped[str | None] = mapped_column(String(40))
    support_contact: Mapped[str | None] = mapped_column(String(200))
    privacy_contact: Mapped[str | None] = mapped_column(String(200))
    kiosk_idle_seconds: Mapped[int] = mapped_column(Integer, default=90, server_default='90')
    aggregate_min_group_size: Mapped[int] = mapped_column(Integer, default=5, server_default='5')
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))


class Department(Identity, Base):
    __tablename__ = 'departments'
    __table_args__ = (
        CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9-]{1,19}$'", name='ck_department_code'),
        CheckConstraint('length(trim(name)) > 0', name='ck_department_name'),
    )
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default='true')


class FacultyDepartment(Identity, Base):
    __tablename__ = 'faculty_departments'
    __table_args__ = (UniqueConstraint('user_id', 'department_id', name='uq_faculty_department'),)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    department_id: Mapped[uuid.UUID] = mapped_column(ForeignKey('departments.id', ondelete='CASCADE'), index=True)


class KioskDevice(Identity, Base):
    """A registered kiosk. Only a SHA-256 hash of its device token is stored."""
    __tablename__ = 'kiosk_devices'
    __table_args__ = (CheckConstraint('length(trim(name)) > 0', name='ck_kiosk_name'),)
    name: Mapped[str] = mapped_column(String(100))
    location: Mapped[str | None] = mapped_column(String(200))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default='true')
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    heartbeat_count: Mapped[int] = mapped_column(Integer, default=0, server_default='0')
    registered_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey('users.id', ondelete='SET NULL'))
