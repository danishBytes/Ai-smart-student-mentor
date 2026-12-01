"""Student data export, account deletion and retention cleanup.

Software support for data-subject requests. Retention periods here are conservative technical
defaults (expired credentials and links), not a legal retention policy: the institution must decide
how long audit events, referrals and conversations are kept (see SECURITY_AND_PRIVACY.md).
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_

from app.core import audit
from app.models import intelligence as m
from app.models.campus import (AcademicEnrolment, AcademicMark, AttendanceRecord, AuditEvent, ConsentRecord,
                               MentorReferral, RoadmapShareLink)
from app.models.email_verification import EmailVerification
from app.models.learning_progress import LearningRoadmap, ResourceProgress
from app.models.mentor import Conversation, MentorRequest, Message
from app.models.password_reset import PasswordReset
from app.models.refresh_session import RefreshSession
from app.models.student_profile import StudentProfile
from app.models.user import User
from app.models.skill_practice import SkillPracticeEvidence
from app.services.learning_progress_service import render

EXPORT_VERSION = 'student-export-v1'
PROFILE_FIELDS = ('education_level', 'qualification', 'institution', 'field_of_study', 'current_year',
                  'experience_level', 'target_role', 'learning_goal', 'preferred_learning_style',
                  'weekly_learning_hours', 'bio', 'technical_skills', 'projects', 'portfolio_links',
                  'learning_interests', 'target_roles', 'onboarding_status', 'profile_completed_at',
                  'created_at', 'updated_at')


def _rows(query, fields):
    return [{f: getattr(row, f) for f in fields} for row in query]


def export(db, user):
    """Everything stored about the student, excluding secrets (password hash, token/OTP hashes)."""
    profile = db.query(StudentProfile).filter_by(user_id=user.id).first()
    attempts = db.query(m.AssessmentAttempt).filter_by(user_id=user.id).order_by(m.AssessmentAttempt.started_at).all()
    conversations = db.query(Conversation).filter_by(user_id=user.id).order_by(Conversation.created_at).all()
    roadmaps = db.query(LearningRoadmap).filter_by(user_id=user.id).order_by(LearningRoadmap.version).all()
    data = dict(
        export_version=EXPORT_VERSION, generated_at=datetime.now(timezone.utc),
        account=dict(id=user.id, full_name=user.full_name, email=user.email, role=user.role.name,
                     is_active=user.is_active, is_verified=user.is_verified, created_at=user.created_at,
                     sign_in_methods=[x for x, on in (('password', bool(user.hashed_password)),
                                                      ('google', bool(user.google_sub))) if on]),
        profile={f: getattr(profile, f) for f in PROFILE_FIELDS} if profile else None,
        consents=_rows(db.query(ConsentRecord).filter_by(user_id=user.id).order_by(ConsentRecord.created_at),
                       ('purpose', 'granted', 'notice_version', 'channel', 'created_at')),
        academic=dict(
            marks=[dict(subject=r.subject.code, subject_name=r.subject.name, assessment_name=r.assessment_name,
                        assessment_type=r.assessment_type, score=float(r.score), max_score=float(r.max_score),
                        assessed_on=r.assessed_on, source=r.source, source_reference=r.source_reference,
                        synced_at=r.synced_at)
                   for r in db.query(AcademicMark).filter_by(user_id=user.id).order_by(AcademicMark.assessed_on)],
            attendance=[dict(subject=r.subject.code, period_start=r.period_start, period_end=r.period_end,
                             sessions_held=r.sessions_held, sessions_attended=r.sessions_attended, source=r.source,
                             synced_at=r.synced_at)
                        for r in db.query(AttendanceRecord).filter_by(user_id=user.id)],
            enrolments=[dict(subject=r.subject.code, term=r.term, source=r.source, synced_at=r.synced_at)
                        for r in db.query(AcademicEnrolment).filter_by(user_id=user.id)]),
        assessments=[dict(assessment=a.assessment.title, status=a.status, score=a.score, max_score=a.max_score,
                          rubric_version=a.rubric_version, difficulty=a.difficulty_snapshot,
                          started_at=a.started_at, completed_at=a.completed_at) for a in attempts],
        practical_evidence=_rows(db.query(SkillPracticeEvidence).filter_by(user_id=user.id).order_by(SkillPracticeEvidence.created_at),
                                 ('skill_id', 'source', 'difficulty', 'title', 'description', 'url', 'status',
                                  'tests_passed', 'tests_total', 'review_note', 'reviewed_at', 'created_at', 'rubric_version')),
        skill_evidence=[dict(skill=e.skill.name, measured_level=e.measured_level, recorded_at=e.recorded_at, rubric_version=e.rubric_version)
                        for e in db.query(m.StudentSkillEvidence).filter_by(user_id=user.id)],
        roadmaps=[render(db, r) for r in roadmaps],
        resource_progress=_rows(db.query(ResourceProgress).filter_by(user_id=user.id),
                                ('resource_id', 'percent', 'minutes_spent', 'completed_at', 'completion_source')),
        mentor_conversations=[dict(title=c.title, created_at=c.created_at, messages=_rows(
            db.query(Message).filter_by(conversation_id=c.id).order_by(Message.created_at, Message.id),
            ('role', 'content', 'citations', 'created_at'))) for c in conversations],
        support_requests=_rows(db.query(MentorReferral).filter_by(user_id=user.id).order_by(MentorReferral.created_at),
                               ('category', 'message', 'status', 'share_progress_report', 'preferred_contact',
                                'staff_note', 'created_at', 'closed_at')),
        share_links=_rows(db.query(RoadmapShareLink).filter_by(user_id=user.id).order_by(RoadmapShareLink.created_at),
                          ('created_at', 'expires_at', 'revoked_at', 'channel', 'access_count', 'last_accessed_at')),
        access_log=_rows(db.query(AuditEvent).filter_by(subject_user_id=user.id).order_by(AuditEvent.created_at),
                         ('created_at', 'action', 'actor_role', 'resource_type')),
        not_included=['Password hash, refresh-token, OTP and share-link token hashes (security secrets).',
                      'Identities of staff in the access log (roles are shown).'],
    )
    audit.record(db, user, 'data.exported', subject_user_id=user.id, resource_type='user', resource_id=user.id)
    return data


def delete_account(db, user):
    """Delete the student and everything that belongs to them.

    Rows without ON DELETE CASCADE (assessment evidence, responses, attempts) are removed first.
    Audit events keep the action but lose the user reference (ON DELETE SET NULL).
    """
    db.query(User).filter_by(id=user.id).with_for_update().one()
    attempt_ids = [a.id for a in db.query(m.AssessmentAttempt.id).filter_by(user_id=user.id)]
    db.query(m.StudentSkillEvidence).filter_by(user_id=user.id).delete(synchronize_session=False)
    db.query(SkillPracticeEvidence).filter_by(user_id=user.id).delete(synchronize_session=False)
    if attempt_ids:
        db.query(m.AssessmentResponse).filter(m.AssessmentResponse.attempt_id.in_(attempt_ids)).delete(
            synchronize_session=False)
        db.query(m.AssessmentDraft).filter(m.AssessmentDraft.attempt_id.in_(attempt_ids)).delete(
            synchronize_session=False)
        db.query(m.AssessmentAttempt).filter(m.AssessmentAttempt.id.in_(attempt_ids)).delete(synchronize_session=False)
    audit.record(db, None, 'account.deleted', resource_type='user', role='student')
    db.delete(db.get(User, user.id))
    db.flush()


RETENTION_DEFAULTS = dict(share_link_days=30, credential_days=7, mentor_request_days=1)


def retention_cleanup(db, *, dry_run=True, now=None, **days):
    """Delete expired operational records. Never touches academic data, conversations or audit events."""
    now = now or datetime.now(timezone.utc)
    cfg = {**RETENTION_DEFAULTS, **{k: v for k, v in days.items() if v is not None}}
    link_cutoff = now - timedelta(days=cfg['share_link_days'])
    credential_cutoff = now - timedelta(days=cfg['credential_days'])
    targets = {
        'roadmap_share_links': db.query(RoadmapShareLink).filter(or_(
            RoadmapShareLink.expires_at < link_cutoff, RoadmapShareLink.revoked_at < link_cutoff)),
        'refresh_sessions': db.query(RefreshSession).filter(or_(
            RefreshSession.expires_at < credential_cutoff, RefreshSession.revoked_at < credential_cutoff)),
        'email_verifications': db.query(EmailVerification).filter(EmailVerification.expires_at < credential_cutoff),
        'password_resets': db.query(PasswordReset).filter(PasswordReset.expires_at < credential_cutoff),
        'mentor_requests': db.query(MentorRequest).filter(
            MentorRequest.created_at < now - timedelta(days=cfg['mentor_request_days'])),
    }
    counts = {name: query.count() for name, query in targets.items()}
    if not dry_run:
        for query in targets.values():
            query.delete(synchronize_session=False)
        audit.record(db, None, 'retention.cleanup', resource_type='system', **counts)
        db.flush()
    return dict(dry_run=dry_run, cutoffs=cfg, deleted=counts if not dry_run else {}, would_delete=counts)
