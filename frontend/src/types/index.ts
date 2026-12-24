export interface User {
  id: string;
  email: string;
  username: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface Project {
  id: string;
  owner_id: string;
  name: string;
  description: string;
  repo_name: string;
  default_test_target: string;
  language: string;
  is_seed: boolean;
  created_at: string;
  updated_at: string;
}

export interface BugTask {
  id: string;
  project_id: string;
  bug_key: string;
  category: string;
  title: string;
  description: string;
  difficulty: string;
  target_test: string;
  expected_behavior: string;
  is_seed: boolean;
}

export interface RepoFile {
  path: string;
  name: string;
  size_bytes: number;
  is_protected_test: boolean;
}

export interface AgentRun {
  id: string;
  project_id: string;
  bug_task_id: string | null;
  task_description: string;
  target_test: string;
  status: string;
  provider_mode: string;
  model_name: string;
  reviewer_enabled: boolean;
  patch_attempts_count: number;
  reviewer_rejections_count: number;
  reverts_count: number;
  max_attempts: number;
  changed_files: string[];
  diff_lines_added: number;
  diff_lines_deleted: number;
  final_diff: string;
  final_diagnosis: string;
  tokens_used: number;
  estimated_cost_usd: number;
  duration_seconds: number;
  trace_file_path: string;
  is_seed: boolean;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface PatchAttempt {
  id: string;
  attempt_number: number;
  proposal_index: number;
  hypothesis: string;
  unified_diff: string;
  changed_files: string[];
  lines_added: number;
  lines_deleted: number;
  reviewer_decision: string;
  reviewer_reason: string;
  reviewer_risk_level: string;
  reviewer_suggestions: string;
  applied: boolean;
  accepted: boolean;
  reverted: boolean;
  status: string;
  error_detail: string;
  created_at: string;
}

export interface AgentTrace {
  id: string;
  agent_run_id: string;
  sequence_number: number;
  agent_state: string;
  event_type: string;
  tool_name: string;
  tool_args: Record<string, unknown>;
  tool_output: string;
  patch_attempt_number: number;
  reviewer_decision: string;
  rollback_status: string;
  status: string;
  duration_ms: number;
  created_at: string;
}

export interface TestExecution {
  id: string;
  agent_run_id: string | null;
  project_id: string;
  sandbox_execution_id: string | null;
  phase: string;
  target: string;
  exit_code: number;
  passed: boolean;
  output_tail: string;
  duration_seconds: number;
  created_at: string;
}

export interface SandboxExecution {
  id: string;
  agent_run_id: string | null;
  project_id: string;
  container_image: string;
  network_mode: string;
  cpu_limit: number;
  memory_limit: string;
  pids_limit: number;
  timeout_seconds: number;
  read_only_root: boolean;
  non_root_user: string;
  command: string;
  exit_code: number | null;
  timed_out: boolean;
  oom_killed: boolean;
  status: string;
  stdout_tail: string;
  stderr_tail: string;
  duration_seconds: number;
  created_at: string;
}

export interface BenchmarkRun {
  id: string;
  batch_id: string;
  bug_task_id: string;
  agent_run_id: string | null;
  bug_category: string;
  run_number: number;
  reviewer_enabled: boolean;
  provider_mode: string;
  resolved: boolean;
  patch_attempts: number;
  reviewer_rejections: number;
  reverted_patches: number;
  changed_files: string[];
  changed_lines: number;
  test_duration_seconds: number;
  total_duration_seconds: number;
  tokens_used: number;
  estimated_cost_usd: number;
  failure_diagnosis: string;
  created_at: string;
}

export interface BenchmarkPerBug {
  bug_category: string;
  runs: number;
  resolved: number;
  resolve_rate_pct: number;
  mean_edits: number;
  mean_diff_size: number;
  mean_reverts: number;
  mean_reviewer_rejections: number;
  mean_cost_usd: number;
  mean_execution_time_seconds: number;
  mean_test_time_seconds: number;
  provider_mode: string;
}

export interface BenchmarkSummary {
  batch_id: string | null;
  total_runs: number;
  successful_runs: number;
  failed_runs: number;
  resolve_rate_pct: number;
  mean_edits: number;
  mean_diff_size: number;
  mean_cost_usd: number;
  mean_execution_time_seconds: number;
  total_reviewer_rejections: number;
  total_reverted_patches: number;
  per_bug: BenchmarkPerBug[];
  failed_cases: {
    bug_category: string;
    run_number: number;
    reviewer_enabled: boolean;
    patch_attempts: number;
    reverted_patches: number;
    reviewer_rejections: number;
    failure_diagnosis: string;
  }[];
  ablation?: {
    with_reviewer: BenchmarkSummary | null;
    without_reviewer: BenchmarkSummary | null;
  };
}
