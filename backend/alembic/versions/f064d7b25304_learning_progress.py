"""Versioned learning roadmaps and student-reported progress; no seed data."""
from alembic import op
import sqlalchemy as sa

revision = 'f064d7b25304'
down_revision = 'e953c6a14203'
branch_labels = None
depends_on = None


def identity():
    return [sa.Column('id', sa.UUID(), primary_key=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)]


def upgrade():
    op.create_table('learning_roadmaps', *identity(),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('fingerprint', sa.String(64), nullable=False),
        sa.Column('context', sa.JSON(), nullable=False),
        sa.Column('archived_view', sa.JSON()),
        sa.UniqueConstraint('user_id', 'version', name='uq_roadmap_version'),
        sa.CheckConstraint('version > 0', name='ck_roadmap_version'))
    op.create_index('ix_learning_roadmaps_user_id', 'learning_roadmaps', ['user_id'])
    op.create_index('uq_roadmap_active', 'learning_roadmaps', ['user_id'], unique=True, postgresql_where=sa.text('is_active'))
    op.create_table('learning_milestones', *identity(),
        sa.Column('roadmap_id', sa.UUID(), sa.ForeignKey('learning_roadmaps.id', ondelete='CASCADE'), nullable=False),
        sa.Column('position', sa.Integer(), nullable=False),
        sa.Column('plan', sa.JSON(), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True)),
        sa.UniqueConstraint('roadmap_id', 'position', name='uq_milestone_position'),
        sa.CheckConstraint('position > 0', name='ck_milestone_position'))
    op.create_index('ix_learning_milestones_roadmap_id', 'learning_milestones', ['roadmap_id'])
    op.create_table('student_resource_progress', *identity(),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('resource_id', sa.UUID(), sa.ForeignKey('learning_resources.id'), nullable=False),
        sa.Column('percent', sa.Integer(), nullable=False),
        sa.Column('minutes_spent', sa.Integer(), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True)),
        sa.Column('completion_source', sa.String(30)),
        sa.UniqueConstraint('user_id', 'resource_id', name='uq_student_resource_progress'),
        sa.CheckConstraint('percent BETWEEN 0 AND 100', name='ck_progress_percent'),
        sa.CheckConstraint('minutes_spent BETWEEN 0 AND 525600', name='ck_progress_minutes'),
        sa.CheckConstraint("completion_source IS NULL OR completion_source = 'student_report'", name='ck_progress_source'),
        sa.CheckConstraint('(percent < 100 AND completed_at IS NULL AND completion_source IS NULL) OR '
                           '(percent = 100 AND completed_at IS NOT NULL AND completion_source IS NOT NULL)', name='ck_progress_completion'))
    op.create_index('ix_student_resource_progress_user_id', 'student_resource_progress', ['user_id'])
    op.create_index('ix_student_resource_progress_resource_id', 'student_resource_progress', ['resource_id'])


def downgrade():
    for table in ('student_resource_progress', 'learning_milestones', 'learning_roadmaps'):
        op.drop_table(table)
