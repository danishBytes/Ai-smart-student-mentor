BEGIN;

-- Running upgrade e953c6a14203 -> f064d7b25304

CREATE TABLE learning_roadmaps (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    user_id UUID NOT NULL,
    version INTEGER NOT NULL,
    is_active BOOLEAN NOT NULL,
    fingerprint VARCHAR(64) NOT NULL,
    context JSON NOT NULL,
    archived_view JSON,
    PRIMARY KEY (id),
    CONSTRAINT uq_roadmap_version UNIQUE (user_id, version),
    CONSTRAINT ck_roadmap_version CHECK (version > 0),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_learning_roadmaps_user_id ON learning_roadmaps (user_id);

CREATE UNIQUE INDEX uq_roadmap_active ON learning_roadmaps (user_id) WHERE is_active;

CREATE TABLE learning_milestones (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    roadmap_id UUID NOT NULL,
    position INTEGER NOT NULL,
    plan JSON NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE,
    PRIMARY KEY (id),
    CONSTRAINT uq_milestone_position UNIQUE (roadmap_id, position),
    CONSTRAINT ck_milestone_position CHECK (position > 0),
    FOREIGN KEY(roadmap_id) REFERENCES learning_roadmaps (id) ON DELETE CASCADE
);

CREATE INDEX ix_learning_milestones_roadmap_id ON learning_milestones (roadmap_id);

CREATE TABLE student_resource_progress (
    id UUID NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
    user_id UUID NOT NULL,
    resource_id UUID NOT NULL,
    percent INTEGER NOT NULL,
    minutes_spent INTEGER NOT NULL,
    completed_at TIMESTAMP WITH TIME ZONE,
    completion_source VARCHAR(30),
    PRIMARY KEY (id),
    CONSTRAINT uq_student_resource_progress UNIQUE (user_id, resource_id),
    CONSTRAINT ck_progress_percent CHECK (percent BETWEEN 0 AND 100),
    CONSTRAINT ck_progress_minutes CHECK (minutes_spent BETWEEN 0 AND 525600),
    CONSTRAINT ck_progress_source CHECK (completion_source IS NULL OR completion_source = 'student_report'),
    CONSTRAINT ck_progress_completion CHECK ((percent < 100 AND completed_at IS NULL AND completion_source IS NULL) OR (percent = 100 AND completed_at IS NOT NULL AND completion_source IS NOT NULL)),
    FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY(resource_id) REFERENCES learning_resources (id)
);

CREATE INDEX ix_student_resource_progress_user_id ON student_resource_progress (user_id);

CREATE INDEX ix_student_resource_progress_resource_id ON student_resource_progress (resource_id);

UPDATE alembic_version SET version_num='f064d7b25304' WHERE alembic_version.version_num = 'e953c6a14203';

COMMIT;
