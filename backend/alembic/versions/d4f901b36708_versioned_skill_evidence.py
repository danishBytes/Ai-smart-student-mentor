"""Preserve v1 assessment evidence; add v2 snapshots and reviewed practical evidence."""
from alembic import op
import sqlalchemy as sa

revision = 'd4f901b36708'
down_revision = 'c3e8f0a25607'
branch_labels = depends_on = None


def upgrade():
    op.add_column('assessment_attempts', sa.Column('rubric_version', sa.Integer(), server_default='1', nullable=False))
    op.add_column('assessment_attempts', sa.Column('difficulty_snapshot', sa.String(20)))
    op.execute('UPDATE assessment_attempts SET difficulty_snapshot = assessments.difficulty FROM assessments WHERE assessment_attempts.assessment_id = assessments.id')
    op.add_column('student_skill_evidence', sa.Column('rubric_version', sa.Integer(), server_default='1', nullable=False))
    op.create_table('skill_practice_evidence',
        sa.Column('id', sa.UUID(), primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('skill_id', sa.UUID(), sa.ForeignKey('skills.id'), nullable=False),
        sa.Column('source', sa.String(30), nullable=False),
        sa.Column('difficulty', sa.String(20), nullable=False),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('url', sa.String(2048)),
        sa.Column('status', sa.String(20), server_default='pending', nullable=False),
        sa.Column('tests_passed', sa.Integer()), sa.Column('tests_total', sa.Integer()),
        sa.Column('review_note', sa.Text()),
        sa.Column('reviewer_id', sa.UUID(), sa.ForeignKey('users.id')),
        sa.Column('reviewed_at', sa.DateTime(timezone=True)),
        sa.Column('rubric_version', sa.Integer(), server_default='2', nullable=False),
        sa.CheckConstraint("source IN ('coding','project','expert_signoff')", name='ck_practice_source'),
        sa.CheckConstraint("status IN ('pending','approved','rejected')", name='ck_practice_status'),
        sa.CheckConstraint("difficulty IN ('beginner','intermediate','advanced')", name='ck_practice_difficulty'),
        sa.CheckConstraint("status = 'pending' OR (reviewed_at IS NOT NULL AND reviewer_id IS NOT NULL)", name='ck_practice_review'),
        sa.CheckConstraint("source <> 'coding' OR status <> 'approved' OR (tests_total > 0 AND tests_passed >= 0 AND tests_passed <= tests_total)", name='ck_practice_tests'),
        sa.CheckConstraint("reviewer_id IS NULL OR reviewer_id <> user_id", name='ck_practice_no_self_review'))
    op.create_index('ix_skill_practice_evidence_user_id', 'skill_practice_evidence', ['user_id'])
    op.create_index('ix_skill_practice_evidence_skill_id', 'skill_practice_evidence', ['skill_id'])


def downgrade():
    op.drop_table('skill_practice_evidence')
    op.drop_column('student_skill_evidence', 'rubric_version')
    op.drop_column('assessment_attempts', 'difficulty_snapshot')
    op.drop_column('assessment_attempts', 'rubric_version')
