# Database design

19 tables, defined once in SQLAlchemy models and created by nine Alembic migrations. SQLite locally and on the current host; PostgreSQL is supported by the same migrations.

## Tables

### `audit_logs`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| organization_id | CHAR(32) | yes |  |
| actor_user_id | CHAR(32) | yes |  |
| actor_type | VARCHAR(20) | no |  |
| action | VARCHAR(80) | no |  |
| entity_type | VARCHAR(60) | no |  |
| entity_id | VARCHAR(64) | yes |  |
| payload | JSON | yes |  |
| ip_address | VARCHAR(45) | yes |  |
| user_agent | VARCHAR(255) | yes |  |
| created_at | DATETIME | no |  |
| id | CHAR(32) | no | PK |

Foreign keys: `actor_user_id` → `users.id`, `organization_id` → `organizations.id`

### `branches`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| organization_id | CHAR(32) | no |  |
| name | VARCHAR(200) | no |  |
| code | VARCHAR(40) | no |  |
| is_active | BOOLEAN | no |  |
| id | CHAR(32) | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Foreign keys: `organization_id` → `organizations.id`

### `dataset_columns`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| dataset_id | CHAR(32) | no |  |
| position | INTEGER | no |  |
| name | VARCHAR(200) | no |  |
| detected_type | VARCHAR(20) | no |  |
| type_source | VARCHAR(10) | no |  |
| null_count | INTEGER | no |  |
| distinct_count | INTEGER | no |  |
| sample_values | JSON | yes |  |
| id | CHAR(32) | no | PK |

Foreign keys: `dataset_id` → `datasets.id`

### `dataset_rows`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| dataset_id | CHAR(32) | no |  |
| row_number | INTEGER | no |  |
| values | JSON | no |  |
| id | CHAR(32) | no | PK |

Foreign keys: `dataset_id` → `datasets.id`

### `datasets`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| organization_id | CHAR(32) | no |  |
| created_by_user_id | CHAR(32) | yes |  |
| name | VARCHAR(200) | no |  |
| source_filename | VARCHAR(255) | no |  |
| mime_type | VARCHAR(120) | no |  |
| byte_size | INTEGER | no |  |
| sheet_name | VARCHAR(120) | yes |  |
| row_count | INTEGER | no |  |
| column_count | INTEGER | no |  |
| status | VARCHAR(20) | no |  |
| content_hash | VARCHAR(64) | yes |  |
| column_roles | JSON | yes |  |
| id | CHAR(32) | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Foreign keys: `created_by_user_id` → `users.id`, `organization_id` → `organizations.id`

### `decisions`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| organization_id | CHAR(32) | no |  |
| dataset_id | CHAR(32) | yes |  |
| kind | VARCHAR(40) | no |  |
| title | VARCHAR(200) | no |  |
| summary | TEXT | no |  |
| payload | JSON | no |  |
| status | VARCHAR(20) | no |  |
| proposed_by_user_id | CHAR(32) | yes |  |
| decided_by_user_id | CHAR(32) | yes |  |
| decided_at | DATETIME | yes |  |
| decision_note | TEXT | yes |  |
| id | CHAR(32) | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Foreign keys: `dataset_id` → `datasets.id`, `decided_by_user_id` → `users.id`, `organization_id` → `organizations.id`, `proposed_by_user_id` → `users.id`

### `departments`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| organization_id | CHAR(32) | no |  |
| branch_id | CHAR(32) | yes |  |
| name | VARCHAR(200) | no |  |
| code | VARCHAR(40) | no |  |
| id | CHAR(32) | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Foreign keys: `branch_id` → `branches.id`, `organization_id` → `organizations.id`

### `import_issues`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| import_run_id | CHAR(32) | no |  |
| row_number | INTEGER | yes |  |
| column_name | VARCHAR(200) | yes |  |
| issue_type | VARCHAR(40) | no |  |
| code | VARCHAR(40) | yes |  |
| params | JSON | yes |  |
| message | TEXT | no |  |
| id | CHAR(32) | no | PK |

Foreign keys: `import_run_id` → `import_runs.id`

### `import_runs`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| organization_id | CHAR(32) | no |  |
| dataset_id | CHAR(32) | no |  |
| created_by_user_id | CHAR(32) | yes |  |
| status | VARCHAR(20) | no |  |
| rows_total | INTEGER | no |  |
| rows_accepted | INTEGER | no |  |
| rows_rejected | INTEGER | no |  |
| quality_score | FLOAT | no |  |
| report | JSON | yes |  |
| created_at | DATETIME | no |  |
| id | CHAR(32) | no | PK |

Foreign keys: `created_by_user_id` → `users.id`, `dataset_id` → `datasets.id`, `organization_id` → `organizations.id`

### `invitations`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| organization_id | CHAR(32) | no |  |
| email | VARCHAR(320) | no |  |
| role_id | CHAR(32) | no |  |
| token_hash | VARCHAR(128) | no |  |
| invited_by_user_id | CHAR(32) | yes |  |
| expires_at | DATETIME | no |  |
| accepted_at | DATETIME | yes |  |
| id | CHAR(32) | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Foreign keys: `invited_by_user_id` → `users.id`, `organization_id` → `organizations.id`, `role_id` → `roles.id`

### `memberships`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| organization_id | CHAR(32) | no |  |
| user_id | CHAR(32) | no |  |
| role_id | CHAR(32) | no |  |
| status | VARCHAR(20) | no |  |
| id | CHAR(32) | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Foreign keys: `organization_id` → `organizations.id`, `role_id` → `roles.id`, `user_id` → `users.id`

### `organizations`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| name | VARCHAR(200) | no |  |
| slug | VARCHAR(80) | no |  |
| status | VARCHAR(20) | no |  |
| id | CHAR(32) | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

### `permissions`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| code | VARCHAR(80) | no |  |
| module | VARCHAR(40) | no |  |
| description | VARCHAR(300) | no |  |
| id | CHAR(32) | no | PK |

### `reports`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| organization_id | CHAR(32) | no |  |
| dataset_id | CHAR(32) | no |  |
| created_by_user_id | CHAR(32) | yes |  |
| name | VARCHAR(160) | no |  |
| period_start | VARCHAR(10) | yes |  |
| period_end | VARCHAR(10) | yes |  |
| payload | JSON | no |  |
| created_at | DATETIME | no |  |
| id | CHAR(32) | no | PK |

Foreign keys: `created_by_user_id` → `users.id`, `dataset_id` → `datasets.id`, `organization_id` → `organizations.id`

### `role_permissions`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| role_id | CHAR(32) | no | PK |
| permission_id | CHAR(32) | no | PK |

Foreign keys: `permission_id` → `permissions.id`, `role_id` → `roles.id`

### `roles`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| organization_id | CHAR(32) | yes |  |
| slug | VARCHAR(60) | no |  |
| name | VARCHAR(120) | no |  |
| description | VARCHAR(400) | yes |  |
| is_system | BOOLEAN | no |  |
| id | CHAR(32) | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

Foreign keys: `organization_id` → `organizations.id`

### `saved_views`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| organization_id | CHAR(32) | no |  |
| dataset_id | CHAR(32) | no |  |
| created_by_user_id | CHAR(32) | yes |  |
| name | VARCHAR(120) | no |  |
| period_start | VARCHAR(10) | yes |  |
| period_end | VARCHAR(10) | yes |  |
| compare | VARCHAR(10) | no |  |
| created_at | DATETIME | no |  |
| id | CHAR(32) | no | PK |

Foreign keys: `created_by_user_id` → `users.id`, `dataset_id` → `datasets.id`, `organization_id` → `organizations.id`

### `sessions`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| user_id | CHAR(32) | no |  |
| token_hash | VARCHAR(128) | no |  |
| created_at | DATETIME | no |  |
| expires_at | DATETIME | no |  |
| revoked_at | DATETIME | yes |  |
| ip_address | VARCHAR(45) | yes |  |
| user_agent | VARCHAR(255) | yes |  |
| id | CHAR(32) | no | PK |

Foreign keys: `user_id` → `users.id`

### `users`

| Column | Type | Null | Key |
| --- | --- | --- | --- |
| email | VARCHAR(320) | no |  |
| full_name | VARCHAR(200) | no |  |
| password_hash | VARCHAR(255) | no |  |
| is_active | BOOLEAN | no |  |
| is_superadmin | BOOLEAN | no |  |
| last_login_at | DATETIME | yes |  |
| id | CHAR(32) | no | PK |
| created_at | DATETIME | no |  |
| updated_at | DATETIME | no |  |

