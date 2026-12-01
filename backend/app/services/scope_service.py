"""Staff access boundaries.

Administrators (admin, super_admin) are deployment-wide. A faculty member is limited to the
departments an administrator assigned them to: they see referrals raised by students of those
departments (or explicitly assigned to them) and aggregates over those students only. A faculty
member with no department assignment sees nothing beyond referrals assigned to them.
"""
from sqlalchemy import and_, or_, select

from app.models.campus import MentorReferral
from app.models.organization import Department, FacultyDepartment, InstitutionSettings
from app.models.student_profile import StudentProfile

ADMIN_ROLES = ('admin', 'super_admin')


def is_admin(user):
    return user.role is not None and user.role.name in ADMIN_ROLES


def department_ids(db, user):
    """None means unrestricted (administrators)."""
    if is_admin(user):
        return None
    return {row.department_id for row in db.query(FacultyDepartment).filter_by(user_id=user.id)}


def departments_of(db, user):
    ids = department_ids(db, user)
    query = db.query(Department).order_by(Department.code)
    if ids is not None:
        query = query.filter(Department.id.in_(ids)) if ids else query.filter(False)
    return query.all()


def student_ids(db, user):
    """Student ids visible to this staff member; None means all."""
    ids = department_ids(db, user)
    if ids is None:
        return None
    if not ids:
        return set()
    return {row.user_id for row in db.query(StudentProfile.user_id).filter(StudentProfile.department_id.in_(ids))}


def referral_query(db, user):
    query = db.query(MentorReferral)
    ids = department_ids(db, user)
    if ids is None:
        return query
    conditions = [MentorReferral.assigned_to_id == user.id]
    if ids:
        conditions.append(MentorReferral.department_id.in_(ids))
        # Requests raised before the student was placed in a department follow their current department.
        students = select(StudentProfile.user_id).where(StudentProfile.department_id.in_(ids))
        conditions.append(and_(MentorReferral.department_id.is_(None), MentorReferral.user_id.in_(students)))
    return query.filter(or_(*conditions))


def referral_department_id(db, referral):
    """The department snapshot taken when the request was raised, else the student's current department."""
    return referral.department_id or student_department_id(db, referral.user_id)


def student_department_id(db, user_id):
    profile = db.query(StudentProfile).filter_by(user_id=user_id).first()
    return profile.department_id if profile else None


def settings(db):
    row = db.get(InstitutionSettings, 1)
    if row is None:
        row = InstitutionSettings(id=1, name='Trialshopy campus', kiosk_idle_seconds=90, aggregate_min_group_size=5)
        db.add(row)
        db.flush()
    return row
