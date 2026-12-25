BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> bfeabdab24a7

CREATE TABLE organizations (
    name VARCHAR(200) NOT NULL, 
    slug VARCHAR(80) NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_organizations PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_organizations_slug ON organizations (slug);

CREATE TABLE permissions (
    code VARCHAR(80) NOT NULL, 
    module VARCHAR(40) NOT NULL, 
    description VARCHAR(300) NOT NULL, 
    id UUID NOT NULL, 
    CONSTRAINT pk_permissions PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_permissions_code ON permissions (code);

CREATE INDEX ix_permissions_module ON permissions (module);

CREATE TABLE users (
    email VARCHAR(320) NOT NULL, 
    full_name VARCHAR(200) NOT NULL, 
    password_hash VARCHAR(255) NOT NULL, 
    is_active BOOLEAN NOT NULL, 
    is_superadmin BOOLEAN NOT NULL, 
    last_login_at TIMESTAMP WITH TIME ZONE, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_users PRIMARY KEY (id)
);

CREATE UNIQUE INDEX ix_users_email ON users (email);

CREATE TABLE audit_logs (
    organization_id UUID, 
    actor_user_id UUID, 
    actor_type VARCHAR(20) NOT NULL, 
    action VARCHAR(80) NOT NULL, 
    entity_type VARCHAR(60) NOT NULL, 
    entity_id VARCHAR(64), 
    payload JSON, 
    ip_address VARCHAR(45), 
    user_agent VARCHAR(255), 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    id UUID NOT NULL, 
    CONSTRAINT pk_audit_logs PRIMARY KEY (id), 
    CONSTRAINT fk_audit_logs_actor_user_id_users FOREIGN KEY(actor_user_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_audit_logs_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE SET NULL
);

CREATE INDEX ix_audit_logs_action ON audit_logs (action);

CREATE INDEX ix_audit_logs_actor_user_id ON audit_logs (actor_user_id);

CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);

CREATE INDEX ix_audit_logs_entity ON audit_logs (entity_type, entity_id);

CREATE INDEX ix_audit_logs_org_created ON audit_logs (organization_id, created_at);

CREATE INDEX ix_audit_logs_organization_id ON audit_logs (organization_id);

CREATE TABLE branches (
    organization_id UUID NOT NULL, 
    name VARCHAR(200) NOT NULL, 
    code VARCHAR(40) NOT NULL, 
    is_active BOOLEAN NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_branches PRIMARY KEY (id), 
    CONSTRAINT fk_branches_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT uq_branches_organization_id_code UNIQUE (organization_id, code)
);

CREATE INDEX ix_branches_organization_id ON branches (organization_id);

CREATE TABLE roles (
    organization_id UUID, 
    slug VARCHAR(60) NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    description VARCHAR(400), 
    is_system BOOLEAN NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_roles PRIMARY KEY (id), 
    CONSTRAINT fk_roles_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT uq_roles_organization_id_slug UNIQUE (organization_id, slug)
);

CREATE INDEX ix_roles_organization_id ON roles (organization_id);

CREATE INDEX ix_roles_slug ON roles (slug);

CREATE TABLE sessions (
    user_id UUID NOT NULL, 
    token_hash VARCHAR(128) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    revoked_at TIMESTAMP WITH TIME ZONE, 
    ip_address VARCHAR(45), 
    user_agent VARCHAR(255), 
    id UUID NOT NULL, 
    CONSTRAINT pk_sessions PRIMARY KEY (id), 
    CONSTRAINT fk_sessions_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_sessions_token_hash UNIQUE (token_hash)
);

CREATE INDEX ix_sessions_user_id ON sessions (user_id);

CREATE TABLE departments (
    organization_id UUID NOT NULL, 
    branch_id UUID, 
    name VARCHAR(200) NOT NULL, 
    code VARCHAR(40) NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_departments PRIMARY KEY (id), 
    CONSTRAINT fk_departments_branch_id_branches FOREIGN KEY(branch_id) REFERENCES branches (id) ON DELETE SET NULL, 
    CONSTRAINT fk_departments_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT uq_departments_organization_id_code UNIQUE (organization_id, code)
);

CREATE INDEX ix_departments_branch_id ON departments (branch_id);

CREATE INDEX ix_departments_organization_id ON departments (organization_id);

CREATE TABLE invitations (
    organization_id UUID NOT NULL, 
    email VARCHAR(320) NOT NULL, 
    role_id UUID NOT NULL, 
    token_hash VARCHAR(128) NOT NULL, 
    invited_by_user_id UUID, 
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    accepted_at TIMESTAMP WITH TIME ZONE, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_invitations PRIMARY KEY (id), 
    CONSTRAINT fk_invitations_invited_by_user_id_users FOREIGN KEY(invited_by_user_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_invitations_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_invitations_role_id_roles FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE RESTRICT, 
    CONSTRAINT uq_invitations_token_hash UNIQUE (token_hash)
);

CREATE INDEX ix_invitations_email ON invitations (email);

CREATE INDEX ix_invitations_organization_id ON invitations (organization_id);

CREATE TABLE memberships (
    organization_id UUID NOT NULL, 
    user_id UUID NOT NULL, 
    role_id UUID NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_memberships PRIMARY KEY (id), 
    CONSTRAINT fk_memberships_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_memberships_role_id_roles FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE RESTRICT, 
    CONSTRAINT fk_memberships_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE, 
    CONSTRAINT uq_memberships_organization_id_user_id UNIQUE (organization_id, user_id)
);

CREATE INDEX ix_memberships_org_role ON memberships (organization_id, role_id);

CREATE INDEX ix_memberships_organization_id ON memberships (organization_id);

CREATE INDEX ix_memberships_user_id ON memberships (user_id);

CREATE TABLE role_permissions (
    role_id UUID NOT NULL, 
    permission_id UUID NOT NULL, 
    CONSTRAINT pk_role_permissions PRIMARY KEY (role_id, permission_id), 
    CONSTRAINT fk_role_permissions_permission_id_permissions FOREIGN KEY(permission_id) REFERENCES permissions (id) ON DELETE CASCADE, 
    CONSTRAINT fk_role_permissions_role_id_roles FOREIGN KEY(role_id) REFERENCES roles (id) ON DELETE CASCADE
);

INSERT INTO alembic_version (version_num) VALUES ('bfeabdab24a7') RETURNING alembic_version.version_num;

-- Running upgrade bfeabdab24a7 -> f152ba35d929

CREATE TABLE datasets (
    organization_id UUID NOT NULL, 
    created_by_user_id UUID, 
    name VARCHAR(200) NOT NULL, 
    source_filename VARCHAR(255) NOT NULL, 
    mime_type VARCHAR(120) NOT NULL, 
    byte_size INTEGER NOT NULL, 
    sheet_name VARCHAR(120), 
    row_count INTEGER NOT NULL, 
    column_count INTEGER NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    content_hash VARCHAR(64), 
    id UUID NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_datasets PRIMARY KEY (id), 
    CONSTRAINT fk_datasets_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_datasets_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE
);

CREATE INDEX ix_datasets_organization_id ON datasets (organization_id);

CREATE TABLE dataset_columns (
    dataset_id UUID NOT NULL, 
    position INTEGER NOT NULL, 
    name VARCHAR(200) NOT NULL, 
    detected_type VARCHAR(20) NOT NULL, 
    null_count INTEGER NOT NULL, 
    distinct_count INTEGER NOT NULL, 
    sample_values JSON, 
    id UUID NOT NULL, 
    CONSTRAINT pk_dataset_columns PRIMARY KEY (id), 
    CONSTRAINT fk_dataset_columns_dataset_id_datasets FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE
);

CREATE INDEX ix_dataset_columns_dataset_position ON dataset_columns (dataset_id, position);

CREATE TABLE import_runs (
    organization_id UUID NOT NULL, 
    dataset_id UUID NOT NULL, 
    created_by_user_id UUID, 
    status VARCHAR(20) NOT NULL, 
    rows_total INTEGER NOT NULL, 
    rows_accepted INTEGER NOT NULL, 
    rows_rejected INTEGER NOT NULL, 
    quality_score FLOAT NOT NULL, 
    report JSON, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    id UUID NOT NULL, 
    CONSTRAINT pk_import_runs PRIMARY KEY (id), 
    CONSTRAINT fk_import_runs_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_import_runs_dataset_id_datasets FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE, 
    CONSTRAINT fk_import_runs_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE
);

CREATE INDEX ix_import_runs_dataset_id ON import_runs (dataset_id);

CREATE INDEX ix_import_runs_organization_id ON import_runs (organization_id);

CREATE TABLE import_issues (
    import_run_id UUID NOT NULL, 
    row_number INTEGER, 
    column_name VARCHAR(200), 
    issue_type VARCHAR(40) NOT NULL, 
    message TEXT NOT NULL, 
    id UUID NOT NULL, 
    CONSTRAINT pk_import_issues PRIMARY KEY (id), 
    CONSTRAINT fk_import_issues_import_run_id_import_runs FOREIGN KEY(import_run_id) REFERENCES import_runs (id) ON DELETE CASCADE
);

CREATE INDEX ix_import_issues_run_type ON import_issues (import_run_id, issue_type);

UPDATE alembic_version SET version_num='f152ba35d929' WHERE alembic_version.version_num = 'bfeabdab24a7';

-- Running upgrade f152ba35d929 -> 8195ca604040

CREATE TABLE dataset_rows (
    dataset_id UUID NOT NULL, 
    row_number INTEGER NOT NULL, 
    values JSON NOT NULL, 
    id UUID NOT NULL, 
    CONSTRAINT pk_dataset_rows PRIMARY KEY (id), 
    CONSTRAINT fk_dataset_rows_dataset_id_datasets FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE
);

CREATE INDEX ix_dataset_rows_dataset_row ON dataset_rows (dataset_id, row_number);

UPDATE alembic_version SET version_num='8195ca604040' WHERE alembic_version.version_num = 'f152ba35d929';

-- Running upgrade 8195ca604040 -> 22fc90b8a803

ALTER TABLE import_issues ADD COLUMN code VARCHAR(40);

ALTER TABLE import_issues ADD COLUMN params JSON;

UPDATE alembic_version SET version_num='22fc90b8a803' WHERE alembic_version.version_num = '8195ca604040';

-- Running upgrade 22fc90b8a803 -> 9cbde731ac7d

ALTER TABLE dataset_columns ADD COLUMN type_source VARCHAR(10) DEFAULT 'detected' NOT NULL;

UPDATE alembic_version SET version_num='9cbde731ac7d' WHERE alembic_version.version_num = '22fc90b8a803';

-- Running upgrade 9cbde731ac7d -> 57516ec86ce3

CREATE TABLE saved_views (
    organization_id UUID NOT NULL, 
    dataset_id UUID NOT NULL, 
    created_by_user_id UUID, 
    name VARCHAR(120) NOT NULL, 
    period_start VARCHAR(10), 
    period_end VARCHAR(10), 
    compare VARCHAR(10) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    id UUID NOT NULL, 
    CONSTRAINT pk_saved_views PRIMARY KEY (id), 
    CONSTRAINT fk_saved_views_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_saved_views_dataset_id_datasets FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE, 
    CONSTRAINT fk_saved_views_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE
);

CREATE INDEX ix_saved_views_dataset_id ON saved_views (dataset_id);

CREATE INDEX ix_saved_views_organization_id ON saved_views (organization_id);

UPDATE alembic_version SET version_num='57516ec86ce3' WHERE alembic_version.version_num = '9cbde731ac7d';

-- Running upgrade 57516ec86ce3 -> a98ff88f62f3

ALTER TABLE datasets ADD COLUMN column_roles JSON;

UPDATE alembic_version SET version_num='a98ff88f62f3' WHERE alembic_version.version_num = '57516ec86ce3';

-- Running upgrade a98ff88f62f3 -> c1d2e3f4a5b6

CREATE TABLE reports (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    dataset_id UUID NOT NULL, 
    created_by_user_id UUID, 
    name VARCHAR(160) NOT NULL, 
    period_start VARCHAR(10), 
    period_end VARCHAR(10), 
    payload JSON NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_reports PRIMARY KEY (id), 
    CONSTRAINT fk_reports_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_reports_dataset_id_datasets FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE, 
    CONSTRAINT fk_reports_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_reports_organization_id ON reports (organization_id);

CREATE INDEX ix_reports_dataset_id ON reports (dataset_id);

UPDATE alembic_version SET version_num='c1d2e3f4a5b6' WHERE alembic_version.version_num = 'a98ff88f62f3';

-- Running upgrade c1d2e3f4a5b6 -> d4e5f6a7b8c9

CREATE TABLE decisions (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    dataset_id UUID, 
    kind VARCHAR(40) NOT NULL, 
    title VARCHAR(200) NOT NULL, 
    summary TEXT NOT NULL, 
    payload JSON NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    proposed_by_user_id UUID, 
    decided_by_user_id UUID, 
    decided_at TIMESTAMP WITH TIME ZONE, 
    decision_note TEXT, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_decisions PRIMARY KEY (id), 
    CONSTRAINT fk_decisions_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_decisions_dataset_id_datasets FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE SET NULL, 
    CONSTRAINT fk_decisions_proposed_by_user_id_users FOREIGN KEY(proposed_by_user_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_decisions_decided_by_user_id_users FOREIGN KEY(decided_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_decisions_organization_id ON decisions (organization_id);

CREATE INDEX ix_decisions_dataset_id ON decisions (dataset_id);

UPDATE alembic_version SET version_num='d4e5f6a7b8c9' WHERE alembic_version.version_num = 'c1d2e3f4a5b6';

-- Running upgrade d4e5f6a7b8c9 -> e5f6a7b8c9d0

CREATE TABLE user_preferences (
    id UUID NOT NULL, 
    user_id UUID NOT NULL, 
    language VARCHAR(8) NOT NULL, 
    timezone VARCHAR(64) NOT NULL, 
    date_format VARCHAR(20) NOT NULL, 
    currency VARCHAR(8) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_user_preferences PRIMARY KEY (id), 
    CONSTRAINT fk_user_preferences_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX ix_user_preferences_user_id ON user_preferences (user_id);

UPDATE alembic_version SET version_num='e5f6a7b8c9d0' WHERE alembic_version.version_num = 'd4e5f6a7b8c9';

-- Running upgrade e5f6a7b8c9d0 -> f6a7b8c9d0e1

CREATE TABLE data_sources (
    id VARCHAR(36) NOT NULL, 
    organization_id VARCHAR(36) NOT NULL, 
    created_by_user_id VARCHAR(36), 
    name VARCHAR(200) NOT NULL, 
    kind VARCHAR(20) NOT NULL, 
    host VARCHAR(255), 
    port INTEGER, 
    database VARCHAR(200) NOT NULL, 
    username VARCHAR(200), 
    password_encrypted TEXT, 
    options JSON, 
    last_test_at TIMESTAMP WITH TIME ZONE, 
    last_test_ok BOOLEAN, 
    last_test_message TEXT, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_data_sources PRIMARY KEY (id), 
    CONSTRAINT fk_data_sources_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_data_sources_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_data_sources_organization_id ON data_sources (organization_id);

UPDATE alembic_version SET version_num='f6a7b8c9d0e1' WHERE alembic_version.version_num = 'e5f6a7b8c9d0';

-- Running upgrade f6a7b8c9d0e1 -> a7b8c9d0e1f2

CREATE TABLE sync_schedules (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    source_id UUID NOT NULL, 
    dataset_id UUID NOT NULL, 
    created_by_user_id UUID, 
    table_name VARCHAR(200), 
    query TEXT, 
    max_rows INTEGER NOT NULL, 
    interval_minutes INTEGER NOT NULL, 
    enabled BOOLEAN NOT NULL, 
    last_run_at TIMESTAMP WITH TIME ZONE, 
    next_run_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    last_status VARCHAR(20), 
    last_message TEXT, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_sync_schedules PRIMARY KEY (id), 
    CONSTRAINT fk_sync_schedules_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_sync_schedules_source_id_data_sources FOREIGN KEY(source_id) REFERENCES data_sources (id) ON DELETE CASCADE, 
    CONSTRAINT fk_sync_schedules_dataset_id_datasets FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE, 
    CONSTRAINT fk_sync_schedules_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_sync_schedules_organization_id ON sync_schedules (organization_id);

CREATE INDEX ix_sync_schedules_source_id ON sync_schedules (source_id);

CREATE INDEX ix_sync_schedules_dataset_id ON sync_schedules (dataset_id);

CREATE INDEX ix_sync_schedules_next_run_at ON sync_schedules (next_run_at);

UPDATE alembic_version SET version_num='a7b8c9d0e1f2' WHERE alembic_version.version_num = 'f6a7b8c9d0e1';

-- Running upgrade a7b8c9d0e1f2 -> b8c9d0e1f2a3

CREATE TABLE saved_queries (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    dataset_id UUID NOT NULL, 
    created_by_user_id UUID, 
    name VARCHAR(200) NOT NULL, 
    spec JSON NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_saved_queries PRIMARY KEY (id), 
    CONSTRAINT fk_saved_queries_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_saved_queries_dataset_id_datasets FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE, 
    CONSTRAINT fk_saved_queries_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_saved_queries_organization_id ON saved_queries (organization_id);

CREATE INDEX ix_saved_queries_dataset_id ON saved_queries (dataset_id);

UPDATE alembic_version SET version_num='b8c9d0e1f2a3' WHERE alembic_version.version_num = 'a7b8c9d0e1f2';

-- Running upgrade b8c9d0e1f2a3 -> c9d0e1f2a3b4

CREATE TABLE kpi_definitions (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    dataset_id UUID NOT NULL, 
    created_by_user_id UUID, 
    owner_name VARCHAR(120), 
    department VARCHAR(120), 
    name VARCHAR(200) NOT NULL, 
    unit VARCHAR(20), 
    spec JSON NOT NULL, 
    target FLOAT, 
    direction VARCHAR(20) NOT NULL, 
    warning_at FLOAT, 
    critical_at FLOAT, 
    current_version INTEGER NOT NULL, 
    is_active BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_kpi_definitions PRIMARY KEY (id), 
    CONSTRAINT fk_kpi_definitions_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_kpi_definitions_dataset_id_datasets FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE, 
    CONSTRAINT fk_kpi_definitions_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_kpi_definitions_organization_id ON kpi_definitions (organization_id);

CREATE INDEX ix_kpi_definitions_dataset_id ON kpi_definitions (dataset_id);

CREATE TABLE kpi_versions (
    id UUID NOT NULL, 
    kpi_id UUID NOT NULL, 
    version INTEGER NOT NULL, 
    snapshot JSON NOT NULL, 
    changed_by_user_id UUID, 
    note TEXT, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_kpi_versions PRIMARY KEY (id), 
    CONSTRAINT fk_kpi_versions_kpi_id_kpi_definitions FOREIGN KEY(kpi_id) REFERENCES kpi_definitions (id) ON DELETE CASCADE, 
    CONSTRAINT fk_kpi_versions_changed_by_user_id_users FOREIGN KEY(changed_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_kpi_versions_kpi_id ON kpi_versions (kpi_id);

UPDATE alembic_version SET version_num='c9d0e1f2a3b4' WHERE alembic_version.version_num = 'b8c9d0e1f2a3';

-- Running upgrade c9d0e1f2a3b4 -> d0e1f2a3b4c5

CREATE TABLE forecast_fits (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    dataset_id UUID NOT NULL, 
    created_by_user_id UUID, 
    model VARCHAR(40) NOT NULL, 
    parameters JSON, 
    mae FLOAT, 
    mape FLOAT, 
    holdout INTEGER NOT NULL, 
    periods INTEGER NOT NULL, 
    chosen BOOLEAN NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_forecast_fits PRIMARY KEY (id), 
    CONSTRAINT fk_forecast_fits_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_forecast_fits_dataset_id_datasets FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE, 
    CONSTRAINT fk_forecast_fits_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_forecast_fits_organization_id ON forecast_fits (organization_id);

CREATE INDEX ix_forecast_fits_dataset_id ON forecast_fits (dataset_id);

UPDATE alembic_version SET version_num='d0e1f2a3b4c5' WHERE alembic_version.version_num = 'c9d0e1f2a3b4';

-- Running upgrade d0e1f2a3b4c5 -> e1f2a3b4c5d6

CREATE TABLE scenarios (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    dataset_id UUID NOT NULL, 
    created_by_user_id UUID, 
    name VARCHAR(200) NOT NULL, 
    assumptions JSON NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_scenarios PRIMARY KEY (id), 
    CONSTRAINT fk_scenarios_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_scenarios_dataset_id_datasets FOREIGN KEY(dataset_id) REFERENCES datasets (id) ON DELETE CASCADE, 
    CONSTRAINT fk_scenarios_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_scenarios_organization_id ON scenarios (organization_id);

CREATE INDEX ix_scenarios_dataset_id ON scenarios (dataset_id);

UPDATE alembic_version SET version_num='e1f2a3b4c5d6' WHERE alembic_version.version_num = 'd0e1f2a3b4c5';

-- Running upgrade e1f2a3b4c5d6 -> f2a3b4c5d6e7

ALTER TABLE decisions ADD COLUMN assigned_to_name VARCHAR(120);

ALTER TABLE decisions ADD COLUMN assigned_to_user_id UUID;

ALTER TABLE decisions ADD COLUMN started_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE decisions ADD COLUMN completed_at TIMESTAMP WITH TIME ZONE;

ALTER TABLE decisions ADD COLUMN outcome_value FLOAT;

ALTER TABLE decisions ADD COLUMN outcome_note TEXT;

ALTER TABLE decisions ADD COLUMN revision_count INTEGER DEFAULT '0' NOT NULL;

ALTER TABLE decisions ADD CONSTRAINT fk_decisions_assigned_user FOREIGN KEY(assigned_to_user_id) REFERENCES users (id) ON DELETE SET NULL;

CREATE TABLE decision_revisions (
    id UUID NOT NULL, 
    decision_id UUID NOT NULL, 
    revision INTEGER NOT NULL, 
    before JSON NOT NULL, 
    after JSON NOT NULL, 
    note TEXT, 
    changed_by_user_id UUID, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_decision_revisions PRIMARY KEY (id), 
    CONSTRAINT fk_decision_revisions_decision_id_decisions FOREIGN KEY(decision_id) REFERENCES decisions (id) ON DELETE CASCADE, 
    CONSTRAINT fk_decision_revisions_changed_by_user_id_users FOREIGN KEY(changed_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_decision_revisions_decision_id ON decision_revisions (decision_id);

UPDATE alembic_version SET version_num='f2a3b4c5d6e7' WHERE alembic_version.version_num = 'e1f2a3b4c5d6';

-- Running upgrade f2a3b4c5d6e7 -> a1b2c3d4e5f6

CREATE TABLE notifications (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    user_id UUID, 
    email VARCHAR(320), 
    kind VARCHAR(40) NOT NULL, 
    subject VARCHAR(200) NOT NULL, 
    body TEXT NOT NULL, 
    decision_id UUID, 
    status VARCHAR(20) NOT NULL, 
    transport VARCHAR(40), 
    error TEXT, 
    sent_at TIMESTAMP WITH TIME ZONE, 
    read_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_notifications PRIMARY KEY (id), 
    CONSTRAINT fk_notifications_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_notifications_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_notifications_decision_id_decisions FOREIGN KEY(decision_id) REFERENCES decisions (id) ON DELETE CASCADE
);

CREATE INDEX ix_notifications_organization_id ON notifications (organization_id);

CREATE INDEX ix_notifications_user_id ON notifications (user_id);

CREATE INDEX ix_notifications_decision_id ON notifications (decision_id);

CREATE TABLE purchase_orders (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    decision_id UUID NOT NULL, 
    supplier_name VARCHAR(200) NOT NULL, 
    supplier_email VARCHAR(320), 
    lines JSON NOT NULL, 
    total_cost FLOAT NOT NULL, 
    note TEXT, 
    status VARCHAR(20) NOT NULL, 
    prepared_by_user_id UUID, 
    confirmed_by_user_id UUID, 
    confirmed_at TIMESTAMP WITH TIME ZONE, 
    sent_at TIMESTAMP WITH TIME ZONE, 
    transport VARCHAR(40), 
    error TEXT, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_purchase_orders PRIMARY KEY (id), 
    CONSTRAINT fk_purchase_orders_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_purchase_orders_decision_id_decisions FOREIGN KEY(decision_id) REFERENCES decisions (id) ON DELETE CASCADE, 
    CONSTRAINT fk_purchase_orders_prepared_by_user_id_users FOREIGN KEY(prepared_by_user_id) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_purchase_orders_confirmed_by_user_id_users FOREIGN KEY(confirmed_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_purchase_orders_organization_id ON purchase_orders (organization_id);

CREATE UNIQUE INDEX ix_purchase_orders_decision_id ON purchase_orders (decision_id);

UPDATE alembic_version SET version_num='a1b2c3d4e5f6' WHERE alembic_version.version_num = 'f2a3b4c5d6e7';

-- Running upgrade a1b2c3d4e5f6 -> b2c3d4e5f6a7

CREATE TABLE alert_events (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    kpi_id UUID, 
    kpi_name VARCHAR(200) NOT NULL, 
    level VARCHAR(20) NOT NULL, 
    observed_value FLOAT, 
    target FLOAT, 
    message TEXT NOT NULL, 
    state VARCHAR(20) NOT NULL, 
    acknowledged_by_user_id UUID, 
    acknowledged_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_alert_events PRIMARY KEY (id), 
    CONSTRAINT fk_alert_events_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_alert_events_kpi_id_kpi_definitions FOREIGN KEY(kpi_id) REFERENCES kpi_definitions (id) ON DELETE CASCADE, 
    CONSTRAINT fk_alert_events_acknowledged_by_user_id_users FOREIGN KEY(acknowledged_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_alert_events_organization_id ON alert_events (organization_id);

CREATE INDEX ix_alert_events_kpi_id ON alert_events (kpi_id);

UPDATE alembic_version SET version_num='b2c3d4e5f6a7' WHERE alembic_version.version_num = 'a1b2c3d4e5f6';

-- Running upgrade b2c3d4e5f6a7 -> c3d4e5f6a7b8

CREATE TABLE api_keys (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    name VARCHAR(120) NOT NULL, 
    prefix VARCHAR(16) NOT NULL, 
    key_hash VARCHAR(64) NOT NULL, 
    scope VARCHAR(10) NOT NULL, 
    created_by_user_id UUID, 
    last_used_at TIMESTAMP WITH TIME ZONE, 
    revoked_at TIMESTAMP WITH TIME ZONE, 
    expires_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_api_keys PRIMARY KEY (id), 
    CONSTRAINT fk_api_keys_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_api_keys_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_api_keys_organization_id ON api_keys (organization_id);

CREATE INDEX ix_api_keys_prefix ON api_keys (prefix);

CREATE UNIQUE INDEX ix_api_keys_key_hash ON api_keys (key_hash);

UPDATE alembic_version SET version_num='c3d4e5f6a7b8' WHERE alembic_version.version_num = 'b2c3d4e5f6a7';

-- Running upgrade c3d4e5f6a7b8 -> e7f8a9b0c1d2

CREATE TABLE webhooks (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    url VARCHAR(500) NOT NULL, 
    secret VARCHAR(80) NOT NULL, 
    events JSON NOT NULL, 
    is_active BOOLEAN NOT NULL, 
    created_by_user_id UUID, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_webhooks PRIMARY KEY (id), 
    CONSTRAINT fk_webhooks_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_webhooks_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_webhooks_organization_id ON webhooks (organization_id);

CREATE TABLE webhook_deliveries (
    id UUID NOT NULL, 
    webhook_id UUID NOT NULL, 
    event VARCHAR(60) NOT NULL, 
    payload JSON NOT NULL, 
    status_code INTEGER, 
    error TEXT, 
    delivered_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_webhook_deliveries PRIMARY KEY (id), 
    CONSTRAINT fk_webhook_deliveries_webhook_id_webhooks FOREIGN KEY(webhook_id) REFERENCES webhooks (id) ON DELETE CASCADE
);

CREATE INDEX ix_webhook_deliveries_webhook_id ON webhook_deliveries (webhook_id);

UPDATE alembic_version SET version_num='e7f8a9b0c1d2' WHERE alembic_version.version_num = 'c3d4e5f6a7b8';

-- Running upgrade e7f8a9b0c1d2 -> f8a9b0c1d2e3

CREATE TABLE report_schedules (
    id UUID NOT NULL, 
    organization_id UUID NOT NULL, 
    report_id UUID NOT NULL, 
    name VARCHAR(160) NOT NULL, 
    recipients JSON NOT NULL, 
    interval_hours INTEGER NOT NULL, 
    is_active BOOLEAN NOT NULL, 
    next_run_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    last_run_at TIMESTAMP WITH TIME ZONE, 
    last_status VARCHAR(20), 
    created_by_user_id UUID, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_report_schedules PRIMARY KEY (id), 
    CONSTRAINT fk_report_schedules_organization_id_organizations FOREIGN KEY(organization_id) REFERENCES organizations (id) ON DELETE CASCADE, 
    CONSTRAINT fk_report_schedules_report_id_reports FOREIGN KEY(report_id) REFERENCES reports (id) ON DELETE CASCADE, 
    CONSTRAINT fk_report_schedules_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX ix_report_schedules_organization_id ON report_schedules (organization_id);

CREATE INDEX ix_report_schedules_report_id ON report_schedules (report_id);

CREATE INDEX ix_report_schedules_next_run_at ON report_schedules (next_run_at);

CREATE TABLE report_deliveries (
    id UUID NOT NULL, 
    schedule_id UUID NOT NULL, 
    recipients JSON NOT NULL, 
    status VARCHAR(20) NOT NULL, 
    transport VARCHAR(40), 
    error TEXT, 
    ran_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    detail JSON NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    CONSTRAINT pk_report_deliveries PRIMARY KEY (id), 
    CONSTRAINT fk_report_deliveries_schedule_id_report_schedules FOREIGN KEY(schedule_id) REFERENCES report_schedules (id) ON DELETE CASCADE
);

CREATE INDEX ix_report_deliveries_schedule_id ON report_deliveries (schedule_id);

UPDATE alembic_version SET version_num='f8a9b0c1d2e3' WHERE alembic_version.version_num = 'e7f8a9b0c1d2';

COMMIT;

