from datetime import datetime, timedelta, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.permissions import require_student, require_admin
from app.models.user import User
from app.models.mentor import Conversation, Message, KnowledgeDocument, KnowledgeChunk, MentorRequest
from app.schemas.mentor import ConversationWrite, ConversationRead, MessageWrite, MessageRead, DocumentWrite, DocumentRead
from app.services.mentor_provider import get_provider, Settings, configuration_status
from app.services.mentor_service import process_document, generate
from app.services import mentor_knowledge_sync as knowledge_sync

router = APIRouter(prefix='/mentor', tags=['AI Mentor'])


@router.get('/status')
def mentor_status(user=Depends(require_student), db: Session = Depends(get_db)):
    return readiness(db)


def readiness(db):
    provider, error = configuration_status()
    documents = db.query(KnowledgeDocument).filter_by(is_active=True).count()
    indexed = 0 if provider is None else db.query(KnowledgeDocument).filter(
        KnowledgeDocument.is_active.is_(True),
        KnowledgeDocument.embedding_model == provider.embedding_model,
        KnowledgeDocument.id.in_(db.query(KnowledgeChunk.document_id)),
    ).count()
    return {'configured': provider is not None, 'active_documents': documents,
            'indexed_documents': indexed, 'ready': bool(provider and indexed),
            'message': 'Ready for requests; provider connectivity has not been checked.' if provider and indexed else
            'AI Mentor requires provider configuration by an administrator.' if error else
            'AI Mentor needs published knowledge documents for source-grounded guidance.'}


@router.get('/admin/status')
def admin_status(user=Depends(require_admin), db: Session = Depends(get_db)):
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
        answer, citations, context = generate(db, user.id, data.content, list(reversed(recent)), provider, settings)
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
def sync_catalog_knowledge(dry_run: bool = False, user=Depends(require_admin), db: Session = Depends(get_db)):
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
def documents(user=Depends(require_admin), db: Session = Depends(get_db),
              limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    return db.query(KnowledgeDocument).order_by(KnowledgeDocument.created_at, KnowledgeDocument.id).offset(offset).limit(limit).all()


@router.post('/admin/documents', response_model=DocumentRead, status_code=201)
def create_document(data: DocumentWrite, user=Depends(require_admin), db: Session = Depends(get_db)):
    try:
        document = process_document(db, data, get_provider())
        db.commit()
        db.refresh(document)
        return document
    except Exception:
        db.rollback()
        raise


@router.put('/admin/documents/{document_id}', response_model=DocumentRead)
def update_document(document_id: UUID, data: DocumentWrite, user=Depends(require_admin), db: Session = Depends(get_db)):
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
def deactivate_document(document_id: UUID, user=Depends(require_admin), db: Session = Depends(get_db)):
    document = db.query(KnowledgeDocument).filter_by(id=document_id).with_for_update().first()
    if document is None:
        raise HTTPException(404, 'Document not found')
    document.is_active = False
    db.commit()
