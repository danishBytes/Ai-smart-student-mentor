"""Campus mentor: academic records, consent, audit log, QR share links, referrals, faculty role.

Additive only: new tables, two nullable roadmap columns and one `faculty` role row.
No existing rows are modified or deleted.
"""
from alembic import op
import sqlalchemy as sa

revision = 'a1c5e7d93405'
down_revision = 'a175e8c36405'
branch_labels = None
depends_on = None

SOURCES = "source IN ('synthetic_demo','manual_import','institution_api')"


def identity():
    return [sa.Column('id', sa.UUID(), primary_key=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)]


def user_fk(name='user_id', ondelete='CASCADE', nullable=False):
    return sa.Column(name, sa.UUID(), sa.ForeignKey('users.id', ondelete=ondelete), nullable=nullable)


def upgrade():
    op.create_table('academic_subjects', *identity(),
        sa.Column('code', sa.String(20), nullable=False, unique=True),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('programme', sa.String(200)),
        sa.Column('semester', sa.Integer()),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9-]{1,19}$'", name='ck_subject_code'),
        sa.CheckConstraint('length(trim(name)) > 0', name='ck_subject_name'),
        sa.CheckConstraint('semester IS NULL OR semester BETWEEN 1 AND 16', name='ck_subject_semester'))

    op.create_table('academic_marks', *identity(), user_fk(),
        sa.Column('subject_id', sa.UUID(), sa.ForeignKey('academic_subjects.id'), nullable=False),
        sa.Column('assessment_name', sa.String(200), nullable=False),
        sa.Column('assessment_type', sa.String(20), nullable=False),
        sa.Column('score', sa.Numeric(7, 2), nullable=False),
        sa.Column('max_score', sa.Numeric(7, 2), nullable=False),
        sa.Column('assessed_on', sa.Date(), nullable=False),
        sa.Column('source', sa.String(30), nullable=False),
        sa.Column('source_reference', sa.String(200)),
        sa.Column('synced_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', 'subject_id', 'assessment_name', 'assessed_on', name='uq_academic_mark'),
        sa.CheckConstraint('max_score > 0 AND score >= 0 AND score <= max_score', name='ck_mark_score'),
        sa.CheckConstraint("assessment_type IN ('quiz','assignment','internal','midterm','endterm','lab','project')",
                           name='ck_mark_type'),
        sa.CheckConstraint(SOURCES, name='ck_mark_source'))
    op.create_index('ix_academic_marks_user_id', 'academic_marks', ['user_id'])
    op.create_index('ix_academic_marks_subject_id', 'academic_marks', ['subject_id'])

    op.create_table('academic_attendance', *identity(), user_fk(),
        sa.Column('subject_id', sa.UUID(), sa.ForeignKey('academic_subjects.id'), nullable=False),
        sa.Column('period_start', sa.Date(), nullable=False),
        sa.Column('period_end', sa.Date(), nullable=False),
        sa.Column('sessions_held', sa.Integer(), nullable=False),
        sa.Column('sessions_attended', sa.Integer(), nullable=False),
        sa.Column('source', sa.String(30), nullable=False),
        sa.Column('source_reference', sa.String(200)),
        sa.Column('synced_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', 'subject_id', 'period_start', name='uq_attendance_period'),
        sa.CheckConstraint('sessions_held > 0 AND sessions_attended >= 0 AND sessions_attended <= sessions_held',
                           name='ck_attendance_counts'),
        sa.CheckConstraint('period_end >= period_start', name='ck_attendance_period'),
        sa.CheckConstraint(SOURCES, name='ck_attendance_source'))
    op.create_index('ix_academic_attendance_user_id', 'academic_attendance', ['user_id'])
    op.create_index('ix_academic_attendance_subject_id', 'academic_attendance', ['subject_id'])

    op.create_table('consent_records', *identity(), user_fk(),
        sa.Column('purpose', sa.String(40), nullable=False),
        sa.Column('granted', sa.Boolean(), nullable=False),
        sa.Column('notice_version', sa.String(40), nullable=False),
        sa.Column('channel', sa.String(20), nullable=False),
        sa.CheckConstraint("purpose IN ('academic_records','kiosk_session','share_with_mentor')", name='ck_consent_purpose'),
        sa.CheckConstraint("channel IN ('web','kiosk')", name='ck_consent_channel'))
    op.create_index('ix_consent_records_user_id', 'consent_records', ['user_id'])

    op.create_table('audit_events',
        sa.Column('id', sa.UUID(), primary_key=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        user_fk('actor_user_id', 'SET NULL', True),
        sa.Column('actor_role', sa.String(50)),
        sa.Column('action', sa.String(80), nullable=False),
        user_fk('subject_user_id', 'SET NULL', True),
        sa.Column('resource_type', sa.String(60)),
        sa.Column('resource_id', sa.String(64)),
        sa.Column('details', sa.JSON(), nullable=False))
    for column in ('created_at', 'actor_user_id', 'action', 'subject_user_id'):
        op.create_index(f'ix_audit_events_{column}', 'audit_events', [column])

    op.create_table('roadmap_share_links', *identity(), user_fk(),
        sa.Column('roadmap_id', sa.UUID(), sa.ForeignKey('learning_roadmaps.id', ondelete='CASCADE'), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False, unique=True),
        sa.Column('channel', sa.String(20), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoked_at', sa.DateTime(timezone=True)),
        sa.Column('last_accessed_at', sa.DateTime(timezone=True)),
        sa.Column('access_count', sa.Integer(), nullable=False, server_default='0'),
        sa.CheckConstraint('expires_at > created_at', name='ck_share_expiry'))
    op.create_index('ix_roadmap_share_links_user_id', 'roadmap_share_links', ['user_id'])
    op.create_index('ix_roadmap_share_links_roadmap_id', 'roadmap_share_links', ['roadmap_id'])

    op.create_table('mentor_referrals', *identity(), user_fk(),
        sa.Column('category', sa.String(30), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('share_progress_report', sa.Boolean(), nullable=False),
        sa.Column('preferred_contact', sa.String(200)),
        sa.Column('status', sa.String(20), nullable=False, server_default='open'),
        user_fk('assigned_to_id', 'SET NULL', True),
        sa.Column('staff_note', sa.Text()),
        sa.Column('closed_at', sa.DateTime(timezone=True)),
        sa.CheckConstraint("category IN ('academic','career','wellbeing','accessibility','other')", name='ck_referral_category'),
        sa.CheckConstraint("status IN ('open','in_review','closed')", name='ck_referral_status'),
        sa.CheckConstraint("(status = 'closed') = (closed_at IS NOT NULL)", name='ck_referral_closed'))
    op.create_index('ix_mentor_referrals_user_id', 'mentor_referrals', ['user_id'])
    op.create_index('ix_mentor_referrals_status', 'mentor_referrals', ['status'])

    op.add_column('learning_roadmaps', sa.Column('review_on', sa.Date()))
    op.add_column('learning_roadmaps', sa.Column('student_feedback', sa.Text()))

    # Seeded role ids may be ahead of the id sequence, so choose the next id explicitly.
    op.execute("INSERT INTO roles (id, name) SELECT COALESCE(MAX(id), 0) + 1, 'faculty' FROM roles "
               "HAVING NOT COALESCE(bool_or(name = 'faculty'), false)")


def downgrade():
    # The faculty role row is left in place if accounts still reference it.
    op.execute("DELETE FROM roles WHERE name = 'faculty' AND NOT EXISTS (SELECT 1 FROM users u WHERE u.role_id = roles.id)")
    op.drop_column('learning_roadmaps', 'student_feedback')
    op.drop_column('learning_roadmaps', 'review_on')
    for table in ('mentor_referrals', 'roadmap_share_links', 'audit_events', 'consent_records',
                  'academic_attendance', 'academic_marks', 'academic_subjects'):
        op.drop_table(table)
