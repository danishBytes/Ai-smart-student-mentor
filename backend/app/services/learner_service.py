"""Learner categories, guardian consent, academic evidence documents and institution association.

Status separation (never merged):
- self-reported profile fields: whatever the learner typed;
- institution association: `student_profiles.institution_status`, changed only by staff;
- academic documents: `academic_documents.status`, changed only by staff;
- assessment-derived proficiency: `student_skill_evidence`, produced only by scored attempts.
"""
import hashlib
import logging
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from fastapi import HTTPException

from app.core import audit
from app.models.learner import AcademicDocument
from app.models.student_profile import StudentProfile
from app.services import scope_service

log = logging.getLogger(__name__)

LEARNER_TYPES = ('college', 'school', 'self')
MINOR_AGE_BANDS = ('under_13', '13_15', '16_17')
LANGUAGES = ('en', 'hinglish', 'hi')
GUARDIAN_LINK_HOURS = 72
MAX_DOCUMENT_BYTES = 5 * 1024 * 1024
MAX_PENDING_DOCUMENTS = 10
SIGNATURES = {
    'application/pdf': (b'%PDF-',),
    'image/png': (b'\x89PNG\r\n\x1a\n',),
    'image/jpeg': (b'\xff\xd8\xff',),
}


def profile_of(db, user_id, lock=False):
    query = db.query(StudentProfile).filter_by(user_id=user_id)
    if lock:
        query = query.populate_existing().with_for_update()
    return query.first()


def is_minor(profile) -> bool:
    return profile is not None and profile.age_band in MINOR_AGE_BANDS


def guardian_consent_ok(profile) -> bool:
    return not is_minor(profile) or profile.guardian_consent_status == 'confirmed'


def sync_guardian_status(profile) -> None:
    """Called after profile edits: a minor needs guardian consent; an adult does not."""
    if is_minor(profile):
        # A new profile has no status yet (the column default applies only at insert).
        if profile.guardian_consent_status in (None, 'not_required'):
            profile.guardian_consent_status = 'pending'
    elif profile.guardian_consent_status not in (None, 'not_required'):
        profile.guardian_consent_status = 'not_required'
        profile.guardian_token_hash = None
        profile.guardian_token_expires_at = None


def require_guardian_consent(db, user, feature: str):
    """Raise 403 for a learner under 18 whose guardian has not confirmed consent."""
    profile = profile_of(db, user.id)
    if not guardian_consent_ok(profile):
        raise HTTPException(403, f'{feature} needs a parent or guardian to confirm consent first, because your '
                                 'profile says you are under 18. Send the request from your profile page.')


# ---------------------------------------------------------------- guardian consent

def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def frontend_url() -> str:
    return os.getenv('FRONTEND_PUBLIC_URL', os.getenv('FRONTEND_URL', 'http://localhost:3000')).rstrip('/')


def start_guardian_request(db, user, guardian_email: str) -> str:
    """Store a hashed one-time token and return the raw token (sent to the guardian, never stored)."""
    profile = profile_of(db, user.id, lock=True)
    if not is_minor(profile):
        raise HTTPException(409, 'Guardian consent is only needed when your profile says you are under 18.')
    if profile.guardian_consent_status == 'confirmed':
        raise HTTPException(409, 'Your guardian has already confirmed consent.')
    if user.email and guardian_email.strip().lower() == user.email.lower():
        raise HTTPException(422, "Enter your parent's or guardian's email address, not your own.")
    token = secrets.token_urlsafe(32)
    profile.guardian_email = guardian_email.strip().lower()
    profile.guardian_consent_status = 'pending'
    profile.guardian_token_hash = token_hash(token)
    profile.guardian_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=GUARDIAN_LINK_HOURS)
    audit.record(db, user, 'guardian_consent.requested', subject_user_id=user.id)
    return token


def guardian_message(user, token: str) -> tuple[str, str]:
    link = f'{frontend_url()}/guardian-consent#token={token}'
    first = (user.full_name or 'Your child').split()[0]
    body = f"""Hello,

{first} has created a learning account on Trialshopy - AI Smart Student Mentor and listed you as their parent or guardian.

Because they told us they are under 18, some features stay switched off until you agree:
- the AI Mentor (their questions are processed to generate answers and stored in their account),
- sharing their roadmap by QR link, and sharing progress reports with teachers or mentors,
- uploading academic documents.

Assessments and learning resources remain available without your consent.

To review and confirm, open this link within {GUARDIAN_LINK_HOURS} hours:
{link}

If you do not know this person, ignore this email and nothing will change.

Trialshopy
"""
    return f'Trialshopy: please confirm consent for {first}', body


def guardian_profile_for_token(db, token: str, lock=False):
    query = db.query(StudentProfile).filter_by(guardian_token_hash=token_hash(token))
    if lock:
        query = query.populate_existing().with_for_update()
    profile = query.first()
    now = datetime.now(timezone.utc)
    if profile is None or profile.guardian_token_expires_at is None or profile.guardian_token_expires_at <= now:
        raise HTTPException(404, 'This consent link is invalid or has expired. Ask the learner to send a new one.')
    return profile


def confirm_guardian(db, token: str, decision: bool):
    profile = guardian_profile_for_token(db, token, lock=True)
    profile.guardian_token_hash = None
    profile.guardian_token_expires_at = None
    if decision:
        profile.guardian_consent_status = 'confirmed'
        profile.guardian_consented_at = datetime.now(timezone.utc)
    else:
        profile.guardian_consent_status = 'pending'
        profile.guardian_consented_at = None
    audit.record(db, None, 'guardian_consent.confirmed' if decision else 'guardian_consent.declined',
                 subject_user_id=profile.user_id)
    return profile


# ---------------------------------------------------------------- academic documents

def upload_dir() -> Path:
    path = Path(os.getenv('ACADEMIC_UPLOAD_DIR') or Path(__file__).resolve().parents[2] / 'var' / 'academic-documents')
    path.mkdir(parents=True, exist_ok=True)
    return path


# Where document bytes live. "local" (default) = upload_dir() on this machine. "supabase" = a PRIVATE
# Supabase Storage bucket (free plan: 1 GB), needed on hosts whose disk is wiped on restart (Render
# Free). Only the backend holds the secret key; students and staff still download through the API,
# which checks permissions and the SHA-256 before serving.
STORAGE_UNAVAILABLE = 'Document storage is temporarily unavailable. Please try again shortly.'


def _storage_backend() -> str:
    return (os.getenv('ACADEMIC_STORAGE') or 'local').strip().lower()


def _supabase():
    url = (os.getenv('SUPABASE_URL') or '').strip().rstrip('/')
    key = (os.getenv('SUPABASE_SERVICE_KEY') or '').strip().strip('"\'')
    bucket = (os.getenv('SUPABASE_STORAGE_BUCKET') or 'academic-documents').strip()
    if not url.startswith('https://') or not key or not bucket:
        raise RuntimeError('ACADEMIC_STORAGE=supabase needs SUPABASE_URL, SUPABASE_SERVICE_KEY and SUPABASE_STORAGE_BUCKET.')
    return f'{url}/storage/v1/object/{bucket}', supabase_headers(key)


def supabase_headers(key: str) -> dict:
    """New-format keys (sb_secret_...) are not JWTs: they go in `apikey` ONLY, and the Supabase gateway
    maps them to the service_role. Sending one as `Authorization: Bearer` makes Storage try to verify it
    as a JWT and reject the request. Legacy service_role keys are JWTs (eyJ...) and need both headers."""
    if key.count('.') == 2 and key.startswith('eyJ'):
        return {'apikey': key, 'Authorization': f'Bearer {key}'}
    return {'apikey': key}


def _storage_error(error) -> str:
    """Status + Supabase's own error code/message (never contains the key) for the server log."""
    response = getattr(error, 'response', None)
    if response is None:
        return type(error).__name__
    try:
        body = response.json()
        detail = f"{body.get('error') or body.get('code') or ''} {body.get('message') or ''}".strip()
    except ValueError:
        detail = ''
    return f'HTTP {response.status_code} {detail[:160]}'.strip()


def _storage_client():
    return httpx.Client(timeout=30, follow_redirects=False, trust_env=False)


def put_object(key: str, content: bytes, content_type: str) -> None:
    if _storage_backend() != 'supabase':
        (upload_dir() / key).write_bytes(content)
        return
    try:
        base, headers = _supabase()
        with _storage_client() as client:
            response = client.post(f'{base}/{key}', content=content,
                                   headers={**headers, 'Content-Type': content_type, 'x-upsert': 'false'})
        response.raise_for_status()
    except (RuntimeError, httpx.HTTPError) as error:
        log.error('document storage upload failed: %s', _storage_error(error))
        raise HTTPException(503, STORAGE_UNAVAILABLE) from None


def get_object(key: str) -> bytes | None:
    """The stored bytes, or None when the object does not exist."""
    if _storage_backend() != 'supabase':
        path = upload_dir() / key
        return path.read_bytes() if path.is_file() else None
    try:
        base, headers = _supabase()
        with _storage_client() as client:
            response = client.get(f'{base}/{key}', headers=headers)
        if response.status_code in (400, 404) and b'not found' in response.content.lower():
            return None
        response.raise_for_status()
        return response.content
    except (RuntimeError, httpx.HTTPError) as error:
        log.error('document storage download failed: %s', _storage_error(error))
        raise HTTPException(503, STORAGE_UNAVAILABLE) from None


def delete_object(key: str) -> None:
    """Best effort: a failed delete never fails the request (the DB row is already gone)."""
    try:
        if _storage_backend() != 'supabase':
            (upload_dir() / key).unlink(missing_ok=True)
            return
        base, headers = _supabase()
        with _storage_client() as client:
            client.request('DELETE', base, json={'prefixes': [key]}, headers=headers).raise_for_status()
    except (OSError, RuntimeError, httpx.HTTPError) as error:
        log.warning('document storage delete failed: %s', _storage_error(error))


def detect_type(content: bytes) -> str | None:
    for content_type, signatures in SIGNATURES.items():
        if any(content.startswith(signature) for signature in signatures):
            return content_type
    return None


def safe_filename(name: str) -> str:
    base = os.path.basename((name or 'document').replace('\\', '/'))
    cleaned = ''.join(ch for ch in base if ch.isalnum() or ch in '._- ').strip(' .') or 'document'
    return cleaned[:120]


def store_document(db, user, *, document_type: str, title: str, filename: str, content: bytes) -> AcademicDocument:
    profile = profile_of(db, user.id)
    if profile is None or profile.learner_type != 'college':
        raise HTTPException(409, 'Academic documents can be submitted by college or university learners only.')
    require_guardian_consent(db, user, 'Uploading documents')
    if not content:
        raise HTTPException(422, 'The file is empty.')
    if len(content) > MAX_DOCUMENT_BYTES:
        raise HTTPException(413, 'Files must be 5 MB or smaller.')
    content_type = detect_type(content)
    if content_type is None:
        raise HTTPException(415, 'Only PDF, PNG or JPEG files are accepted.')
    pending = db.query(AcademicDocument).filter_by(user_id=user.id, status='pending').count()
    if pending >= MAX_PENDING_DOCUMENTS:
        raise HTTPException(429, f'You already have {MAX_PENDING_DOCUMENTS} documents waiting for review.')
    key = uuid.uuid4().hex
    put_object(key, content, content_type)
    row = AcademicDocument(user_id=user.id, document_type=document_type, title=title.strip(),
                           original_filename=safe_filename(filename), content_type=content_type,
                           size_bytes=len(content), sha256=hashlib.sha256(content).hexdigest(), storage_key=key)
    db.add(row)
    db.flush()
    audit.record(db, user, 'academic_document.submitted', subject_user_id=user.id,
                 resource_type='academic_document', resource_id=row.id, document_type=document_type)
    return row


def read_document(row: AcademicDocument) -> bytes:
    content = get_object(row.storage_key)
    if content is None:
        raise HTTPException(410, 'The stored file is no longer available.')
    if hashlib.sha256(content).hexdigest() != row.sha256:
        raise HTTPException(409, 'The stored file failed its integrity check and will not be served.')
    return content


def delete_document_file(row: AcademicDocument) -> None:
    delete_object(row.storage_key)


def visible_student_filter(db, staff_user, column):
    """SQL condition limiting rows to students this staff member may see; None means everyone."""
    ids = scope_service.student_ids(db, staff_user)
    if ids is None:
        return None
    return column.in_(ids) if ids else column.in_([])


def staff_can_see_student(db, staff_user, student_id) -> bool:
    ids = scope_service.student_ids(db, staff_user)
    return ids is None or student_id in ids


def review_document(db, staff_user, row: AcademicDocument, decision: str, reason: str | None):
    if row.status != 'pending':
        raise HTTPException(409, 'This document has already been reviewed.')
    if decision == 'rejected' and not (reason or '').strip():
        raise HTTPException(422, 'Give the learner a reason when rejecting a document.')
    row.status = decision
    row.review_reason = (reason or '').strip() or None
    row.reviewed_by_id = staff_user.id
    row.reviewed_at = datetime.now(timezone.utc)
    audit.record(db, staff_user, f'academic_document.{decision}', subject_user_id=row.user_id,
                 resource_type='academic_document', resource_id=row.id)


def review_institution(db, staff_user, profile, decision: str, reason: str | None):
    if profile.institution_status != 'pending':
        raise HTTPException(409, 'There is no pending institution association request for this learner.')
    if decision == 'rejected' and not (reason or '').strip():
        raise HTTPException(422, 'Give the learner a reason when rejecting the request.')
    profile.institution_status = decision
    profile.institution_status_reason = (reason or '').strip() or None
    profile.institution_reviewed_by_id = staff_user.id
    profile.institution_reviewed_at = datetime.now(timezone.utc)
    audit.record(db, staff_user, f'institution_association.{decision}', subject_user_id=profile.user_id,
                 resource_type='student_profile', resource_id=profile.id)
