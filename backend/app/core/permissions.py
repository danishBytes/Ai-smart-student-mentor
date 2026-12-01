from fastapi import Depends, HTTPException, status

from app.core.security import get_current_user
from app.models.user import User

STAFF_ROLES = ("faculty", "admin", "super_admin")

# Permissions a super administrator can grant to an administrator. Super administrators hold all
# of them implicitly, plus account provisioning for administrators, which can never be granted.
ADMIN_PERMISSIONS = {
    "learners.manage": "Search learners, activate or deactivate learner accounts, view learner overviews",
    "academic.verify": "Review academic evidence documents and institution association requests",
    "academic.import": "Import validated academic records",
    "content.manage": "Manage skills, careers, assessments, learning resources and Mentor documents",
    "institution.manage": "Manage institution settings, departments, faculty scopes and kiosks",
    "faculty.provision": "Create faculty accounts and reset faculty passwords",
    "support.manage": "Work the human-support queue and public contact messages",
    "audit.view": "Read the access audit log",
}


def permissions_of(user: User) -> set[str]:
    role = user.role.name if user.role is not None else None
    if role == "super_admin":
        return set(ADMIN_PERMISSIONS)
    if role == "admin":
        granted = user.staff_permissions
        # NULL keeps the full default set for administrators created before per-permission grants.
        return set(ADMIN_PERMISSIONS) if granted is None else set(granted) & set(ADMIN_PERMISSIONS)
    return set()


def has_permission(user: User, permission: str) -> bool:
    return permission in permissions_of(user)


def forbidden():
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access this resource"
    )


def password_change_required():
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Password change required. Set a new password before using the staff portal."
    )


def require_roles(*allowed_roles: str):

    def role_checker(
        current_user: User = Depends(get_current_user)
    ):

        if (
            current_user.role is None
            or current_user.role.name not in allowed_roles
        ):
            raise forbidden()
        if current_user.must_change_password:
            raise password_change_required()

        return current_user

    return role_checker


def require_permission(permission: str, *, faculty: bool = False):
    """Administrators need the named grant; faculty pass only where `faculty=True` (their own
    department scoping is enforced inside the route)."""
    if permission not in ADMIN_PERMISSIONS:
        raise ValueError(f"Unknown permission {permission}")

    def checker(current_user: User = Depends(get_current_user)):
        role = current_user.role.name if current_user.role is not None else None
        if current_user.must_change_password and role in STAFF_ROLES:
            raise password_change_required()
        if faculty and role == "faculty":
            return current_user
        if role not in ("admin", "super_admin") or not has_permission(current_user, permission):
            raise forbidden()
        return current_user

    return checker


require_student = require_roles("student")
require_admin = require_roles("admin", "super_admin")
require_super_admin = require_roles("super_admin")
# Faculty mentors see only what students attach to support requests, plus suppressed aggregates.
require_staff = require_roles(*STAFF_ROLES)
