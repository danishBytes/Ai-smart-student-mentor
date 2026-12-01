BEGIN;

-- Running upgrade b2d6f8e14506 -> c3e8f0a25607

ALTER TABLE users ALTER COLUMN email DROP NOT NULL;

ALTER TABLE users ADD COLUMN username VARCHAR(50);

CREATE UNIQUE INDEX ix_users_username ON users (username);

ALTER TABLE users ADD COLUMN must_change_password BOOLEAN DEFAULT false NOT NULL;

ALTER TABLE users ADD COLUMN staff_permissions JSON;

ALTER TABLE users ADD COLUMN last_login_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE student_profiles ADD COLUMN learner_type VARCHAR(20);

ALTER TABLE student_profiles ADD COLUMN age_band VARCHAR(20);

ALTER TABLE student_profiles ADD COLUMN preferred_language VARCHAR(20);

ALTER TABLE student_profiles ADD COLUMN school_name VARCHAR(255);

ALTER TABLE student_profiles ADD COLUMN grade_level VARCHAR(30);

ALTER TABLE student_profiles ADD COLUMN subjects JSON;

ALTER TABLE student_profiles ADD COLUMN enrollment_number VARCHAR(60);

ALTER TABLE student_profiles ADD COLUMN semester VARCHAR(20);

ALTER TABLE student_profiles ADD COLUMN graduation_year INTEGER;

ALTER TABLE student_profiles ADD COLUMN institution_status VARCHAR(20) DEFAULT 'not_submitted' NOT NULL;

ALTER TABLE student_profiles ADD COLUMN institution_status_reason TEXT;

ALTER TABLE student_profiles ADD COLUMN institution_reviewed_by_id UUID;

ALTER TABLE student_profiles ADD CONSTRAINT fk_profile_institution_reviewer FOREIGN KEY(institution_reviewed_by_id) REFERENCES users (id) ON DELETE SET NULL;

ALTER TABLE student_profiles ADD COLUMN institution_reviewed_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE student_profiles ADD COLUMN guardian_email VARCHAR(255);

ALTER TABLE student_profiles ADD COLUMN guardian_consent_status VARCHAR(20) DEFAULT 'not_required' NOT NULL;

ALTER TABLE student_profiles ADD COLUMN guardian_token_hash VARCHAR(64);

ALTER TABLE student_profiles ADD UNIQUE (guardian_token_hash);

ALTER TABLE student_profiles ADD COLUMN guardian_token_expires_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE student_profiles ADD COLUMN guardian_consented_at TIMESTAMP WITH TIME ZONE;

CREATE INDEX ix_student_profiles_learner_type ON student_profiles (learner_type);

ALTER TABLE student_profiles ADD CONSTRAINT ck_profile_learner_type CHECK (learner_type IS NULL OR learner_type IN ('college','school','self'));

ALTER TABLE student_profiles ADD CONSTRAINT ck_profile_age_band CHECK (age_band IS NULL OR age_band IN ('under_13','13_15','16_17','18_plus'));

ALTER TABLE student_profiles ADD CONSTRAINT ck_profile_institution_status CHECK (institution_status IN ('not_submitted','pending','verified','rejected'));

ALTER TABLE student_profiles ADD CONSTRAINT ck_profile_guardian_status CHECK (guardian_consent_status IN ('not_required','pending','confirmed'));

CREATE TABLE academic_documents (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    user_id UUID NOT NULL,
    document_type VARCHAR(30) NOT NULL,
    title VARCHAR(150) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    content_type VARCHAR(60) NOT NULL,
    size_bytes INTEGER NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    storage_key VARCHAR(80) NOT NULL,
    status VARCHAR(20) DEFAULT 'pending' NOT NULL,
    review_reason TEXT,
    reviewed_by_id UUID,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    CONSTRAINT ck_academic_document_type CHECK (document_type IN ('id_card','enrolment_letter','marksheet','transcript','fee_receipt','other')),
    CONSTRAINT ck_academic_document_status CHECK (status IN ('pending','verified','rejected')),
    CONSTRAINT ck_academic_document_review CHECK ((status = 'pending') = (reviewed_at IS NULL)),
    CONSTRAINT ck_academic_document_reason CHECK (status <> 'rejected' OR length(trim(coalesce(review_reason, ''))) > 0),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    UNIQUE (storage_key),
    FOREIGN KEY(reviewed_by_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_academic_documents_user_id ON academic_documents (user_id);

CREATE INDEX ix_academic_documents_status ON academic_documents (status);

CREATE TABLE contact_messages (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(255) NOT NULL,
    topic VARCHAR(30) NOT NULL,
    subject VARCHAR(150) NOT NULL,
    message TEXT NOT NULL,
    status VARCHAR(20) DEFAULT 'new' NOT NULL,
    user_id UUID,
    handled_by_id UUID,
    staff_note TEXT,
    PRIMARY KEY (id),
    CONSTRAINT ck_contact_topic CHECK (topic IN ('general','learner_support','institution','privacy','technical')),
    CONSTRAINT ck_contact_status CHECK (status IN ('new','in_progress','closed')),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL,
    FOREIGN KEY(handled_by_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_contact_messages_status ON contact_messages (status);

UPDATE alembic_version SET version_num='c3e8f0a25607' WHERE alembic_version.version_num = 'b2d6f8e14506';

COMMIT;
