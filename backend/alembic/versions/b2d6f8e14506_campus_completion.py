"""Campus completion: enrolments, institution settings, departments, faculty scoping, kiosk devices,
structured profile fields.

Additive only: new tables and nullable columns. No existing rows are modified or deleted, except
inserting the single default `institution_settings` row.
"""
from alembic import op
import sqlalchemy as sa

revision = 'b2d6f8e14506'
down_revision = 'a1c5e7d93405'
branch_labels = None
depends_on = None


def identity():
    return [sa.Column('id', sa.UUID(), primary_key=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)]


PROFILE_COLUMNS = ('technical_skills', 'projects', 'portfolio_links', 'learning_interests', 'target_roles')


def upgrade():
    op.create_table('academic_enrolments', *identity(),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('subject_id', sa.UUID(), sa.ForeignKey('academic_subjects.id'), nullable=False),
        sa.Column('term', sa.String(40), nullable=False),
        sa.Column('source', sa.String(30), nullable=False),
        sa.Column('source_reference', sa.String(200)),
        sa.Column('synced_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('user_id', 'subject_id', 'term', name='uq_academic_enrolment'),
        sa.CheckConstraint("source IN ('synthetic_demo','manual_import','institution_api')", name='ck_enrolment_source'),
        sa.CheckConstraint('length(trim(term)) > 0', name='ck_enrolment_term'))
    op.create_index('ix_academic_enrolments_user_id', 'academic_enrolments', ['user_id'])
    op.create_index('ix_academic_enrolments_subject_id', 'academic_enrolments', ['subject_id'])

    op.create_table('institution_settings',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('short_name', sa.String(40)),
        sa.Column('support_contact', sa.String(200)),
        sa.Column('privacy_contact', sa.String(200)),
        sa.Column('kiosk_idle_seconds', sa.Integer(), nullable=False, server_default='90'),
        sa.Column('aggregate_min_group_size', sa.Integer(), nullable=False, server_default='5'),
        sa.Column('updated_at', sa.DateTime(timezone=True)),
        sa.Column('updated_by_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.CheckConstraint('id = 1', name='ck_institution_single_row'),
        sa.CheckConstraint('kiosk_idle_seconds BETWEEN 30 AND 600', name='ck_institution_idle'),
        sa.CheckConstraint('aggregate_min_group_size BETWEEN 5 AND 100', name='ck_institution_min_group'))
    op.execute("INSERT INTO institution_settings (id, name) VALUES (1, 'Trialshopy campus')")

    op.create_table('departments', *identity(),
        sa.Column('code', sa.String(20), nullable=False, unique=True),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.CheckConstraint("code ~ '^[A-Z0-9][A-Z0-9-]{1,19}$'", name='ck_department_code'),
        sa.CheckConstraint('length(trim(name)) > 0', name='ck_department_name'))

    op.create_table('faculty_departments', *identity(),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('department_id', sa.UUID(), sa.ForeignKey('departments.id', ondelete='CASCADE'), nullable=False),
        sa.UniqueConstraint('user_id', 'department_id', name='uq_faculty_department'))
    op.create_index('ix_faculty_departments_user_id', 'faculty_departments', ['user_id'])
    op.create_index('ix_faculty_departments_department_id', 'faculty_departments', ['department_id'])

    op.create_table('kiosk_devices', *identity(),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('location', sa.String(200)),
        sa.Column('token_hash', sa.String(64), nullable=False, unique=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'),
        sa.Column('last_heartbeat_at', sa.DateTime(timezone=True)),
        sa.Column('last_status', sa.JSON()),
        sa.Column('heartbeat_count', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('registered_by_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.CheckConstraint('length(trim(name)) > 0', name='ck_kiosk_name'))

    for column in PROFILE_COLUMNS:
        op.add_column('student_profiles', sa.Column(column, sa.JSON(), nullable=True))
    op.add_column('student_profiles', sa.Column('department_id', sa.UUID(),
                                                sa.ForeignKey('departments.id', ondelete='SET NULL',
                                                              name='fk_student_profiles_department'), nullable=True))
    op.create_index('ix_student_profiles_department_id', 'student_profiles', ['department_id'])
    op.add_column('mentor_referrals', sa.Column('department_id', sa.UUID(),
                                                sa.ForeignKey('departments.id', ondelete='SET NULL',
                                                              name='fk_mentor_referrals_department'), nullable=True))
    op.create_index('ix_mentor_referrals_department_id', 'mentor_referrals', ['department_id'])


def downgrade():
    op.drop_index('ix_mentor_referrals_department_id', 'mentor_referrals')
    op.drop_constraint('fk_mentor_referrals_department', 'mentor_referrals', type_='foreignkey')
    op.drop_column('mentor_referrals', 'department_id')
    op.drop_index('ix_student_profiles_department_id', 'student_profiles')
    op.drop_constraint('fk_student_profiles_department', 'student_profiles', type_='foreignkey')
    op.drop_column('student_profiles', 'department_id')
    for column in reversed(PROFILE_COLUMNS):
        op.drop_column('student_profiles', column)
    op.drop_table('kiosk_devices')
    op.drop_index('ix_faculty_departments_department_id', 'faculty_departments')
    op.drop_index('ix_faculty_departments_user_id', 'faculty_departments')
    op.drop_table('faculty_departments')
    op.drop_table('departments')
    op.drop_table('institution_settings')
    op.drop_index('ix_academic_enrolments_subject_id', 'academic_enrolments')
    op.drop_index('ix_academic_enrolments_user_id', 'academic_enrolments')
    op.drop_table('academic_enrolments')
