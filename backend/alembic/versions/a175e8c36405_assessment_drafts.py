"""Persist ungraded assessment drafts.

Revision ID: a175e8c36405
Revises: f064d7b25304
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'a175e8c36405'
down_revision = 'f064d7b25304'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('assessment_drafts',
        sa.Column('attempt_id', postgresql.UUID(as_uuid=True),
                  sa.ForeignKey('assessment_attempts.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('answers', postgresql.JSONB(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.CheckConstraint('revision > 0', name='ck_draft_revision'))


def downgrade():
    op.drop_table('assessment_drafts')
