from decimal import Decimal
import pytest
from app.commands import sync_mentor_knowledge as command
from app.models.intelligence import CareerRole, CareerSkillRequirement, Skill
from app.models.learning_resource import LearningResource, ResourceSkill
from app.models.mentor import KnowledgeChunk, KnowledgeDocument
from app.services import mentor_knowledge_sync as knowledge
from app.services.mentor_service import retrieve
from app.services.mentor_provider import Settings
from app.services.mentor_concepts import CONCEPTS

C = len(CONCEPTS)  # reviewed concept documents are synced with the catalog


class Embedder:
    """Test double: deterministic vectors so retrieval ranking can be asserted."""
    embedding_model = 'sync-test-model'

    def __init__(self):
        self.batches = []

    def embed(self, texts):
        self.batches.append(texts)
        return [[1.0, 0.0] if 'sql' in text.lower() else [0.0, 1.0] for text in texts]


@pytest.fixture
def catalog(db_session):
    sql = Skill(slug='sync-sql', name='SQL', category='Data')
    py = Skill(slug='sync-python', name='Python', category='Programming')
    db_session.add_all([sql, py]); db_session.flush()
    resource = LearningResource(title='PostgreSQL tutorial', url='https://www.postgresql.org/docs/current/tutorial.html',
                                description='Official introduction to SQL with PostgreSQL.', resource_type='documentation',
                                difficulty='beginner', estimated_duration_minutes=90, language='en', access='free')
    hidden = LearningResource(title='Retired course', url='https://example.org/retired', resource_type='course',
                              difficulty='beginner', estimated_duration_minutes=30, language='en', is_active=False)
    db_session.add_all([resource, hidden]); db_session.flush()
    db_session.add(ResourceSkill(resource_id=resource.id, skill_id=sql.id))
    career = CareerRole(slug='sync-analyst', name='Data Analyst', description='Works with data.')
    db_session.add(career); db_session.flush()
    db_session.add_all([
        CareerSkillRequirement(career_role_id=career.id, skill_id=sql.id, required_level=4, importance_weight=Decimal('0.7')),
        CareerSkillRequirement(career_role_id=career.id, skill_id=py.id, required_level=2, importance_weight=Decimal('0.3')),
    ])
    db_session.flush()
    return {'resource': resource, 'career': career}


def test_documents_use_only_catalog_facts(db_session, catalog):
    docs = {d.title: d for d in knowledge.catalog_documents(db_session)}
    resource = docs['Learning resource: PostgreSQL tutorial']
    assert resource.origin == 'https://www.postgresql.org/docs/current/tutorial.html'
    assert 'Official introduction to SQL with PostgreSQL.' in resource.content
    assert '- Estimated duration: 90 minutes' in resource.content
    assert '- Skills covered: SQL' in resource.content
    assert '- Cost information' not in resource.content  # missing values are omitted, not invented
    assert 'Learning resource: Retired course' not in docs
    career = docs['Career path: Data Analyst']
    assert career.origin == 'Trialshopy career catalog: sync-analyst'
    lines = career.content.splitlines()
    assert lines.index('- SQL (Data): level 4 of 5, importance weight 0.70') < lines.index('- Python (Programming): level 2 of 5, importance weight 0.30')
    assert all(d.is_active and d.document_type == 'markdown' for d in docs.values())


def test_sync_is_idempotent_and_retrievable(db_session, catalog):
    provider = Embedder()
    admin_doc = KnowledgeDocument(title='Admin notes', origin='https://example.org', content='x', document_type='text',
                                  is_active=True, embedding_model='sync-test-model')
    db_session.add(admin_doc); db_session.flush()

    first = knowledge.sync(db_session, provider)
    assert (first.created, first.updated, first.unchanged, first.deactivated) == (2 + C, 0, 0, 0)
    second = knowledge.sync(db_session, provider)
    assert (second.created, second.updated, second.unchanged) == (0, 0, 2 + C)
    assert len(provider.batches) == 2 + C  # nothing re-embedded on the second run

    settings = Settings(min_similarity=0.5)
    sources = retrieve(db_session, 'How do I learn SQL?', provider, settings)
    assert sources and sources[0]['title'] in {'Learning resource: PostgreSQL tutorial', 'Career path: Data Analyst'}

    catalog['resource'].description = 'Updated official introduction.'
    db_session.flush()
    third = knowledge.sync(db_session, provider)
    assert (third.created, third.updated, third.unchanged) == (0, 1, 1 + C)
    doc = db_session.query(KnowledgeDocument).filter_by(title='Learning resource: PostgreSQL tutorial').one()
    assert doc.version == 2 and 'Updated official introduction.' in doc.content

    catalog['resource'].is_active = False
    db_session.flush()
    fourth = knowledge.sync(db_session, provider)
    assert fourth.deactivated == 1
    db_session.refresh(doc)
    assert doc.is_active is False
    db_session.refresh(admin_doc)
    assert admin_doc.is_active and admin_doc.version == 1  # admin-authored documents are untouched


def test_embedding_model_change_reindexes(db_session, catalog):
    provider = Embedder()
    knowledge.sync(db_session, provider)
    provider.embedding_model = 'another-model'
    result = knowledge.sync(db_session, provider)
    assert result.updated == 2 + C
    models = {d.embedding_model for d in db_session.query(KnowledgeDocument).filter(KnowledgeDocument.title.startswith('Career path: ') | KnowledgeDocument.title.startswith('Learning resource: '))}
    assert models == {'another-model'}
    assert db_session.query(KnowledgeChunk).count() >= 2


def test_command_refuses_remote_database(monkeypatch, capsys):
    monkeypatch.setattr(command, 'load_dotenv', lambda: None)
    monkeypatch.setenv('DATABASE_URL', 'postgresql+psycopg://u:p@db.example.com:5432/prod')
    assert command.main(['--dry-run']) == 2
    assert 'only local databases' in capsys.readouterr().out


def test_admin_sync_endpoint(client, auth_headers, admin_auth_headers, catalog, monkeypatch):
    from app.api.v1 import mentor as api
    url = '/api/v1/mentor/admin/knowledge/sync'
    assert client.post(url, headers=auth_headers).status_code == 403
    preview = client.post(url + '?dry_run=true', headers=admin_auth_headers).json()
    assert preview == {'dry_run': True, 'created': 2 + C, 'updated': 0, 'unchanged': 0, 'deactivated': 0}
    provider = Embedder()
    monkeypatch.setattr(api, 'get_provider', lambda: provider)
    done = client.post(url, headers=admin_auth_headers)
    assert done.status_code == 200
    assert done.json() == {'dry_run': False, 'created': 2 + C, 'updated': 0, 'unchanged': 0, 'deactivated': 0}
    assert client.post(url, headers=admin_auth_headers).json()['unchanged'] == 2 + C
    # Last: the failure path rolls back the shared test session.
    monkeypatch.setattr(api, 'get_provider', lambda: (_ for _ in ()).throw(api.HTTPException(503, 'Mentor provider is not configured')))
    blocked = client.post(url, headers=admin_auth_headers)
    assert blocked.status_code == 503 and blocked.json()['detail'] == 'Mentor provider is not configured'
