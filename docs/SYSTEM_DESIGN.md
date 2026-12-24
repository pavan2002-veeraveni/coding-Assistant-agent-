# System Design

## Design Principles

1. **Containment before capability**: Untrusted code never executes on the host outside Docker; agent file access is mediated exclusively by `PathValidator`.
2. **Verification as the sole acceptance gate**: No patch is accepted without exit code `0`, intact protected test files, and clean integrity checks.
3. **Disposable state per run**: Each agent execution operates on a fresh isolated workspace copy (`git` initialized snapshot), leaving the canonical `workspace/sample-python-repository/` untouched.
4. **Provider-agnostic orchestration**: A single `LLMProvider` interface supports OpenAI-compatible APIs, Google Gemini, Anthropic Claude, and a clearly labeled deterministic `local_heuristic` fallback for offline verification when no external API key is configured.
5. **Observability by default**: Every action emits a structured event persisted simultaneously to PostgreSQL (`agent_traces`), JSON trace files (`traces/`), and live WebSocket subscribers.

## Core Subsystems

### 1. Repository Tooling (`backend/app/repository/`)
- `path_validator.py`: Canonicalizes workspace root and target paths using `Path.resolve()`. Checks `is_relative_to(root)`, blocks symlinks pointing outside root, validates glob patterns, blocks protected test paths on write, blocks hidden/sensitive paths (`.env`, `.git`, `expected_results`), enforces file-size (`1 MB`) and output-size (`64 KB`) caps.
- `repo_tools.py`: Implements `grep_repo`, `read_span`, `apply_patch`, `run_tests`, `revert_patch`, returning structured `ToolResult` objects (`tool_name`, `status`, `inputs`, `result`, `error`, `duration_ms`).
- `patch_manager.py`: Parses unified diffs, counts added/deleted lines and touched files, checks protected files and diff size ceilings, validates with `git apply --check --unidiff-zero`.
- `git_manager.py`: Creates isolated workspace copies, records baseline commit hash, snapshots pre-patch state, computes `git diff --stat`, checks test-file integrity, and executes targeted rollbacks via `git checkout -- <files>` + removing newly created untracked files belonging only to the attempt.

### 2. Docker Sandbox (`backend/app/sandbox/` & `sandbox/`)
- `sandbox/Dockerfile`: Minimal `python:3.11-slim` image with `pytest` pinned, non-root `sandboxuser` (UID 10001), clean workdir `/work`.
- `sandbox/security_policy.py`: Single source of truth for resource limits, security options, and restriction→threat documentation.
- `sandbox_config.py`: Pydantic/dataclass config (`cpu_limit=1.0`, `memory_limit="1g"`, `pids_limit=128`, `timeout_seconds=180`, `network_mode="none"`, `read_only=True`).
- `docker_manager.py`: Invokes `docker run` using argument lists (no `shell=True`), mounts the disposable workspace read-only into `/input:ro` or copies into a writable tmpfs/disposable volume inside the container so even host mounts stay read-only! Uses `--network none`, `--cap-drop ALL`, `--security-opt no-new-privileges:true`, `--user 10001:10001`, `--read-only`, `--tmpfs /tmp:rw,noexec,nosuid,size=64m`, `--tmpfs /work:rw,size=128m`. Copies only test artifacts/logs back; never passes host env vars or Docker socket.

> **Read-only host mount + writable container workspace**: By mounting the disposable snapshot at `/repo:ro` and executing inside `/tmp_work` (a size-limited tmpfs inside the container populated by `cp -a /repo/. /tmp_work/`), *generated Python code literally cannot write back to ANY host directory*, not even the disposable snapshot!

### 3. Verification & Rollback Engine (`backend/app/verification/`)
- `test_runner.py`: Dispatches pytest via `DockerSandboxManager` (never directly on host unless explicitly running unit tests of the framework itself; if Docker is unavailable, returns an explicit `SANDBOX_UNAVAILABLE` failure — never silently fakes a pass).
- `verification_engine.py`: Evaluates all 5 acceptance criteria: (1) patch applied, (2) protected test files unchanged, (3) tests executed inside sandbox, (4) exit code == 0, (5) workspace integrity verified.
- `rollback_manager.py`: Restores workspace snapshot to the pre-patch checkpoint on failure and records a structured rollback event.

### 4. Agent Runtime & Reviewer (`backend/app/agents/`)
- `prompts.py`: System instructions enforcing reproduce-first, minimal patches, no test edits, revert-before-retry, and max 6 attempts.
- `reviewer_agent.py`: Independent diff reviewer evaluating scope, minimality, test-file protection, security sensitivity, and regression risk before patch application.
- `coder_agent.py`: Controlled Reason → Act → Observe loop with `max_patch_attempts=6`, `max_reviewer_rejections=6`, `max_steps=24`, and `time_budget_seconds=300`.
- `orchestrator.py`: Connects DB persistence, trace file writer, WebSocket broadcaster, workspace isolation, `CoderAgent`, `ReviewerAgent`, `VerificationEngine`, and `RollbackManager`.

### 5. Benchmark Engine (`backend/app/benchmark/` & `benchmarks/`)
- `bug_seeder.py`: Reads clean baseline repo + seeded bug patch from `benchmarks/seeded_bugs/`, applies the bug to a fresh isolated workspace, commits it as the buggy baseline so `git diff` only reflects agent edits.
- `benchmark_runner.py`: Runs 5 bugs × 3 runs = 15 real executions, plus optional reviewer ablation (with vs without reviewer).
- `metrics.py`: Computes exact aggregate and per-bug statistics.

## Error Handling Strategy

All errors surface with typed error codes (`PATH_ESCAPE_DENIED`, `PROTECTED_FILE_MODIFIED`, `PATCH_INVALID`, `PATCH_CONFLICT`, `REVIEWER_REJECTED`, `SANDBOX_UNAVAILABLE`, `SANDBOX_TIMEOUT`, `SANDBOX_OOM`, `LLM_ERROR`, `RATE_LIMITED`, `ATTEMPT_LIMIT_EXCEEDED`, `ROLLBACK_FAILED`, `DB_ERROR`). Exceptions are logged with context and never swallowed.
