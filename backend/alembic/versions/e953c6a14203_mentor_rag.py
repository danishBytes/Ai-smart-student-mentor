"""AI mentor foundation; no extension installation or seed data."""
from alembic import op
import sqlalchemy as sa

revision = 'e953c6a14203'
down_revision = 'd842b5f03102'
branch_labels = None
depends_on = None


def identity():
    return [sa.Column('id', sa.UUID(), primary_key=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)]


def upgrade():
    op.create_table('mentor_documents', *identity(),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('origin', sa.String(2048), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('document_type', sa.String(20), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('embedding_model', sa.String(200), nullable=False))
    op.create_table('mentor_chunks', *identity(),
        sa.Column('document_id', sa.UUID(), sa.ForeignKey('mentor_documents.id', ondelete='CASCADE'), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('embedding', sa.JSON(), nullable=False),
        sa.UniqueConstraint('document_id', 'position', name='uq_mentor_chunk_position'))
    op.create_index('ix_mentor_chunks_document_id', 'mentor_chunks', ['document_id'])
    op.create_table('mentor_conversations', *identity(),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('title', sa.String(200), nullable=False))
    op.create_index('ix_mentor_conversations_user_id', 'mentor_conversations', ['user_id'])
    op.create_table('mentor_messages', *identity(),
        sa.Column('conversation_id', sa.UUID(), sa.ForeignKey('mentor_conversations.id', ondelete='CASCADE'), nullable=False),
        sa.Column('role', sa.String(20), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('citations', sa.JSON(), nullable=False),
        sa.Column('student_context', sa.JSON(), nullable=False),
        sa.CheckConstraint("role IN ('user','assistant')", name='ck_mentor_message_role'))
    op.create_index('ix_mentor_messages_conversation_id', 'mentor_messages', ['conversation_id'])
    op.create_table('mentor_requests', *identity(),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False))
    op.create_index('ix_mentor_requests_user_id', 'mentor_requests', ['user_id'])


def downgrade():
    for name in ('mentor_requests', 'mentor_messages', 'mentor_conversations', 'mentor_chunks', 'mentor_documents'):
        op.drop_table(name)
