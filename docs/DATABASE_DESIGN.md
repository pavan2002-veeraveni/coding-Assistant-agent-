# Database Design

## Engine

- **PostgreSQL 16** via SQLAlchemy 2.0 ORM and Alembic migrations.
- **Primary Keys**: UUID v4 across all tables.
- **Timestamps**: UTC timezone-aware `created_at` (and `updated_at` where mutable).
- **Secrets Policy**: Passwords hashed with `bcrypt`. No API keys or credentials stored in plaintext.
- **Storage Policy**: Repository file contents are never duplicated in PostgreSQL; only paths, diffs, outputs (bounded), and metadata are stored.

## Entity Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ PROJECTS : owns
    PROJECTS ||--o{ AGENT_RUNS : contains
    PROJECTS ||--o{ BUG_TASKS : contains
    AGENT_RUNS ||--o{ PATCH_ATTEMPTS : generates
    AGENT_RUNS ||--o{ TEST_EXECUTIONS : verifies
    AGENT_RUNS ||--o{ AGENT_TRACES : records
    AGENT_RUNS ||--o{ SANDBOX_EXECUTIONS : uses
    BUG_TASKS ||--o{ BENCHMARK_RUNS : evaluated_by
    BENCHMARK_RUNS ||--|| BENCHMARK_METRICS : measures
```

## Tables (10)

1. **`users`**: `id` (UUID PK), `email` (unique indexed), `username` (unique indexed), `hashed_password`, `role` (`admin`|`developer`), `is_active`, `created_at`, `updated_at`.
2. **`projects`**: `id` (UUID PK), `owner_id` (FK → `users.id`), `name`, `description`, `repo_name` (logical identifier inside allowed root — never exposing arbitrary host paths), `default_test_target`, `language`, `is_seed`, `created_at`, `updated_at`. Unique `(owner_id, name)`.
3. **`bug_tasks`**: `id` (UUID PK), `project_id` (FK → `projects.id`), `bug_key` (unique per project), `category` (`off_by_one`|`wrong_branch_condition`|`missing_null_check`|`incorrect_rounding`|`broken_import`|`custom`), `title`, `description`, `difficulty` (`Low`|`Medium`|`High`), `target_test`, `bug_patch_path`, `expected_behavior`, `is_seed`, `created_at`, `updated_at`.
4. **`agent_runs`**: `id` (UUID PK), `project_id` (FK → `projects.id`), `bug_task_id` (nullable FK → `bug_tasks.id`), `triggered_by_id` (nullable FK → `users.id`), `task_description`, `target_test`, `status` (`pending`|`running`|`resolved`|`failed`|`cancelled`|`error`), `provider_mode`, `model_name`, `reviewer_enabled`, `patch_attempts_count`, `reviewer_rejections_count`, `reverts_count`, `max_attempts`, `changed_files` (JSON), `diff_lines_added`, `diff_lines_deleted`, `final_diff`, `final_diagnosis`, `tokens_used`, `estimated_cost_usd`, `duration_seconds`, `trace_file_path`, `is_seed`, `started_at`, `completed_at`, `created_at`, `updated_at`.
5. **`patch_attempts`**: `id` (UUID PK), `agent_run_id` (FK → `agent_runs.id`), `attempt_number` (0 if reviewer-rejected before apply, 1..6 for applied), `proposal_index`, `hypothesis`, `unified_diff`, `changed_files` (JSON), `lines_added`, `lines_deleted`, `reviewer_decision` (`APPROVED`|`REJECTED`|`SKIPPED`), `reviewer_reason`, `reviewer_risk_level`, `reviewer_suggestions`, `applied`, `accepted`, `reverted`, `status` (`proposed`|`reviewer_rejected`|`validation_failed`|`applied`|`accepted`|`reverted`|`apply_failed`), `error_detail`, `created_at`, `updated_at`.
6. **`test_executions`**: `id` (UUID PK), `agent_run_id` (nullable FK → `agent_runs.id`), `project_id` (FK → `projects.id`), `patch_attempt_id` (nullable FK → `patch_attempts.id`), `phase` (`baseline`|`verify`|`manual`), `target`, `exit_code`, `passed`, `output_tail`, `duration_seconds`, `sandbox_execution_id` (nullable FK → `sandbox_executions.id`), `created_at`.
7. **`agent_traces`**: `id` (UUID PK), `agent_run_id` (FK → `agent_runs.id`), `sequence_number`, `agent_state`, `event_type`, `tool_name`, `tool_args` (JSON), `tool_output` (JSON/text bounded), `patch_attempt_number`, `reviewer_decision`, `rollback_status`, `status` (`ok`|`denied`|`error`|`info`), `duration_ms`, `created_at`.
8. **`sandbox_executions`**: `id` (UUID PK), `agent_run_id` (nullable FK → `agent_runs.id`), `project_id` (FK → `projects.id`), `container_image`, `network_mode`, `cpu_limit`, `memory_limit`, `pids_limit`, `timeout_seconds`, `read_only_root`, `non_root_user`, `command`, `exit_code`, `timed_out`, `oom_killed`, `status` (`completed`|`timeout`|`failed`|`unavailable`|`cleanup_done`), `stdout_tail`, `stderr_tail`, `duration_seconds`, `created_at`.
9. **`benchmark_runs`**: `id` (UUID PK), `batch_id` (UUID indexed), `bug_task_id` (FK → `bug_tasks.id`), `agent_run_id` (nullable FK → `agent_runs.id`), `bug_category`, `run_number` (1..3), `reviewer_enabled`, `provider_mode`, `resolved`, `patch_attempts`, `reviewer_rejections`, `reverted_patches`, `changed_files` (JSON), `changed_lines`, `test_duration_seconds`, `total_duration_seconds`, `tokens_used`, `estimated_cost_usd`, `failure_diagnosis`, `is_seed`, `created_at`. Unique `(batch_id, bug_category, run_number, reviewer_enabled)`.
10. **`benchmark_metrics`**: `id` (UUID PK), `benchmark_run_id` (unique FK → `benchmark_runs.id`), `batch_id` (UUID indexed), `resolve_score` (0.0/1.0), `edits_count`, `diff_size`, `wasted_test_cycles_avoided`, `cost_usd`, `execution_time_seconds`, `test_time_seconds`, `created_at`.

## Indexes

- `users.email`, `users.username` (unique B-tree)
- `agent_runs(project_id, status, created_at)`
- `agent_traces(agent_run_id, sequence_number)`
- `patch_attempts(agent_run_id, proposal_index)`
- `test_executions(agent_run_id, created_at)`
- `benchmark_runs(batch_id, bug_category)`
- `sandbox_executions(agent_run_id, created_at)`
