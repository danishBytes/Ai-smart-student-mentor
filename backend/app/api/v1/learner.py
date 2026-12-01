"""Learner verification workflows, guardian consent and the public contact form."""
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core import audit, rate_limit
from app.core.database import get_db
from app.core.permissions import require_permission, require_student, require_super_admin
from app.core.security import get_current_user_optional
from app.models.campus import AuditEvent
from app.models.role import Role
from app.models.learner import DOCUMENT_TYPES, AcademicDocument, ContactMessage
from app.models.student_profile import StudentProfile
from app.models.user import User
from app.services import learner_service as learners
from app.services.email_service import send_plain_email

logger = logging.getLogger(__name__)
router = APIRouter(tags=['Learner verification'])
reviewer = require_permission('academic.verify', faculty=True)


class DocumentRead(BaseModel):
    id: UUID
    document_type: str
    title: str
    original_filename: str
    content_type: str
    size_bytes: int
    status: str
    review_reason: str | None
    reviewed_at: datetime | None
    created_at: datetime


class StaffDocumentRead(DocumentRead):
    user_id: UUID
    student_name: str
    student_email: str | None
    institution: str | None
    enrollment_number: str | None


class Review(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    decision: Literal['verified', 'rejected']
    reason: str | None = Field(default=None, max_length=1000)


def document_view(row):
    return DocumentRead.model_validate(row, from_attributes=True)


# ------------------------------------------------------------ learner: documents

@router.get('/users/me/academic-documents', response_model=list[DocumentRead])
def my_documents(user=Depends(require_student), db: Session = Depends(get_db)):
    rows = db.query(AcademicDocument).filter_by(user_id=user.id).order_by(AcademicDocument.created_at.desc())
    return [document_view(row) for row in rows]


@router.post('/users/me/academic-documents', response_model=DocumentRead, status_code=201)
async def upload_document(request: Request, document_type: str = Form(...), title: str = Form(..., min_length=2, max_length=150),
                          file: UploadFile = File(...), user=Depends(require_student), db: Session = Depends(get_db)):
    if document_type not in DOCUMENT_TYPES:
        raise HTTPException(422, 'Unknown document type')
    rate_limit.enforce('document-upload', str(user.id), limit=20, window=3600)
    content = await file.read(learners.MAX_DOCUMENT_BYTES + 1)
    try:
        row = learners.store_document(db, user, document_type=document_type, title=title,
                                      filename=file.filename or 'document', content=content)
        output = document_view(row)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return output


@router.get('/users/me/academic-documents/{document_id}/file')
def my_document_file(document_id: UUID, user=Depends(require_student), db: Session = Depends(get_db)):
    row = db.query(AcademicDocument).filter_by(id=document_id, user_id=user.id).first()
    if row is None:
        raise HTTPException(404, 'Document not found')
    return file_response(row)


@router.delete('/users/me/academic-documents/{document_id}', status_code=204)
def withdraw_document(document_id: UUID, user=Depends(require_student), db: Session = Depends(get_db)):
    row = db.query(AcademicDocument).filter_by(id=document_id, user_id=user.id).with_for_update().first()
    if row is None:
        raise HTTPException(404, 'Document not found')
    if row.status != 'pending':
        raise HTTPException(409, 'Reviewed documents are kept as evidence and cannot be withdrawn here.')
    db.delete(row)
    audit.record(db, user, 'academic_document.withdrawn', subject_user_id=user.id,
                 resource_type='academic_document', resource_id=document_id)
    db.commit()
    learners.delete_document_file(row)


def file_response(row):
    content = learners.read_document(row)
    extension = {'application/pdf': 'pdf', 'image/png': 'png', 'image/jpeg': 'jpg'}[row.content_type]
    return Response(content, media_type=row.content_type, headers={
        'Content-Disposition': f'attachment; filename="academic-document.{extension}"',
        'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})


# ------------------------------------------------------------ learner: institution association

@router.post('/users/me/institution-association')
def request_institution_association(user=Depends(require_student), db: Session = Depends(get_db)):
    profile = learners.profile_of(db, user.id, lock=True)
    if profile is None or profile.learner_type != 'college':
        raise HTTPException(409, 'Institution association is for college or university learners.')
    if not (profile.institution and profile.enrollment_number):
        raise HTTPException(422, 'Add your institution and enrolment number to your profile first.')
    if profile.institution_status in ('pending', 'verified'):
        raise HTTPException(409, 'Your institution association is already ' + profile.institution_status + '.')
    profile.institution_status = 'pending'
    profile.institution_status_reason = None
    audit.record(db, user, 'institution_association.requested', subject_user_id=user.id)
    db.commit()
    return {'institution_status': 'pending'}


# ------------------------------------------------------------ staff: review

@router.get('/staff/academic-documents', response_model=list[StaffDocumentRead])
def staff_documents(status: Literal['pending', 'verified', 'rejected'] = 'pending', user=Depends(reviewer),
                    db: Session = Depends(get_db), limit: int = Query(100, ge=1, le=200)):
    query = (db.query(AcademicDocument, User, StudentProfile).join(User, User.id == AcademicDocument.user_id)
             .outerjoin(StudentProfile, StudentProfile.user_id == User.id).filter(AcademicDocument.status == status))
    scope = learners.visible_student_filter(db, user, AcademicDocument.user_id)
    if scope is not None:
        query = query.filter(scope)
    rows = query.order_by(AcademicDocument.created_at).limit(limit).all()
    return [StaffDocumentRead(**document_view(doc).model_dump(), user_id=doc.user_id, student_name=student.full_name,
                              student_email=student.email, institution=profile.institution if profile else None,
                              enrollment_number=profile.enrollment_number if profile else None)
            for doc, student, profile in rows]


def staff_document(db, user, document_id, lock=False):
    query = db.query(AcademicDocument).filter_by(id=document_id)
    if lock:
        query = query.with_for_update()
    row = query.first()
    # Out-of-scope documents look exactly like missing ones.
    if row is None or not learners.staff_can_see_student(db, user, row.user_id):
        raise HTTPException(404, 'Document not found')
    return row


@router.get('/staff/academic-documents/{document_id}/file')
def staff_document_file(document_id: UUID, user=Depends(reviewer), db: Session = Depends(get_db)):
    row = staff_document(db, user, document_id)
    audit.record(db, user, 'academic_document.viewed', subject_user_id=row.user_id,
                 resource_type='academic_document', resource_id=row.id)
    db.commit()
    return file_response(row)


@router.post('/staff/academic-documents/{document_id}/review', response_model=DocumentRead)
def review_document(document_id: UUID, payload: Review, user=Depends(reviewer), db: Session = Depends(get_db)):
    try:
        row = staff_document(db, user, document_id, lock=True)
        learners.review_document(db, user, row, payload.decision, payload.reason)
        db.flush()
        output = document_view(row)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return output


@router.get('/staff/institution-requests')
def institution_requests(status: Literal['pending', 'verified', 'rejected'] = 'pending', user=Depends(reviewer),
                         db: Session = Depends(get_db)):
    query = (db.query(StudentProfile, User).join(User, User.id == StudentProfile.user_id)
             .filter(StudentProfile.institution_status == status))
    scope = learners.visible_student_filter(db, user, StudentProfile.user_id)
    if scope is not None:
        query = query.filter(scope)
    return [dict(user_id=student.id, student_name=student.full_name, student_email=student.email,
                 institution=profile.institution, enrollment_number=profile.enrollment_number,
                 course=profile.qualification, branch=profile.field_of_study, current_year=profile.current_year,
                 semester=profile.semester, graduation_year=profile.graduation_year,
                 status=profile.institution_status, reason=profile.institution_status_reason,
                 documents=db.query(AcademicDocument).filter_by(user_id=student.id).count())
            for profile, student in query.order_by(StudentProfile.updated_at).limit(200)]


@router.post('/staff/institution-requests/{user_id}/review')
def review_institution(user_id: UUID, payload: Review, user=Depends(reviewer), db: Session = Depends(get_db)):
    if not learners.staff_can_see_student(db, user, user_id):
        raise HTTPException(404, 'Request not found')
    profile = learners.profile_of(db, user_id, lock=True)
    if profile is None:
        raise HTTPException(404, 'Request not found')
    try:
        learners.review_institution(db, user, profile, payload.decision, payload.reason)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {'institution_status': profile.institution_status}


# ------------------------------------------------------------ guardian consent

class GuardianRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    guardian_email: EmailStr


class GuardianToken(BaseModel):
    model_config = ConfigDict(extra='forbid')
    token: str = Field(min_length=20, max_length=200)


class GuardianDecision(GuardianToken):
    decision: bool
    confirm_relationship: bool = False


@router.post('/users/me/guardian-consent', status_code=202)
def request_guardian_consent(payload: GuardianRequest, user=Depends(require_student), db: Session = Depends(get_db)):
    rate_limit.enforce('guardian-request', str(user.id), limit=5, window=3600)
    try:
        token = learners.start_guardian_request(db, user, payload.guardian_email)
        subject, body = learners.guardian_message(user, token)
        send_plain_email(payload.guardian_email, subject, body)
        db.commit()
    except RuntimeError:
        db.rollback()
        raise HTTPException(503, 'The consent email could not be sent. Please try again later.') from None
    except Exception:
        db.rollback()
        raise
    return {'message': 'We emailed your parent or guardian a link to review and confirm.', 'guardian_consent_status': 'pending'}


@router.post('/guardian-consent/details')
def guardian_details(payload: GuardianToken, request: Request, db: Session = Depends(get_db)):
    rate_limit.enforce('guardian-link', rate_limit.client_ip(request), limit=30, window=900)
    profile = learners.guardian_profile_for_token(db, payload.token)
    learner = db.get(User, profile.user_id)
    return {'learner_first_name': (learner.full_name or '').split()[0] if learner else '',
            'learner_type': profile.learner_type, 'age_band': profile.age_band}


@router.post('/guardian-consent/decision')
def guardian_decision(payload: GuardianDecision, request: Request, db: Session = Depends(get_db)):
    rate_limit.enforce('guardian-link', rate_limit.client_ip(request), limit=30, window=900)
    if payload.decision and not payload.confirm_relationship:
        raise HTTPException(422, 'Please confirm that you are the parent or legal guardian.')
    try:
        profile = learners.confirm_guardian(db, payload.token, payload.decision)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {'guardian_consent_status': profile.guardian_consent_status}


# ------------------------------------------------------------ public contact form

class ContactWrite(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    topic: Literal['general', 'learner_support', 'institution', 'privacy', 'technical'] = 'general'
    subject: str = Field(min_length=3, max_length=150, pattern=r'^[^\r\n]+$')
    message: str = Field(min_length=10, max_length=5000)
    # Honeypot: real people never see or fill this field.
    website: str | None = Field(default=None, max_length=200)


@router.post('/contact', status_code=202)
def submit_contact(payload: ContactWrite, request: Request, db: Session = Depends(get_db),
                   user=Depends(get_current_user_optional)):
    rate_limit.enforce('contact', rate_limit.client_ip(request), limit=5, window=3600)
    accepted = {'message': 'Thank you. Your message was received and our team will reply by email.'}
    if payload.website:
        return accepted
    row = ContactMessage(name=payload.name, email=payload.email.lower(), topic=payload.topic, subject=payload.subject,
                         message=payload.message, user_id=user.id if user else None)
    db.add(row)
    db.commit()
    recipient = os.getenv('CONTACT_TO_EMAIL')
    if recipient:
        try:
            send_plain_email(recipient, f'Trialshopy contact ({payload.topic}): {payload.subject}',
                             f'From: {payload.name} <{payload.email}>\nTopic: {payload.topic}\n\n{payload.message}',
                             reply_to=payload.email)
        except RuntimeError:
            # Stored already; staff see it in the portal even when email notification fails.
            logger.warning('Contact notification email failed; message %s is stored', row.id)
    return accepted


class ContactUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    status: Literal['new', 'in_progress', 'closed']
    staff_note: str | None = Field(default=None, max_length=2000)


@router.get('/admin/contact-messages')
def contact_messages(status: Literal['new', 'in_progress', 'closed'] | None = None,
                     user=Depends(require_permission('support.manage')), db: Session = Depends(get_db)):
    query = db.query(ContactMessage)
    if status:
        query = query.filter_by(status=status)
    return [dict(id=row.id, name=row.name, email=row.email, topic=row.topic, subject=row.subject, message=row.message,
                 status=row.status, staff_note=row.staff_note, created_at=row.created_at)
            for row in query.order_by(ContactMessage.created_at.desc()).limit(200)]


@router.patch('/admin/contact-messages/{message_id}')
def update_contact_message(message_id: UUID, payload: ContactUpdate,
                           user=Depends(require_permission('support.manage')), db: Session = Depends(get_db)):
    row = db.query(ContactMessage).filter_by(id=message_id).with_for_update().first()
    if row is None:
        raise HTTPException(404, 'Message not found')
    row.status = payload.status
    row.staff_note = payload.staff_note
    row.handled_by_id = user.id
    audit.record(db, user, 'contact_message.updated', resource_type='contact_message', resource_id=row.id,
                 status=payload.status)
    db.commit()
    return {'status': row.status}


# ------------------------------------------------------------ super administrator overview

@router.get('/super-admin/overview')
def super_admin_overview(user=Depends(require_super_admin), db: Session = Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    roles = dict(db.query(Role.name, func.count(User.id)).outerjoin(User, User.role_id == Role.id).group_by(Role.name))
    category = func.coalesce(StudentProfile.learner_type, 'unspecified').label('category')
    learner_types = dict(db.query(category, func.count()).group_by(category))
    actions = dict(db.query(AuditEvent.action, func.count()).filter(AuditEvent.created_at >= since)
                   .filter(AuditEvent.action.in_(['staff.login', 'staff.login_failed', 'staff.created',
                                                  'staff.password_reset', 'staff.updated']))
                   .group_by(AuditEvent.action))
    try:
        db.execute(text('SELECT 1'))
        database = 'ok'
    except Exception:
        database = 'unavailable'
    return {
        'accounts_by_role': roles,
        'learners_by_type': learner_types,
        'staff_without_username': db.query(User).join(Role).filter(
            Role.name.in_(['faculty', 'admin', 'super_admin']), User.username.is_(None)).count(),
        'staff_pending_password_change': db.query(User).filter(User.must_change_password.is_(True)).count(),
        'pending_documents': db.query(AcademicDocument).filter_by(status='pending').count(),
        'pending_institution_requests': db.query(StudentProfile).filter_by(institution_status='pending').count(),
        'minors_awaiting_guardian': db.query(StudentProfile).filter_by(guardian_consent_status='pending').count(),
        'new_contact_messages': db.query(ContactMessage).filter_by(status='new').count(),
        'security_last_24h': actions,
        'database': database,
    }
