"""Expiring, revocable roadmap links for QR codes.

The 256-bit random token is returned once and only its SHA-256 hash is stored, so a
database leak does not reveal working links. Links resolve to one roadmap only and never
expose the account, email or user id.
"""
import hashlib
import io
import os
import secrets
from datetime import datetime, timedelta, timezone

import qrcode
import qrcode.image.svg
from fastapi import HTTPException

from app.core import audit
from app.models.campus import RoadmapShareLink
from app.models.learning_progress import LearningRoadmap
from app.models.user import User

MIN_MINUTES, MAX_MINUTES = 5, 7 * 24 * 60
MAX_ACTIVE_LINKS = 10


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def frontend_url():
    return os.getenv('FRONTEND_PUBLIC_URL', os.getenv('FRONTEND_URL', 'http://localhost:3000')).rstrip('/')


def share_url(token):
    # The token travels in the URL fragment, which browsers never send to servers or in Referer headers.
    return f'{frontend_url()}/shared/roadmap#t={token}'


def qr_svg(text):
    image = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2,
                        error_correction=qrcode.constants.ERROR_CORRECT_M)
    buffer = io.BytesIO()
    image.save(buffer)
    return buffer.getvalue().decode()


def create(db, user, minutes, channel='web', now=None):
    now = now or datetime.now(timezone.utc)
    # Lock the student row so concurrent requests cannot both pass the active-link count.
    db.query(User).filter_by(id=user.id).with_for_update().one()
    roadmap = db.query(LearningRoadmap).filter_by(user_id=user.id, is_active=True).first()
    if roadmap is None:
        raise HTTPException(409, 'Generate a roadmap before creating a share link')
    active = db.query(RoadmapShareLink).filter(RoadmapShareLink.user_id == user.id, RoadmapShareLink.revoked_at.is_(None),
                                               RoadmapShareLink.expires_at > now).count()
    if active >= MAX_ACTIVE_LINKS:
        raise HTTPException(409, f'At most {MAX_ACTIVE_LINKS} active links; revoke one first')
    token = secrets.token_urlsafe(32)
    link = RoadmapShareLink(user_id=user.id, roadmap_id=roadmap.id, token_hash=digest(token), channel=channel,
                            created_at=now, expires_at=now + timedelta(minutes=minutes))
    db.add(link)
    db.flush()
    audit.record(db, user, 'share_link.created', subject_user_id=user.id, resource_type='roadmap_share_link',
                 resource_id=link.id, minutes=minutes, channel=channel)
    url = share_url(token)
    return dict(link=link, token=token, url=url, qr_svg=qr_svg(url))


def revoke(db, user, link_id):
    link = db.query(RoadmapShareLink).filter_by(id=link_id, user_id=user.id).first()
    if link is None:
        raise HTTPException(404, 'Share link not found')
    if link.revoked_at is None:
        link.revoked_at = datetime.now(timezone.utc)
        audit.record(db, user, 'share_link.revoked', subject_user_id=user.id, resource_type='roadmap_share_link',
                     resource_id=link.id)
    db.flush()
    return link


def resolve(db, token, action='share_link.accessed'):
    """Return the link for a valid token. All failures look the same to the caller."""
    invalid = HTTPException(404, 'This link is invalid, expired or revoked')
    if not isinstance(token, str) or not 20 <= len(token) <= 100:
        raise invalid
    now = datetime.now(timezone.utc)
    link = db.query(RoadmapShareLink).filter_by(token_hash=digest(token)).with_for_update().first()
    if link is None or link.revoked_at is not None or link.expires_at <= now:
        raise invalid
    link.access_count += 1
    link.last_accessed_at = now
    audit.record(db, None, action, subject_user_id=link.user_id, resource_type='roadmap_share_link',
                 resource_id=link.id)
    db.flush()
    return link


def status(link, now=None):
    now = now or datetime.now(timezone.utc)
    return 'revoked' if link.revoked_at else 'expired' if link.expires_at <= now else 'active'


# --------------------------------------------------------------------------- public view (allowlist)

SHARED_WHY = {
    'learning': 'Suggested learning resource for a skill in the target role.',
    'reassessment': 'Suggested assessment to confirm the current level of a skill.',
    'unresourced': 'No suitable learning resource is in the catalog yet for this skill.',
}
RESOURCE_FIELDS = ('id', 'title', 'url', 'resource_type', 'difficulty', 'language', 'access',
                   'estimated_duration_minutes')


def shared_view(view):
    """Only what a link holder needs to follow the plan.

    Excludes: account ids, the student's own feedback, learning goal, weekly hours, learning style,
    measured skill levels, gaps, priority scores and the rule explanations that quote them, and
    minutes spent. Resource progress percentages are kept (they are the plan's visible status) and
    are labelled as self-reported on the page.
    """
    milestones = []
    for m in view['milestones']:
        milestones.append(dict(
            position=m['position'], title=m['title'], kind=m['kind'], status=m['status'],
            skills=[s.get('skill_name') for s in m['skills'] if s.get('skill_name')],
            resources=[{**{k: r.get(k) for k in RESOURCE_FIELDS},
                        'progress': {'percent': r['progress']['percent'], 'status': r['progress']['status']}}
                       for r in m['resources']],
            estimated_effort_minutes=m['estimated_effort_minutes'],
            scheduled_start_week=m['scheduled_start_week'], scheduled_end_week=m['scheduled_end_week'],
            why=SHARED_WHY.get(m['kind'], '')))
    career = view.get('target_career') or {}
    return dict(title=view['title'], version=view['version'], status=view['status'],
                created_on=str(view['created_at'])[:10], review_on=view.get('review_on'),
                target_role=career.get('name') or view.get('target_role'), milestones=milestones)
