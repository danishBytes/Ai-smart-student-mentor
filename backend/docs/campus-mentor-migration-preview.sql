BEGIN;

-- Running upgrade a175e8c36405 -> a1c5e7d93405

CREATE TABLE academic_subjects (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    code VARCHAR(20) NOT NULL,
    name VARCHAR(200) NOT NULL,
    programme VARCHAR(200),
    semester INTEGER,
    is_active BOOLEAN DEFAULT 'true' NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_subject_code CHECK (code ~ '^[A-Z0-9][A-Z0-9-]{1,19}$'),
    CONSTRAINT ck_subject_name CHECK (length(trim(name)) > 0),
    CONSTRAINT ck_subject_semester CHECK (semester IS NULL OR semester BETWEEN 1 AND 16),
    UNIQUE (code)
);

CREATE TABLE academic_marks (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    user_id UUID NOT NULL,
    subject_id UUID NOT NULL,
    assessment_name VARCHAR(200) NOT NULL,
    assessment_type VARCHAR(20) NOT NULL,
    score NUMERIC(7, 2) NOT NULL,
    max_score NUMERIC(7, 2) NOT NULL,
    assessed_on DATE NOT NULL,
    source VARCHAR(30) NOT NULL,
    source_reference VARCHAR(200),
    synced_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_academic_mark UNIQUE (user_id, subject_id, assessment_name, assessed_on),
    CONSTRAINT ck_mark_score CHECK (max_score > 0 AND score >= 0 AND score <= max_score),
    CONSTRAINT ck_mark_type CHECK (assessment_type IN ('quiz','assignment','internal','midterm','endterm','lab','project')),
    CONSTRAINT ck_mark_source CHECK (source IN ('synthetic_demo','manual_import','institution_api')),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY(subject_id) REFERENCES academic_subjects (id)
);

CREATE INDEX ix_academic_marks_user_id ON academic_marks (user_id);

CREATE INDEX ix_academic_marks_subject_id ON academic_marks (subject_id);

CREATE TABLE academic_attendance (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    user_id UUID NOT NULL,
    subject_id UUID NOT NULL,
    period_start DATE NOT NULL,
    period_end DATE NOT NULL,
    sessions_held INTEGER NOT NULL,
    sessions_attended INTEGER NOT NULL,
    source VARCHAR(30) NOT NULL,
    source_reference VARCHAR(200),
    synced_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_attendance_period UNIQUE (user_id, subject_id, period_start),
    CONSTRAINT ck_attendance_counts CHECK (sessions_held > 0 AND sessions_attended >= 0 AND sessions_attended <= sessions_held),
    CONSTRAINT ck_attendance_period CHECK (period_end >= period_start),
    CONSTRAINT ck_attendance_source CHECK (source IN ('synthetic_demo','manual_import','institution_api')),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY(subject_id) REFERENCES academic_subjects (id)
);

CREATE INDEX ix_academic_attendance_user_id ON academic_attendance (user_id);

CREATE INDEX ix_academic_attendance_subject_id ON academic_attendance (subject_id);

CREATE TABLE consent_records (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    user_id UUID NOT NULL,
    purpose VARCHAR(40) NOT NULL,
    granted BOOLEAN NOT NULL,
    notice_version VARCHAR(40) NOT NULL,
    channel VARCHAR(20) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_consent_purpose CHECK (purpose IN ('academic_records','kiosk_session','share_with_mentor')),
    CONSTRAINT ck_consent_channel CHECK (channel IN ('web','kiosk')),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_consent_records_user_id ON consent_records (user_id);

CREATE TABLE audit_events (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    actor_user_id UUID,
    actor_role VARCHAR(50),
    action VARCHAR(80) NOT NULL,
    subject_user_id UUID,
    resource_type VARCHAR(60),
    resource_id VARCHAR(64),
    details JSON NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(actor_user_id) REFERENCES users (id) ON DELETE SET NULL,
    FOREIGN KEY(subject_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_audit_events_created_at ON audit_events (created_at);

CREATE INDEX ix_audit_events_actor_user_id ON audit_events (actor_user_id);

CREATE INDEX ix_audit_events_action ON audit_events (action);

CREATE INDEX ix_audit_events_subject_user_id ON audit_events (subject_user_id);

CREATE TABLE roadmap_share_links (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    user_id UUID NOT NULL,
    roadmap_id UUID NOT NULL,
    token_hash VARCHAR(64) NOT NULL,
    channel VARCHAR(20) NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    revoked_at TIMESTAMP WITH TIME ZONE,
    last_accessed_at TIMESTAMP WITH TIME ZONE,
    access_count INTEGER DEFAULT '0' NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_share_expiry CHECK (expires_at > created_at),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY(roadmap_id) REFERENCES learning_roadmaps (id) ON DELETE CASCADE,
    UNIQUE (token_hash)
);

CREATE INDEX ix_roadmap_share_links_user_id ON roadmap_share_links (user_id);

CREATE INDEX ix_roadmap_share_links_roadmap_id ON roadmap_share_links (roadmap_id);

CREATE TABLE mentor_referrals (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    user_id UUID NOT NULL,
    category VARCHAR(30) NOT NULL,
    message TEXT NOT NULL,
    share_progress_report BOOLEAN NOT NULL,
    preferred_contact VARCHAR(200),
    status VARCHAR(20) DEFAULT 'open' NOT NULL,
    assigned_to_id UUID,
    staff_note TEXT,
    closed_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    CONSTRAINT ck_referral_category CHECK (category IN ('academic','career','wellbeing','accessibility','other')),
    CONSTRAINT ck_referral_status CHECK (status IN ('open','in_review','closed')),
    CONSTRAINT ck_referral_closed CHECK ((status = 'closed') = (closed_at IS NOT NULL)),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY(assigned_to_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_mentor_referrals_user_id ON mentor_referrals (user_id);

CREATE INDEX ix_mentor_referrals_status ON mentor_referrals (status);

ALTER TABLE learning_roadmaps ADD COLUMN review_on DATE;

ALTER TABLE learning_roadmaps ADD COLUMN student_feedback TEXT;

INSERT INTO roles (id, name) SELECT COALESCE(MAX(id), 0) + 1, 'faculty' FROM roles HAVING NOT COALESCE(bool_or(name = 'faculty'), false);

UPDATE alembic_version SET version_num='a1c5e7d93405' WHERE alembic_version.version_num = 'a175e8c36405';

COMMIT;
