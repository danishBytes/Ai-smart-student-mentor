"""Append-only access audit. Callers commit; events never hold message or record content."""
from app.models.campus import AuditEvent


def record(db, actor, action, *, subject_user_id=None, resource_type=None, resource_id=None, **details):
    db.add(AuditEvent(
        actor_user_id=getattr(actor, 'id', None),
        actor_role=actor.role.name if actor is not None and getattr(actor, 'role', None) else None,
        action=action, subject_user_id=subject_user_id, resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        details={key: value for key, value in details.items() if value is not None},
    ))
