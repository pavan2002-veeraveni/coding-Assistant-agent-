# Requirements Analysis

## Source

Derived from the **Topic 9 — Coding Assistant Agent in Code** hands-on assessment and master system specification.

## Functional Requirements

### FR-1: Repository Tools (Assessment Task 1 — 20 marks)
- Provide `grep_repo(pattern, glob="**/*.py", max_hits=40)`.
- Provide `read_span(path, start=1, end=120)`.
- Provide `apply_patch(diff)` accepting unified diffs.
- Provide `run_tests(target="")` running pytest with timeout.
- Provide `revert_patch()` rolling back only uncommitted changes for the current attempt.
- Central path validation rejecting directory traversal (`..`), absolute paths outside root, symlink escapes, unsafe globs, and oversized files/outputs.
- Protect test files (`tests/**`, `test_*.py`, `*_test.py`, `conftest.py`) from agent modification.
- Record denied path-escape attempts in the structured audit trace.

### FR-2: Edit-Verify & Rollback Loop (Assessment Task 2 — 25 marks)
- Reproduce failing test before proposing any patch.
- Enforce minimal unified-diff patches (reject unrelated mass edits or test modifications).
- Validate patch paths & protected files before and after application.
- Require `run_tests` exit code `0` and workspace integrity check to accept a patch.
- Automatically revert on any verification failure or patch conflict before trying the next hypothesis.
- Hard limit of **6 applied patch attempts** per bug.
- Reviewer rejections are logged separately and do **not** consume an applied patch attempt (guarded by a separate rejection cap to prevent infinite loops).
- Use disposable workspace snapshots / isolated git worktrees; never run destructive git resets on a user's unrelated edits.

### FR-3: Sandboxed Execution (Assessment Task 3 — 15 marks)
- Execute untrusted generated code and pytest inside Docker with:
  - `--network none`
  - Non-root user (`sandboxuser`)
  - CPU limit (`1.0` core), Memory limit (`1g`), PID limit (`128`)
  - Timeout (`180s`)
  - `--cap-drop ALL`, `--security-opt no-new-privileges:true`
  - `--read-only` root filesystem with size-limited `tmpfs` `/tmp`
  - No Docker socket mounted, no host env/credentials passed
  - Read-only original repository mount; writable disposable workspace copy only.
- Clean up disposable workspaces and containers after every run.
- Document restriction → threat prevented mapping.

### FR-4: Seeded Bug Benchmark (Assessment Task 4 — 40 marks)
- Five distinct bug classes:
  1. `off_by_one` (Low difficulty)
  2. `wrong_branch_condition` (Medium difficulty)
  3. `missing_null_check` (Medium difficulty)
  4. `incorrect_rounding` (High difficulty)
  5. `broken_import` (Low difficulty)
- 3 executions per bug = **15 total runs**.
- Known-good reference fixes stored strictly outside the agent workspace.
- Metrics computed from real execution records:
  - `Resolve Rate = Successful Runs / Total Runs × 100`
  - `Mean Edits = Total Applied Patch Attempts / Total Runs`
  - `Mean Diff Size = Total Changed Lines / Total Runs`
  - `Mean Cost = Total Actual Run Cost / Total Runs`
  - `Mean Execution Time = Total Run Duration / Total Runs`
- Include genuine failure analysis for at least one failed run.

### FR-5: Reviewer Agent (Stretch Task — Bonus 5 marks)
- Independent review of every proposed unified diff before patch application and test execution.
- Checks defect relevance, minimality, unrelated files, test tampering, security-sensitive paths, obvious regressions.
- Outputs `APPROVED` or `REJECTED`, explanation, risk level (`LOW`/`MEDIUM`/`HIGH`), and suggested improvements.
- Never modifies source files.
- Support reviewer-enabled vs reviewer-disabled benchmark comparison to quantify wasted test cycles saved.

### FR-6: Persistence, API & Real-Time UI
- PostgreSQL database with 10 normalized tables and Alembic migrations.
- FastAPI REST + WebSocket APIs with JWT authentication and per-user project authorization.
- 12 responsive React/TypeScript screens covering auth, dashboard, projects, repo explorer, coding assistant, live execution, diff viewer, test results, benchmarks, traces, sandbox monitor, and settings.
- Structured JSON traces under `traces/` (at least 3 real execution traces).

## Non-Functional Requirements

- **Security**: Least privilege, bcrypt password hashing, JWT auth, no hardcoded secrets, strict input validation via Pydantic, path confinement.
- **Reliability**: Graceful handling of Docker unavailability, invalid diffs, timeouts, OOM kills, bad regexes, DB disconnects, LLM errors. Never report success when verification infrastructure is unavailable.
- **Auditability**: Every tool call, denial, reviewer decision, patch, test run, rollback, and final diagnosis persisted with timestamps.
- **Honesty**: Clear distinction between live LLM provider runs (`openai`, `gemini`, `anthropic`) and the local diagnostic engine (`local_heuristic`), with real exit codes, real costs, and no fabricated results.
