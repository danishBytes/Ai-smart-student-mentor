"""Build AI Mentor knowledge documents from the administrator-curated catalog.

Only facts already stored in the catalog are used (careers, required skills, learning
resources), plus the reviewed concept explanations in mentor_concepts. Nothing is generated. Synced documents are recognised by their title prefix,
so documents written by administrators are never modified.
"""
from dataclasses import dataclass
from sqlalchemy.orm import Session, selectinload
from app.models.intelligence import CareerRole, CareerSkillRequirement, Skill
from app.models.learning_resource import LearningResource, ResourceSkill
from app.models.mentor import KnowledgeDocument
from app.schemas.mentor import DocumentWrite
from app.services.mentor_concepts import CONCEPT_PREFIX, concept_documents
from app.services.mentor_service import process_document

RESOURCE_PREFIX = 'Learning resource: '
CAREER_PREFIX = 'Career path: '
CAREER_ORIGIN = 'Trialshopy career catalog'


@dataclass
class SyncResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    deactivated: int = 0


def _line(label, value):
    return f'- {label}: {value}' if value not in (None, '') else None


def _join(lines):
    return '\n'.join(line for line in lines if line is not None)


def _title(prefix, name):
    return (prefix + name)[:200]


def catalog_documents(db: Session) -> list[DocumentWrite]:
    skills = {skill.id: skill for skill in db.query(Skill).all()}
    docs = []

    resource_skills = {}
    for link in db.query(ResourceSkill).all():
        resource_skills.setdefault(link.resource_id, []).append(link.skill_id)
    for resource in db.query(LearningResource).filter(LearningResource.is_active.is_(True)).order_by(LearningResource.title, LearningResource.id):
        names = sorted(skills[s].name for s in resource_skills.get(resource.id, []) if s in skills)
        duration = f'{resource.estimated_duration_minutes} minutes' if resource.estimated_duration_minutes else None
        content = _join([
            f'# {resource.title}', '',
            resource.description or None, '' if resource.description else None,
            _line('Resource type', resource.resource_type),
            _line('Difficulty', resource.difficulty),
            _line('Estimated duration', duration),
            _line('Language', resource.language),
            _line('Access', resource.access),
            _line('Cost information', resource.cost_information),
            _line('Skills covered', ', '.join(names)),
            _line('Link', resource.url),
        ])
        docs.append(DocumentWrite(title=_title(RESOURCE_PREFIX, resource.title), origin=resource.url,
                                  content=content, document_type='markdown', is_active=True))

    careers = db.query(CareerRole).filter(CareerRole.is_active.is_(True)).options(
        selectinload(CareerRole.requirements).selectinload(CareerSkillRequirement.skill)).order_by(CareerRole.name, CareerRole.id)
    for career in careers:
        requirements = sorted(career.requirements, key=lambda r: (-float(r.importance_weight), r.skill.name))
        content = _join([
            f'# {career.name}', '',
            career.description or None, '' if career.description else None,
            'Required skills (target level on a 0-5 scale, relative importance weight):' if requirements else None,
            *[f'- {r.skill.name} ({r.skill.category}): level {r.required_level} of 5, importance weight {float(r.importance_weight):.2f}' for r in requirements],
        ])
        docs.append(DocumentWrite(title=_title(CAREER_PREFIX, career.name), origin=f'{CAREER_ORIGIN}: {career.slug}',
                                  content=content, document_type='markdown', is_active=True))
    # Reviewed concept explanations (see mentor_concepts) ground definition questions such as "What is RAG?".
    for title, origin, content in concept_documents():
        docs.append(DocumentWrite(title=title[:200], origin=origin, content=content, document_type='markdown', is_active=True))
    return docs


def _synced(db):
    return db.query(KnowledgeDocument).filter(
        KnowledgeDocument.title.startswith(RESOURCE_PREFIX) | KnowledgeDocument.title.startswith(CAREER_PREFIX)
        | KnowledgeDocument.title.startswith(CONCEPT_PREFIX)).all()


def plan(db: Session, embedding_model: str | None):
    """Return (to_create, to_update, unchanged, to_deactivate) without writing."""
    existing = {(doc.title, doc.origin): doc for doc in _synced(db)}
    create, update, unchanged = [], [], []
    wanted = set()
    for data in catalog_documents(db):
        key = (data.title, data.origin)
        wanted.add(key)
        doc = existing.get(key)
        if doc is None:
            create.append(data)
        elif doc.content == data.content and doc.is_active and doc.document_type == data.document_type and doc.embedding_model == embedding_model:
            unchanged.append(doc)
        else:
            update.append((doc, data))
    deactivate = [doc for key, doc in existing.items() if key not in wanted and doc.is_active]
    return create, update, unchanged, deactivate


def sync(db: Session, provider) -> SyncResult:
    create, update, unchanged, deactivate = plan(db, provider.embedding_model)
    for data in create:
        process_document(db, data, provider)
    for doc, data in update:
        process_document(db, data, provider, doc)
    for doc in deactivate:
        doc.is_active = False
    db.flush()
    return SyncResult(len(create), len(update), len(unchanged), len(deactivate))
