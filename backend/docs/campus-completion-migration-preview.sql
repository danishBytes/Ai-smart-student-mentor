BEGIN;

-- Running upgrade a1c5e7d93405 -> b2d6f8e14506

CREATE TABLE academic_enrolments (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    user_id UUID NOT NULL,
    subject_id UUID NOT NULL,
    term VARCHAR(40) NOT NULL,
    source VARCHAR(30) NOT NULL,
    source_reference VARCHAR(200),
    synced_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_academic_enrolment UNIQUE (user_id, subject_id, term),
    CONSTRAINT ck_enrolment_source CHECK (source IN ('synthetic_demo','manual_import','institution_api')),
    CONSTRAINT ck_enrolment_term CHECK (length(trim(term)) > 0),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY(subject_id) REFERENCES academic_subjects (id)
);

CREATE INDEX ix_academic_enrolments_user_id ON academic_enrolments (user_id);

CREATE INDEX ix_academic_enrolments_subject_id ON academic_enrolments (subject_id);

CREATE TABLE institution_settings (
    id SERIAL NOT NULL,
    name VARCHAR(200) NOT NULL,
    short_name VARCHAR(40),
    support_contact VARCHAR(200),
    privacy_contact VARCHAR(200),
    kiosk_idle_seconds INTEGER DEFAULT '90' NOT NULL,
    aggregate_min_group_size INTEGER DEFAULT '5' NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE,
    updated_by_id UUID,
    PRIMARY KEY (id),
    CONSTRAINT ck_institution_single_row CHECK (id = 1),
    CONSTRAINT ck_institution_idle CHECK (kiosk_idle_seconds BETWEEN 30 AND 600),
    CONSTRAINT ck_institution_min_group CHECK (aggregate_min_group_size BETWEEN 5 AND 100),
    FOREIGN KEY(updated_by_id) REFERENCES users (id) ON DELETE SET NULL
);

INSERT INTO institution_settings (id, name) VALUES (1, 'Trialshopy campus');

CREATE TABLE departments (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    code VARCHAR(20) NOT NULL,
    name VARCHAR(200) NOT NULL,
    is_active BOOLEAN DEFAULT 'true' NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT ck_department_code CHECK (code ~ '^[A-Z0-9][A-Z0-9-]{1,19}$'),
    CONSTRAINT ck_department_name CHECK (length(trim(name)) > 0),
    UNIQUE (code)
);

CREATE TABLE faculty_departments (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    user_id UUID NOT NULL,
    department_id UUID NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_faculty_department UNIQUE (user_id, department_id),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE CASCADE
);

CREATE INDEX ix_faculty_departments_user_id ON faculty_departments (user_id);

CREATE INDEX ix_faculty_departments_department_id ON faculty_departments (department_id);

CREATE TABLE kiosk_devices (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    name VARCHAR(100) NOT NULL,
    location VARCHAR(200),
    token_hash VARCHAR(64) NOT NULL,
    is_active BOOLEAN DEFAULT 'true' NOT NULL,
    last_heartbeat_at TIMESTAMP WITH TIME ZONE,
    last_status JSON,
    heartbeat_count INTEGER DEFAULT '0' NOT NULL,
    registered_by_id UUID,
    PRIMARY KEY (id),
    CONSTRAINT ck_kiosk_name CHECK (length(trim(name)) > 0),
    UNIQUE (token_hash),
    FOREIGN KEY(registered_by_id) REFERENCES users (id) ON DELETE SET NULL
);

ALTER TABLE student_profiles ADD COLUMN technical_skills JSON;

ALTER TABLE student_profiles ADD COLUMN projects JSON;

ALTER TABLE student_profiles ADD COLUMN portfolio_links JSON;

ALTER TABLE student_profiles ADD COLUMN learning_interests JSON;

ALTER TABLE student_profiles ADD COLUMN target_roles JSON;

ALTER TABLE student_profiles ADD COLUMN department_id UUID;

ALTER TABLE student_profiles ADD CONSTRAINT fk_student_profiles_department FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE SET NULL;

CREATE INDEX ix_student_profiles_department_id ON student_profiles (department_id);

ALTER TABLE mentor_referrals ADD COLUMN department_id UUID;

ALTER TABLE mentor_referrals ADD CONSTRAINT fk_mentor_referrals_department FOREIGN KEY(department_id) REFERENCES departments (id) ON DELETE SET NULL;

CREATE INDEX ix_mentor_referrals_department_id ON mentor_referrals (department_id);

UPDATE alembic_version SET version_num='b2d6f8e14506' WHERE alembic_version.version_num = 'a1c5e7d93405';

COMMIT;
