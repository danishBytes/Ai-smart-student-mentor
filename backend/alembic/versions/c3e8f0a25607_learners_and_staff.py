"""Learner categories, guardian consent, academic evidence, contact messages and username staff login.

Additive only: new tables, new nullable or defaulted columns, and `users.email` relaxed to
nullable so provisioned staff accounts may exist without an email address. No existing row is
modified or deleted. Existing staff keep working with email sessions already issued, but must be
given a username (super administrator portal or `app.commands.staff_access`) to sign in again.
"""
from alembic import op
import sqlalchemy as sa

revision = 'c3e8f0a25607'
down_revision = 'b2d6f8e14506'
branch_labels = None
depends_on = None


def identity():
    return [sa.Column('id', sa.UUID(), primary_key=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)]


PROFILE_CHECKS = {
    'ck_profile_learner_type': "learner_type IS NULL OR learner_type IN ('college','school','self')",
    'ck_profile_age_band': "age_band IS NULL OR age_band IN ('under_13','13_15','16_17','18_plus')",
    'ck_profile_institution_status': "institution_status IN ('not_submitted','pending','verified','rejected')",
    'ck_profile_guardian_status': "guardian_consent_status IN ('not_required','pending','confirmed')",
}


def upgrade():
    op.alter_column('users', 'email', existing_type=sa.String(255), nullable=True)
    op.add_column('users', sa.Column('username', sa.String(50), nullable=True))
    op.create_index('ix_users_username', 'users', ['username'], unique=True)
    op.add_column('users', sa.Column('must_change_password', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('users', sa.Column('staff_permissions', sa.JSON(), nullable=True))
    op.add_column('users', sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True))

    columns = [
        sa.Column('learner_type', sa.String(20)),
        sa.Column('age_band', sa.String(20)),
        sa.Column('preferred_language', sa.String(20)),
        sa.Column('school_name', sa.String(255)),
        sa.Column('grade_level', sa.String(30)),
        sa.Column('subjects', sa.JSON()),
        sa.Column('enrollment_number', sa.String(60)),
        sa.Column('semester', sa.String(20)),
        sa.Column('graduation_year', sa.Integer()),
        sa.Column('institution_status', sa.String(20), server_default='not_submitted', nullable=False),
        sa.Column('institution_status_reason', sa.Text()),
        sa.Column('institution_reviewed_by_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL',
                                                                        name='fk_profile_institution_reviewer')),
        sa.Column('institution_reviewed_at', sa.DateTime(timezone=True)),
        sa.Column('guardian_email', sa.String(255)),
        sa.Column('guardian_consent_status', sa.String(20), server_default='not_required', nullable=False),
        sa.Column('guardian_token_hash', sa.String(64), unique=True),
        sa.Column('guardian_token_expires_at', sa.DateTime(timezone=True)),
        sa.Column('guardian_consented_at', sa.DateTime(timezone=True)),
    ]
    for column in columns:
        op.add_column('student_profiles', column)
    op.create_index('ix_student_profiles_learner_type', 'student_profiles', ['learner_type'])
    for name, condition in PROFILE_CHECKS.items():
        op.create_check_constraint(name, 'student_profiles', condition)

    op.create_table('academic_documents', *identity(),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('document_type', sa.String(30), nullable=False),
        sa.Column('title', sa.String(150), nullable=False),
        sa.Column('original_filename', sa.String(255), nullable=False),
        sa.Column('content_type', sa.String(60), nullable=False),
        sa.Column('size_bytes', sa.Integer(), nullable=False),
        sa.Column('sha256', sa.String(64), nullable=False),
        sa.Column('storage_key', sa.String(80), nullable=False, unique=True),
        sa.Column('status', sa.String(20), server_default='pending', nullable=False),
        sa.Column('review_reason', sa.Text()),
        sa.Column('reviewed_by_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('reviewed_at', sa.DateTime(timezone=True)),
        sa.CheckConstraint("document_type IN ('id_card','enrolment_letter','marksheet','transcript','fee_receipt','other')",
                           name='ck_academic_document_type'),
        sa.CheckConstraint("status IN ('pending','verified','rejected')", name='ck_academic_document_status'),
        sa.CheckConstraint("(status = 'pending') = (reviewed_at IS NULL)", name='ck_academic_document_review'),
        sa.CheckConstraint("status <> 'rejected' OR length(trim(coalesce(review_reason, ''))) > 0",
                           name='ck_academic_document_reason'))
    op.create_index('ix_academic_documents_user_id', 'academic_documents', ['user_id'])
    op.create_index('ix_academic_documents_status', 'academic_documents', ['status'])

    op.create_table('contact_messages', *identity(),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('email', sa.String(255), nullable=False),
        sa.Column('topic', sa.String(30), nullable=False),
        sa.Column('subject', sa.String(150), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('status', sa.String(20), server_default='new', nullable=False),
        sa.Column('user_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('handled_by_id', sa.UUID(), sa.ForeignKey('users.id', ondelete='SET NULL')),
        sa.Column('staff_note', sa.Text()),
        sa.CheckConstraint("topic IN ('general','learner_support','institution','privacy','technical')",
                           name='ck_contact_topic'),
        sa.CheckConstraint("status IN ('new','in_progress','closed')", name='ck_contact_status'))
    op.create_index('ix_contact_messages_status', 'contact_messages', ['status'])


def downgrade():
    # Refuses to run if any account has no email, rather than inventing addresses.
    op.drop_index('ix_contact_messages_status', table_name='contact_messages')
    op.drop_table('contact_messages')
    op.drop_index('ix_academic_documents_status', table_name='academic_documents')
    op.drop_index('ix_academic_documents_user_id', table_name='academic_documents')
    op.drop_table('academic_documents')
    for name in PROFILE_CHECKS:
        op.drop_constraint(name, 'student_profiles', type_='check')
    op.drop_index('ix_student_profiles_learner_type', table_name='student_profiles')
    for name in ('guardian_consented_at', 'guardian_token_expires_at', 'guardian_token_hash', 'guardian_consent_status',
                 'guardian_email', 'institution_reviewed_at', 'institution_reviewed_by_id', 'institution_status_reason',
                 'institution_status', 'graduation_year', 'semester', 'enrollment_number', 'subjects', 'grade_level',
                 'school_name', 'preferred_language', 'age_band', 'learner_type'):
        op.drop_column('student_profiles', name)
    op.drop_column('users', 'last_login_at')
    op.drop_column('users', 'staff_permissions')
    op.drop_column('users', 'must_change_password')
    op.drop_index('ix_users_username', table_name='users')
    op.drop_column('users', 'username')
    op.alter_column('users', 'email', existing_type=sa.String(255), nullable=False)
