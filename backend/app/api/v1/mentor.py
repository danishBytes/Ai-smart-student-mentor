from datetime import datetime, timedelta, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.services import learner_service
from app.core.permissions import require_student, require_admin, require_permission
from app.models.user import User
from app.models.mentor import Conversation, Message, KnowledgeDocument, KnowledgeChunk, MentorRequest
from app.schemas.mentor import ConversationWrite, ConversationRead, MessageWrite, MessageRead, DocumentWrite, DocumentRead
from app.models.student_profile import StudentProfile
from app.services.mentor_provider import get_provider, Settings, configuration_status, data_processing, ADULTS_ONLY_REFUSED
from app.services.mentor_service import process_document, generate
from app.services import mentor_knowledge_sync as knowledge_sync
from app.services import mentor_warmup
import logging

log = logging.getLogger(__name__)

router = APIRouter(prefix='/mentor', tags=['AI Mentor'])


@router.get('/status')
def mentor_status(user=Depends(require_student), db: Session = Depends(get_db)):
    result = readiness(db)
    if result['data_processing']['adults_only'] and not confirmed_adult(db, user.id):
        result.update(ready=False, age_restricted=True, message=ADULTS_ONLY_REFUSED)
    return result


def confirmed_adult(db, user_id):
    """Only an explicit 18+ age range counts: unknown age is treated as possibly under 18."""
    profile = db.query(StudentProfile).filter_by(user_id=user_id).first()
    return profile is not None and profile.age_band == '18_plus'


def require_provider_terms(db, user_id, provider):
    """Some free-tier vendors (Google's Gemini API) forbid use by anyone under 18. Enforced before any
    student data leaves the server, so a minor's question is never sent to such a vendor."""
    if getattr(provider, 'adults_only', False) and not confirmed_adult(db, user_id):
        raise HTTPException(403, ADULTS_ONLY_REFUSED)


def readiness(db):
    provider, error = configuration_status()
    documents = db.query(KnowledgeDocument).filter_by(is_active=True).count()
    indexed = 0 if provider is None else db.query(KnowledgeDocument).filter(
        KnowledgeDocument.is_active.is_(True),
        KnowledgeDocument.embedding_model == provider.embedding_model,
        KnowledgeDocument.id.in_(db.query(KnowledgeChunk.document_id)),
    ).count()
    # A quick local check (is Ollama running, are both models installed?) so the page can show
    # recovery steps before the student types a question. It never contacts a remote server.
    health = provider.health() if provider is not None and hasattr(provider, 'health') else None
    engine = 'not_configured' if provider is None else health['state'] if health else 'unchecked'
    # Knowledge documents are optional: general questions use the model's own knowledge and
    # personal questions use the student's record. Documents add citable catalog facts.
    ready = provider is not None and engine in ('ok', 'unchecked')
    # Cold start: the model is installed but not loaded. It is reported (never hidden) and loaded in the
    # background; the first answer may still fail while it loads.
    residency = mentor_warmup.resident(provider) if ready and engine == 'ok' else None
    model_state = None if residency is None else 'loaded' if residency['chat'] else 'cold'
    if model_state == 'cold':
        mentor_warmup.start(provider)
        model_state = 'loading' if mentor_warmup.state()['warming'] else 'cold'
    message = (error if error else health['message'] if health and not ready else
               COLD_MESSAGE if model_state in ('cold', 'loading') else
               ('Ready: the AI Mentor is available.' if getattr(provider, 'kind', None) == 'cloud' else
                'Ready: the local AI model is running.') if indexed else
               'Ready for general and personalised guidance; no knowledge documents are indexed, so answers will not cite catalog sources.')
    return {'configured': provider is not None, 'active_documents': documents,
            'indexed_documents': indexed, 'ready': ready, 'engine': engine, 'model_state': model_state,
            'provider': getattr(provider, 'kind', None), 'model': getattr(provider, 'model', None),
            'data_processing': data_processing(provider), 'age_restricted': False, 'message': message}


COLD_MESSAGE = ('The local AI model is loading (cold start). This can take one to two minutes on this computer; '
                'until it finishes, your first answer may fail with a "still loading" message. Check again shortly.')


@router.get('/admin/status')
def admin_status(user=Depends(require_permission('content.manage')), db: Session = Depends(get_db)):
    return readiness(db)


def owned(db, conversation_id, user_id):
    row = db.query(Conversation).filter_by(id=conversation_id, user_id=user_id).first()
    if row is None:
        raise HTTPException(404, 'Conversation not found')
    return row


@router.post('/conversations', response_model=ConversationRead, status_code=201)
def create_conversation(data: ConversationWrite, user=Depends(require_student), db: Session = Depends(get_db)):
    row = Conversation(user_id=user.id, title=data.title)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@router.get('/conversations', response_model=list[ConversationRead])
def conversations(user=Depends(require_student), db: Session = Depends(get_db),
                  limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    return db.query(Conversation).filter_by(user_id=user.id).order_by(Conversation.created_at.desc(), Conversation.id).offset(offset).limit(limit).all()


@router.get('/conversations/{conversation_id}/messages', response_model=list[MessageRead])
def history(conversation_id: UUID, user=Depends(require_student), db: Session = Depends(get_db),
            limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    owned(db, conversation_id, user.id)
    return db.query(Message).filter_by(conversation_id=conversation_id).order_by(Message.created_at, Message.id).offset(offset).limit(limit).all()


@router.post('/conversations/{conversation_id}/messages', response_model=MessageRead, status_code=201)
def send(conversation_id: UUID, data: MessageWrite, user=Depends(require_student), db: Session = Depends(get_db)):
    owned(db, conversation_id, user.id)
    learner_service.require_guardian_consent(db, user, 'The AI Mentor')
    configured, _ = configuration_status()
    require_provider_terms(db, user.id, configured)
    settings = Settings.environment()
    # Serialize quota consumption across conversations/workers without external infrastructure.
    db.query(User).filter_by(id=user.id).with_for_update().one()
    count = db.query(MentorRequest).filter(MentorRequest.user_id == user.id,
        MentorRequest.created_at >= datetime.now(timezone.utc) - timedelta(minutes=1)).count()
    if count >= settings.requests_per_minute:
        raise HTTPException(429, 'Mentor rate limit exceeded', headers={'Retry-After': '60'})
    db.add(MentorRequest(user_id=user.id))
    db.commit()
    try:
        # Serialize turns so history and message pairs cannot interleave.
        conversation = db.query(Conversation).filter_by(id=conversation_id, user_id=user.id).with_for_update().one()
        provider = get_provider()
        recent = db.query(Message).filter_by(conversation_id=conversation_id).order_by(Message.created_at.desc(), Message.id.desc()).limit(12).all()
        residency = mentor_warmup.resident(provider)
        cold = residency is not None and not residency['chat']
        try:
            answer, citations, context = generate(db, user.id, data.content, list(reversed(recent)), provider, settings,
                                                 language=data.language)
        except HTTPException as error:
            if error.status_code == 504 and cold:
                # The model was not loaded when the turn began: say so explicitly and keep loading it.
                mentor_warmup.start(provider)
                log.warning('mentor turn failed during a cold model load; reported as 503 model_loading')
                raise HTTPException(503, mentor_warmup.COLD_START_MESSAGE,
                                    headers={'Retry-After': str(mentor_warmup.RETRY_AFTER)}) from None
            raise
        if cold:
            context.setdefault('response_metadata', {})['cold_start'] = True
        turn_time = datetime.now(timezone.utc)
        if recent:
            turn_time = max(turn_time, recent[0].created_at + timedelta(microseconds=1))
        db.add(Message(conversation_id=conversation_id, role='user', content=data.content, created_at=turn_time))
        response = Message(conversation_id=conversation_id, role='assistant', content=answer,
                           citations=citations, student_context=context, created_at=turn_time + timedelta(microseconds=1))
        db.add(response)
        conversation.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(response)
        return response
    except Exception:
        db.rollback()
        raise


@router.post('/admin/knowledge/sync')
def sync_catalog_knowledge(dry_run: bool = False, user=Depends(require_permission('content.manage')), db: Session = Depends(get_db)):
    """Index active careers and learning resources as Mentor documents (catalog facts only)."""
    if dry_run:
        provider, _ = configuration_status()
        create, update, unchanged, deactivate = knowledge_sync.plan(db, provider.embedding_model if provider else None)
        return {'dry_run': True, 'created': len(create), 'updated': len(update),
                'unchanged': len(unchanged), 'deactivated': len(deactivate)}
    try:
        result = knowledge_sync.sync(db, get_provider())
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {'dry_run': False, **result.__dict__}


@router.get('/admin/documents', response_model=list[DocumentRead])
def documents(user=Depends(require_permission('content.manage')), db: Session = Depends(get_db),
              limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    return db.query(KnowledgeDocument).order_by(KnowledgeDocument.created_at, KnowledgeDocument.id).offset(offset).limit(limit).all()


@router.post('/admin/documents', response_model=DocumentRead, status_code=201)
def create_document(data: DocumentWrite, user=Depends(require_permission('content.manage')), db: Session = Depends(get_db)):
    try:
        document = process_document(db, data, get_provider())
        db.commit()
        db.refresh(document)
        return document
    except Exception:
        db.rollback()
        raise


@router.put('/admin/documents/{document_id}', response_model=DocumentRead)
def update_document(document_id: UUID, data: DocumentWrite, user=Depends(require_permission('content.manage')), db: Session = Depends(get_db)):
    try:
        document = db.query(KnowledgeDocument).filter_by(id=document_id).with_for_update().first()
        if document is None:
            raise HTTPException(404, 'Document not found')
        document = process_document(db, data, get_provider(), document)
        db.commit()
        db.refresh(document)
        return document
    except Exception:
        db.rollback()
        raise


@router.delete('/admin/documents/{document_id}', status_code=204)
def deactivate_document(document_id: UUID, user=Depends(require_permission('content.manage')), db: Session = Depends(get_db)):
    document = db.query(KnowledgeDocument).filter_by(id=document_id).with_for_update().first()
    if document is None:
        raise HTTPException(404, 'Document not found')
    document.is_active = False
    db.commit()
