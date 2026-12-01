"""Original-assignment features: consent, academic records, progress report, QR links, referrals, staff views."""
import os
from datetime import date, datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import audit, rate_limit
from app.core.database import get_db
from app.services import learner_service
from app.core.permissions import require_admin, require_permission, require_staff, require_student
from app.models.campus import AcademicMark, AcademicSubject, AuditEvent, MentorReferral, RoadmapShareLink
from app.models.organization import Department
from app.models.learning_progress import LearningRoadmap
from app.models.student_profile import StudentProfile
from app.models.user import User
from app.schemas.academic import ImportWrite
from app.schemas.learning_progress import ReviewWrite, RoadmapRead
from app.services import (academic_service, consent_service, learning_progress_service, report_service, scope_service,
                          share_service)

router = APIRouter(tags=['Campus mentor'])


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


def synthetic_enabled():
    return os.getenv('ACADEMIC_SYNTHETIC_DATA', 'disabled').lower() == 'enabled'


# --------------------------------------------------------------------------- consent

class ConsentWrite(Strict):
    granted: bool
    channel: Literal['web', 'kiosk'] = 'web'


@router.get('/users/me/consents')
def consents(user=Depends(require_student), db: Session = Depends(get_db)):
    return consent_service.status(db, user.id)


@router.put('/users/me/consents/{purpose}')
def set_consent(purpose: Literal['academic_records', 'kiosk_session', 'share_with_mentor'], payload: ConsentWrite,
                user=Depends(require_student), db: Session = Depends(get_db)):
    consent_service.set_consent(db, user, purpose, payload.granted, payload.channel)
    db.commit()
    return consent_service.status(db, user.id)


# --------------------------------------------------------------------------- academic records

@router.get('/academic/me/summary')
def academic_summary(user=Depends(require_student), db: Session = Depends(get_db)):
    if not consent_service.granted(db, user.id, 'academic_records'):
        return dict(status='consent_required', rules=academic_service.RULES, subjects=[], strengths=[],
                    needs_attention=[], overall_percent=None, provenance=[],
                    data_notes=['Allow Trialshopy to use your academic records to see this analysis.'],
                    synthetic_data_available=synthetic_enabled())
    return {**academic_service.summary(db, user.id), 'synthetic_data_available': synthetic_enabled()}


@router.post('/academic/me/demo-records')
def load_demo_records(user=Depends(require_student), db: Session = Depends(get_db)):
    if not synthetic_enabled():
        raise HTTPException(403, 'Synthetic demonstration data is disabled on this deployment')
    if not consent_service.granted(db, user.id, 'academic_records'):
        raise HTTPException(409, 'Allow academic records to be used first')
    if academic_service.student_record_sources(db, user.id):
        raise HTTPException(409, 'Academic records already exist for this account')
    report = academic_service.load_synthetic(db, user)
    if not report['applied']:
        db.rollback()
        raise HTTPException(409, 'Synthetic records could not be loaded: they conflict with existing subjects')
    audit.record(db, user, 'academic.synthetic_loaded', subject_user_id=user.id, resource_type='academic_records',
                 accepted=report['accepted'])
    db.commit()
    return report


@router.post('/admin/academic/import')
def import_academic(payload: ImportWrite, user=Depends(require_permission('academic.import')), db: Session = Depends(get_db)):
    try:
        report = academic_service.import_records(
            db, payload.model_dump(), source='manual_import', reference=payload.source_reference, dry_run=payload.dry_run)
        if report['applied']:
            audit.record(db, user, 'academic.imported', resource_type='academic_records',
                         accepted=report['accepted'], reference=payload.source_reference)
            db.commit()
        else:
            db.rollback()
    except IntegrityError:
        # A concurrent writer added a conflicting record after validation: nothing from this batch is kept.
        db.rollback()
        raise HTTPException(409, 'The records changed during the import; nothing was saved. Validate and import again.')
    except Exception:
        db.rollback()
        raise
    return report


@router.post('/admin/academic/students/{user_id}/synthetic')
def admin_load_synthetic(user_id: UUID, user=Depends(require_permission('academic.import')), db: Session = Depends(get_db)):
    if not synthetic_enabled():
        raise HTTPException(403, 'Synthetic demonstration data is disabled on this deployment')
    student = db.query(User).filter_by(id=user_id).first()
    if student is None or student.role.name != 'student':
        raise HTTPException(404, 'Student not found')
    try:
        report = academic_service.load_synthetic(db, student)
    except academic_service.SyntheticLoadRefused as error:
        db.rollback()
        raise HTTPException(409, str(error))
    if report['status'] == 'rejected':
        db.rollback()
        raise HTTPException(409, 'Synthetic records could not be loaded: they conflict with existing subjects')
    if report['applied']:
        audit.record(db, user, 'academic.synthetic_loaded', subject_user_id=student.id,
                     resource_type='academic_records', accepted=report['accepted'])
    db.commit()
    return report


@router.get('/admin/academic/subjects')
def subjects(user=Depends(require_staff), db: Session = Depends(get_db)):
    return [dict(id=s.id, code=s.code, name=s.name, programme=s.programme, semester=s.semester, is_active=s.is_active)
            for s in db.query(AcademicSubject).order_by(AcademicSubject.code)]


@router.get('/staff/insights/academic')
def insights(user=Depends(require_staff), db: Session = Depends(get_db)):
    """Faculty see aggregates over their departments' students only; small groups are suppressed."""
    queue = scope_service.referral_query(db, user)
    referrals = {status: queue.filter(MentorReferral.status == status).count()
                 for status in ('open', 'in_review', 'closed')}
    settings = scope_service.settings(db)
    data = academic_service.aggregate(db, settings.aggregate_min_group_size, user_ids=scope_service.student_ids(db, user))
    db.commit()
    return {**data, 'referrals': referrals,
            'scope': 'all_departments' if scope_service.is_admin(user) else 'assigned_departments'}


# --------------------------------------------------------------------------- roadmap review, report, sharing

@router.put('/learning-progress/roadmaps/active/review', response_model=RoadmapRead)
def review(payload: ReviewWrite, user=Depends(require_student), db: Session = Depends(get_db)):
    result = learning_progress_service.set_review(db, user.id, payload.review_on, payload.student_feedback or None)
    db.commit()
    return result


@router.get('/reports/me/progress')
def progress_report(user=Depends(require_student), db: Session = Depends(get_db)):
    learning_progress_service.ensure_active(db, user.id)
    report = report_service.build(db, user.id)
    db.commit()
    return report


def pdf_response(content, name):
    return Response(content, media_type='application/pdf', headers={
        'Content-Disposition': f'attachment; filename="{name}"', 'Cache-Control': 'no-store'})


@router.get('/reports/me/progress.pdf')
def progress_report_pdf(user=Depends(require_student), db: Session = Depends(get_db)):
    learning_progress_service.ensure_active(db, user.id)
    report = report_service.build(db, user.id)
    audit.record(db, user, 'report.downloaded', subject_user_id=user.id, resource_type='progress_report')
    db.commit()
    return pdf_response(report_service.pdf(report), f"trialshopy-progress-{date.today().isoformat()}.pdf")


class ShareWrite(Strict):
    minutes: int = Field(default=24 * 60, ge=share_service.MIN_MINUTES, le=share_service.MAX_MINUTES)
    channel: Literal['web', 'kiosk'] = 'web'


def link_view(link):
    return dict(id=link.id, created_at=link.created_at, expires_at=link.expires_at, revoked_at=link.revoked_at,
                channel=link.channel, access_count=link.access_count, last_accessed_at=link.last_accessed_at,
                status=share_service.status(link))


@router.post('/learning-progress/share-links', status_code=201)
def create_link(payload: ShareWrite, user=Depends(require_student), db: Session = Depends(get_db)):
    learner_service.require_guardian_consent(db, user, 'Sharing your roadmap')
    learning_progress_service.ensure_active(db, user.id)
    created = share_service.create(db, user, payload.minutes, payload.channel)
    db.commit()
    return {**link_view(created['link']), 'url': created['url'], 'qr_svg': created['qr_svg'],
            'notice': 'This link is shown once. Anyone with it can view this roadmap until it expires or is revoked.'}


@router.get('/learning-progress/share-links')
def list_links(user=Depends(require_student), db: Session = Depends(get_db)):
    rows = db.query(RoadmapShareLink).filter_by(user_id=user.id).order_by(RoadmapShareLink.created_at.desc()).limit(50)
    return [link_view(row) for row in rows]


@router.delete('/learning-progress/share-links/{link_id}')
def revoke_link(link_id: UUID, user=Depends(require_student), db: Session = Depends(get_db)):
    link = share_service.revoke(db, user, link_id)
    db.commit()
    return link_view(link)


class TokenRead(Strict):
    token: str = Field(min_length=1, max_length=200)


def shared_payload(db, link):
    roadmap = db.get(LearningRoadmap, link.roadmap_id)
    owner = db.get(User, link.user_id)
    return roadmap, owner


SHARED_LIMIT, SHARED_WINDOW = 30, 60


def shared_guard(request):
    # Per-IP throttle for the public endpoints (token guessing is infeasible, but bound the work anyway).
    rate_limit.enforce('shared-roadmap', rate_limit.client_ip(request), limit=SHARED_LIMIT, window=SHARED_WINDOW)


@router.post('/shared/roadmap')
def shared_roadmap(payload: TokenRead, request: Request, db: Session = Depends(get_db)):
    shared_guard(request)
    link = share_service.resolve(db, payload.token)
    roadmap, owner = shared_payload(db, link)
    view = share_service.shared_view(learning_progress_service.render(db, roadmap))
    db.commit()
    return dict(student_first_name=owner.full_name.split()[0] if owner and owner.full_name.strip() else None,
                plan_reference=report_service.plan_reference(roadmap.id), expires_at=link.expires_at,
                is_current_version=roadmap.is_active, roadmap=view,
                notice='Read-only roadmap shared by the student. Academic records, skill levels, private notes and '
                       'account details are not included.')


@router.post('/shared/roadmap/pdf')
def shared_roadmap_pdf(payload: TokenRead, request: Request, db: Session = Depends(get_db)):
    shared_guard(request)
    link = share_service.resolve(db, payload.token, 'share_link.pdf_downloaded')
    roadmap, _ = shared_payload(db, link)
    report = report_service.build(db, link.user_id, roadmap, audience='shared_link')
    db.commit()
    return pdf_response(report_service.pdf(report), 'trialshopy-roadmap.pdf')


# --------------------------------------------------------------------------- human mentor referrals

class ReferralWrite(Strict):
    category: Literal['academic', 'career', 'wellbeing', 'accessibility', 'other']
    message: str = Field(min_length=10, max_length=2000)
    share_progress_report: bool = False
    preferred_contact: str | None = Field(default=None, max_length=200)


class ReferralUpdate(Strict):
    status: Literal['open', 'in_review', 'closed'] | None = None
    staff_note: str | None = Field(default=None, max_length=2000)
    assign_to_me: bool = False
    # Administrators only: assign to a faculty member of the request's department.
    assign_to: UUID | None = None


CRISIS_NOTICE = ('If you are in immediate danger or thinking about harming yourself, contact emergency services (112) '
                 'or the Tele-MANAS mental health helpline (14416) now, and reach out to your campus counselling service. '
                 'This request is not monitored around the clock.')


def referral_view(row, *, staff=False, db=None):
    data = dict(id=row.id, category=row.category, message=row.message, status=row.status,
                share_progress_report=row.share_progress_report, preferred_contact=row.preferred_contact,
                created_at=row.created_at, updated_at=row.updated_at, closed_at=row.closed_at,
                staff_note=row.staff_note, assigned=row.assigned_to_id is not None)
    if row.category == 'wellbeing':
        data['safety_notice'] = CRISIS_NOTICE
    if staff:
        student = db.get(User, row.user_id)
        profile = db.query(StudentProfile).filter_by(user_id=row.user_id).first()
        department_id = scope_service.referral_department_id(db, row)
        department = db.get(Department, department_id) if department_id else None
        data.update(student=dict(id=student.id, full_name=student.full_name, email=student.email,
                                 field_of_study=profile.field_of_study if profile else None,
                                 institution=profile.institution if profile else None),
                    department=dict(id=department.id, code=department.code, name=department.name)
                    if department else None,
                    assigned_to_me=None)
    return data


@router.post('/referrals', status_code=201)
def create_referral(payload: ReferralWrite, user=Depends(require_student), db: Session = Depends(get_db)):
    if db.query(MentorReferral).filter(MentorReferral.user_id == user.id, MentorReferral.status != 'closed').count() >= 5:
        raise HTTPException(409, 'You already have 5 open requests; staff will respond to those first')
    if payload.share_progress_report:
        # Asking a person for help is always allowed; attaching a report is data sharing.
        learner_service.require_guardian_consent(db, user, 'Sharing your progress report')
    row = MentorReferral(user_id=user.id, status='open', department_id=scope_service.student_department_id(db, user.id),
                         **payload.model_dump())
    db.add(row)
    if payload.share_progress_report:
        consent_service.set_consent(db, user, 'share_with_mentor', True, 'web')
    db.flush()
    audit.record(db, user, 'referral.created', subject_user_id=user.id, resource_type='mentor_referral',
                 resource_id=row.id, category=payload.category, shares_report=payload.share_progress_report)
    db.commit()
    return referral_view(row)


@router.get('/referrals/me')
def my_referrals(user=Depends(require_student), db: Session = Depends(get_db)):
    rows = db.query(MentorReferral).filter_by(user_id=user.id).order_by(MentorReferral.created_at.desc()).limit(50)
    return [referral_view(row) for row in rows]


@router.get('/staff/referrals')
def staff_referrals(status: Literal['open', 'in_review', 'closed'] | None = None, offset: int = Query(0, ge=0),
                    limit: int = Query(50, ge=1, le=100), user=Depends(require_permission('support.manage', faculty=True)), db: Session = Depends(get_db)):
    query = scope_service.referral_query(db, user)
    if status:
        query = query.filter(MentorReferral.status == status)
    rows = query.order_by(MentorReferral.created_at).offset(offset).limit(limit).all()
    audit.record(db, user, 'referral.queue_viewed', resource_type='mentor_referral', count=len(rows))
    db.commit()
    result = []
    for row in rows:
        view = referral_view(row, staff=True, db=db)
        view['assigned_to_me'] = row.assigned_to_id == user.id
        result.append(view)
    return result


@router.patch('/staff/referrals/{referral_id}')
def update_referral(referral_id: UUID, payload: ReferralUpdate, user=Depends(require_permission('support.manage', faculty=True)), db: Session = Depends(get_db)):
    row = scope_service.referral_query(db, user).filter(MentorReferral.id == referral_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, 'Referral not found')
    admin = scope_service.is_admin(user)
    if not admin and row.assigned_to_id not in (None, user.id):
        raise HTTPException(403, 'This request is assigned to another mentor; ask an administrator to reassign it')
    if payload.assign_to is not None:
        if not admin:
            raise HTTPException(403, 'Only administrators can assign requests to other staff')
        assignee = db.get(User, payload.assign_to)
        if assignee is None or assignee.role is None or assignee.role.name != 'faculty' or not assignee.is_active:
            raise HTTPException(422, 'Requests can be assigned only to an active faculty member')
        scope = scope_service.department_ids(db, assignee)
        department_id = scope_service.referral_department_id(db, row)
        if department_id is None or department_id not in scope:
            raise HTTPException(422, "The faculty member is not assigned to the student's department")
        row.assigned_to_id = assignee.id
    if payload.assign_to_me:
        row.assigned_to_id = user.id
    if payload.staff_note is not None:
        row.staff_note = payload.staff_note or None
    if payload.status is not None and payload.status != row.status:
        row.status = payload.status
        row.closed_at = datetime.now(timezone.utc) if payload.status == 'closed' else None
    audit.record(db, user, 'referral.updated', subject_user_id=row.user_id, resource_type='mentor_referral',
                 resource_id=row.id, status=row.status, assigned=payload.assign_to_me or None,
                 assigned_to=str(payload.assign_to) if payload.assign_to else None)
    db.commit()
    view = referral_view(row, staff=True, db=db)
    view['assigned_to_me'] = row.assigned_to_id == user.id
    return view


@router.get('/staff/referrals/{referral_id}/report')
def referral_report(referral_id: UUID, user=Depends(require_permission('support.manage', faculty=True)), db: Session = Depends(get_db)):
    row = scope_service.referral_query(db, user).filter(MentorReferral.id == referral_id).first()
    if row is None:
        raise HTTPException(404, 'Referral not found')
    if not row.share_progress_report or not consent_service.granted(db, row.user_id, 'share_with_mentor'):
        raise HTTPException(403, 'The student has not shared a progress report with this request')
    report = report_service.build(db, row.user_id, audience='staff')
    audit.record(db, user, 'report.viewed_by_staff', subject_user_id=row.user_id, resource_type='mentor_referral',
                 resource_id=row.id)
    db.commit()
    return report


# --------------------------------------------------------------------------- audit log and authorized lookup

@router.get('/staff/students')
def assigned_students(search: str = Query('', max_length=100), offset: int = Query(0, ge=0),
                      limit: int = Query(50, ge=1, le=100),
                      user=Depends(require_permission('learners.manage', faculty=True)), db: Session = Depends(get_db)):
    from app.models.role import Role
    from app.models.intelligence import AssessmentAttempt
    from sqlalchemy import or_
    query = db.query(User).join(Role).filter(Role.name == 'student')
    scope = learner_service.visible_student_filter(db, user, User.id)
    if scope is not None:
        query = query.filter(scope)
    if search.strip():
        query = query.filter(or_(User.full_name.icontains(search.strip(), autoescape=True),
                                 User.email.icontains(search.strip(), autoescape=True)))
    total = query.count()
    rows = query.order_by(User.full_name, User.id).offset(offset).limit(limit).all()
    result = []
    for student in rows:
        profile = db.query(StudentProfile).filter_by(user_id=student.id).first()
        result.append(dict(id=student.id, full_name=student.full_name, email=student.email,
                           learner_type=profile.learner_type if profile else None,
                           onboarding_status=profile.onboarding_status if profile else 'not_started',
                           completed_assessments=db.query(AssessmentAttempt).filter_by(user_id=student.id, status='completed').count(),
                           report_shared=any(c['purpose'] == 'share_with_mentor' and c['granted']
                                             for c in consent_service.status(db, student.id))))
    audit.record(db, user, 'students.roster_viewed', resource_type='user', count=len(rows))
    db.commit()
    return dict(items=result, total=total, offset=offset, limit=limit)


@router.get('/staff/students/{student_id}/progress')
def assigned_progress(student_id: UUID, user=Depends(require_permission('learners.manage', faculty=True)),
                      db: Session = Depends(get_db)):
    student = db.get(User, student_id)
    if (student is None or student.role.name != 'student'
            or not learner_service.staff_can_see_student(db, user, student_id)):
        raise HTTPException(404, 'Student not found')
    if not any(c['purpose'] == 'share_with_mentor' and c['granted'] for c in consent_service.status(db, student_id)):
        raise HTTPException(403, 'This learner has not consented to share their progress with staff')
    result = report_service.build(db, student_id, audience='staff')
    audit.record(db, user, 'student.progress_viewed', subject_user_id=student_id,
                 resource_type='user', resource_id=student_id)
    db.commit()
    return result


@router.get('/staff/me/activity')
def own_activity(user=Depends(require_staff), db: Session = Depends(get_db), offset: int = Query(0, ge=0)):
    rows = db.query(AuditEvent).filter_by(actor_user_id=user.id).order_by(AuditEvent.created_at.desc(), AuditEvent.id).offset(offset).limit(50)
    return [dict(id=r.id, created_at=r.created_at, action=r.action, resource_type=r.resource_type) for r in rows]

@router.get('/admin/audit-events')
def audit_events(action: str | None = Query(None, max_length=80), offset: int = Query(0, ge=0),
                 limit: int = Query(50, ge=1, le=200), user=Depends(require_permission('audit.view')), db: Session = Depends(get_db)):
    query = db.query(AuditEvent)
    if action:
        query = query.filter(AuditEvent.action.startswith(action, autoescape=True))
    rows = query.order_by(AuditEvent.created_at.desc(), AuditEvent.id).offset(offset).limit(limit).all()
    return [dict(id=r.id, created_at=r.created_at, actor_user_id=r.actor_user_id, actor_role=r.actor_role,
                 action=r.action, subject_user_id=r.subject_user_id, resource_type=r.resource_type,
                 resource_id=r.resource_id, details=r.details) for r in rows]


@router.get('/admin/students/{user_id}/overview')
def student_overview(user_id: UUID, user=Depends(require_permission('learners.manage')), db: Session = Depends(get_db)):
    """Operational lookup only: no Mentor conversations, no answers, no academic marks."""
    student = db.query(User).filter_by(id=user_id).first()
    if student is None or student.role.name != 'student':
        raise HTTPException(404, 'Student not found')
    profile = db.query(StudentProfile).filter_by(user_id=user_id).first()
    roadmap = db.query(LearningRoadmap).filter_by(user_id=user_id, is_active=True).first()
    audit.record(db, user, 'student.overview_viewed', subject_user_id=user_id, resource_type='user', resource_id=user_id)
    db.commit()
    return dict(id=student.id, full_name=student.full_name, email=student.email, is_active=student.is_active,
                is_verified=student.is_verified, created_at=student.created_at,
                onboarding_status=profile.onboarding_status if profile else 'not_started',
                target_role=profile.target_role if profile else None,
                department_id=profile.department_id if profile else None,
                has_active_roadmap=roadmap is not None, roadmap_version=roadmap.version if roadmap else None,
                academic_records=db.query(AcademicMark).filter_by(user_id=user_id).count(),
                consents={c['purpose']: c['granted'] for c in consent_service.status(db, user_id)},
                open_referrals=db.query(MentorReferral).filter(MentorReferral.user_id == user_id,
                                                               MentorReferral.status != 'closed').count(),
                privacy_note='Mentor conversations and detailed records are not visible to administrators.')
