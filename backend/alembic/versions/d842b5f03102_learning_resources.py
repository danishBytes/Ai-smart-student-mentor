"""Resource catalog, without seed data."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = 'd842b5f03102'
down_revision = 'c731a4e92001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('learning_resources',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('description', sa.Text()),
        sa.Column('url', sa.String(2048), nullable=False),
        sa.Column('resource_type', sa.String(30), nullable=False),
        sa.Column('difficulty', sa.String(20), nullable=False),
        sa.Column('estimated_duration_minutes', sa.Integer(), nullable=False),
        sa.Column('language', sa.String(35), nullable=False),
        sa.Column('access', sa.String(20), server_default='unknown', nullable=False),
        sa.Column('cost_information', sa.String(1000)),
        sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
        sa.CheckConstraint('length(trim(title)) > 0', name='ck_resource_title'),
        sa.CheckConstraint("url ~ '^https?://[^[:space:]]+$'", name='ck_resource_url'),
        sa.CheckConstraint("resource_type IN ('article','video','course','book','exercise','project','documentation')", name='ck_resource_type'),
        sa.CheckConstraint("difficulty IN ('beginner','intermediate','advanced')", name='ck_resource_difficulty'),
        sa.CheckConstraint('estimated_duration_minutes > 0 AND estimated_duration_minutes <= 525600', name='ck_resource_duration'),
        sa.CheckConstraint("language ~ '^[A-Za-z]{2,8}(-[A-Za-z0-9]{1,8})*$'", name='ck_resource_language'),
        sa.CheckConstraint("access IN ('free','paid','freemium','subscription','unknown')", name='ck_resource_access'))
    op.create_index('ix_learning_resources_is_active', 'learning_resources', ['is_active'])
    op.create_table('resource_skills',
        sa.Column('resource_id', UUID(as_uuid=True), sa.ForeignKey('learning_resources.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('skill_id', UUID(as_uuid=True), sa.ForeignKey('skills.id'), primary_key=True))
    op.create_index('ix_resource_skills_skill_id', 'resource_skills', ['skill_id'])


def downgrade():
    op.drop_table('resource_skills')
    op.drop_table('learning_resources')
