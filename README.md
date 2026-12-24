# Topic 9 — Agentic Coding Assistant in Code

A complete, repository-aware autonomous coding assistant platform built for the **Topic 9 — Coding Assistant Agent in Code** hands-on assessment. It reads a real Python repository, reproduces failing tests inside a hardened Docker sandbox, proposes minimal unified-diff patches gated by an independent Reviewer Agent, enforces a hard six-attempt cap with targeted rollback on failure, persists structured traces and metrics in PostgreSQL 16, and streams live executions to a 12-screen React + TypeScript dashboard.

---

## 1. Project Introduction

Modern code-generation chatbots produce plausible code without verifying whether it compiles, passes tests, or breaks unrelated modules. This platform treats **verification, containment, and knowing when to stop** as first-class systems engineering problems.

## 2. Problem Statement

Given a Python repository with a failing `pytest` suite, an autonomous coding agent must locate the root cause without unrestricted filesystem access, never alter tests to fake green builds, execute untrusted generated code solely inside an isolated sandbox, revert failed hypotheses cleanly, stop after six patch attempts, and report honest benchmark metrics across five distinct defect classes.

## 3. Features

- **Path-Scoped Repository Tools** (`grep_repo`, `read_span`, `apply_patch`, `run_tests`, `revert_patch`) with symlink, traversal, glob, size, and protected-test-file enforcement.
- **Edit–Verify–Rollback Engine** requiring baseline reproduction, pre-/post-patch SHA-256 test integrity, Docker exit code `0`, and targeted per-attempt rollbacks.
- **Hardened Docker Sandbox** (`--network none`, `--read-only`, UID `10001`, 1 CPU, 1 GB RAM, 128 PIDs, 180s timeout, read-only host mount `/repo:ro` copied to ephemeral tmpfs `/work`).
- **Independent Reviewer Agent (Bonus)** that audits every unified diff before patch application and Docker execution; rejections do not consume applied attempts.
- **Configurable Provider Layer** supporting OpenAI-compatible APIs, Google Gemini, Anthropic Claude, and a clearly labeled offline `local_heuristic` diagnostic engine.
- **5-Bug × 3-Run Benchmark Suite** (15 real Docker-sandboxed executions + reviewer-disabled ablation) persisted in PostgreSQL 16.
- **12-Screen React Frontend** with Monaco Editor, Recharts analytics, TanStack Query, WebSocket live monitoring, JWT auth, and responsive dark-mode UI.
- **Structured JSON Audit Traces** persisted under `traces/` and in `agent_traces`.

## 4. Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React 18, Vite 6, TypeScript 5.8, Tailwind CSS 3.4, Monaco Editor, Recharts, React Router 6, TanStack Query 5, Lucide Icons |
| Backend | Python 3.13 / 3.11, FastAPI 0.115.12, Uvicorn, Pydantic v2, SQLAlchemy 2.0.40, Alembic 1.15.2, bcrypt, python-jose (JWT), WebSockets |
| Database | PostgreSQL 16 (`postgres:16-alpine`) |
| Sandbox | Docker (`python:3.11-slim`, pinned `pytest==8.3.5`, non-root `sandboxuser` UID 10001) |
| Testing | pytest 8.3.5, pytest-asyncio 0.26.0, FastAPI TestClient |

Exact dependency versions are pinned in [backend/requirements.txt](backend/requirements.txt), [frontend/package.json](frontend/package.json), and `frontend/package-lock.json`.

## 5. Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md), and [docs/DATABASE_DESIGN.md](docs/DATABASE_DESIGN.md) for Mermaid diagrams of the layered architecture, 10-table ER schema, and edit–verify–rollback flow.

## 6. Folder Structure

```text
coding Assistant agent/
├── backend/
│   ├── app/
│   │   ├── api/            # auth, projects, repositories, agents, executions, benchmarks, traces
│   │   ├── agents/         # coder_agent, reviewer_agent, llm_provider, orchestrator, prompts
│   │   ├── benchmark/      # bug_seeder, benchmark_runner, metrics
│   │   ├── core/           # config, security, database
│   │   ├── models/         # 10 normalized SQLAlchemy ORM entities
│   │   ├── repository/     # path_validator, repo_tools, patch_manager, git_manager
│   │   ├── sandbox/        # docker_manager, sandbox_config, execution_policy
│   │   ├── schemas/        # Pydantic v2 API schemas
│   │   ├── services/       # Project, Repository, Agent, Patch, Verification, Rollback, Sandbox, Benchmark, Trace
│   │   ├── tests/          # Unit + live PostgreSQL API integration tests
│   │   ├── verification/   # test_runner, verification_engine, rollback_manager
│   │   └── main.py
│   ├── migrations/         # Alembic env & initial_schema revision
│   ├── requirements.txt    # Exact pinned versions
│   ├── seed.py             # Seeds admin user, project, and 5 bug task definitions
│   ├── run_benchmark_and_traces.py
│   └── Dockerfile
├── frontend/               # React + Vite + TS + Tailwind (12 screens)
├── workspace/
│   └── sample-python-repository/  # Clean git-tracked billing repo + pytest suite
├── benchmarks/
│   ├── seeded_bugs/        # 5 unified-diff bug patches
│   ├── expected_results/   # Reference fixes (strictly outside agent workspace)
│   └── benchmark_config.json
├── sandbox/                # Dockerfile, sandbox.sh, security_policy.py
├── traces/                 # Real JSON execution & security-denial traces
├── docs/                   # Analysis, design, security, and benchmark reports
├── docker-compose.yml
├── .env.example
└── README.md
```

## 7. Database Setup

PostgreSQL 16 runs on host port **5439** (to avoid colliding with local Windows PostgreSQL services on 5432/5433) via Docker Compose:

```powershell
docker compose up -d db
```

Tables (10): `users`, `projects`, `bug_tasks`, `agent_runs`, `patch_attempts`, `test_executions`, `agent_traces`, `sandbox_executions`, `benchmark_runs`, `benchmark_metrics`.

## 8. Environment Configuration

Copy `.env.example` to `.env` (never commit `.env`):

```powershell
Copy-Item .env.example .env
```

Key variables:
- `DATABASE_URL`: `postgresql+psycopg://agentic:agentic_dev_pass@localhost:5439/coding_assistant`
- `LLM_PROVIDER`: `local_heuristic` (default offline engine, zero cost) or `openai`, `gemini`, `anthropic`
- `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY`: optional live LLM credentials
- `AGENT_MAX_PATCH_ATTEMPTS`: `6`
- `SANDBOX_IMAGE`: `coding-agent-sandbox:latest`
- `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD`: demo login credentials (`admin@topic9.local` / `ChangeMe123!`)

## 9. Installation & 10. Docker Setup

Build the hardened sandbox image:

```powershell
docker build -t coding-agent-sandbox:latest sandbox
docker compose up -d db
```

Create the backend virtual environment and install pinned packages:

```powershell
python -m venv backend/.venv
backend\.venv\Scripts\pip.exe install -r backend/requirements.txt
```

Install frontend packages:

```powershell
Set-Location frontend
npm install
```

Apply Alembic migrations and seed baseline metadata:

```powershell
Set-Location backend
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe seed.py
```

## 11. Backend Startup

```powershell
Set-Location backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 0.0.0.0 --port 8000
```

Interactive OpenAPI docs: `http://localhost:8000/docs`

## 12. Frontend Startup

```powershell
Set-Location frontend
npm run dev
```

Open `http://localhost:5173` and sign in with the seeded admin account from `.env`.

## 13. Agent Execution

Run through the web UI (**Coding Assistant** → select project & optional seeded bug → **Start Autonomous Run**) or via REST:

```powershell
POST /api/v1/agents/run
{
  "project_id": "<uuid>",
  "bug_task_id": "<uuid>",
  "task_description": "Fix failing pagination test",
  "target_test": "tests/test_pagination.py",
  "reviewer_enabled": true,
  "max_attempts": 6
}
```

Live events stream over `ws://localhost:8000/api/v1/agents/ws/{run_id}?token=<jwt>`.

## 14. Benchmark Execution

Execute all Docker isolation proofs, the path-escape denial transcript, the 5-bug × 3-run benchmark (15 runs, reviewer enabled), and the reviewer-disabled ablation:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe run_benchmark_and_traces.py
```

## 15. Testing Commands

Backend unit & PostgreSQL API integration suite (13 tests):

```powershell
Set-Location backend
.\.venv\Scripts\pytest.exe -v
```

Frontend TypeScript check & production build:

```powershell
Set-Location frontend
npm run build
```

Standalone sandbox script (Linux/Git Bash):

```bash
bash sandbox/sandbox.sh "$PWD/workspace/sample-python-repository"
```

## 16. API Documentation

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/v1/health` | DB, Docker, sandbox image, and LLM status |
| `POST` | `/api/v1/auth/register` · `/login` | JWT registration & sign-in |
| `GET` | `/api/v1/auth/me` | Authenticated user profile |
| `GET`/`POST` | `/api/v1/projects` | List / create projects |
| `GET` | `/api/v1/projects/{project_id}/bugs` | List seeded bug tasks |
| `POST` | `/api/v1/repositories/inspect` | Inspect repository summary |
| `GET` | `/api/v1/repositories/{project_id}/files` | List repository tree |
| `POST` | `/api/v1/repositories/{project_id}/search` | Confined regex `grep_repo` |
| `GET` | `/api/v1/repositories/{project_id}/read` | Confined `read_span` |
| `POST` | `/api/v1/agents/run` | Start autonomous agent run |
| `GET` | `/api/v1/agents/{run_id}` · `/traces` · `/diff` | Inspect status, trace, diffs & reviewer decisions |
| `POST` | `/api/v1/agents/{run_id}/cancel` | Cancel running execution |
| `WS` | `/api/v1/agents/ws/{run_id}` | Live trace & state event stream |
| `POST` | `/api/v1/tests/run` | Run sandboxed pytest |
| `GET` | `/api/v1/sandbox/status` · `/executions` | Docker policy & container history |
| `POST` | `/api/v1/benchmarks/run` | Run benchmark batch |
| `GET` | `/api/v1/benchmarks/results` · `/metrics` | Individual runs, aggregates & ablation |
| `GET` | `/api/v1/traces/files` · `/files/{name}` | Browse `traces/*.json` artifacts |
| `GET` | `/api/v1/analytics/dashboard` | Live dashboard KPIs |

## 17. Security Architecture

Full threat model in [docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md). Verified live Docker probe output:

```text
UID=10001
RO_MOUNT_PROTECTED=True
NETWORK_BLOCKED=True
timeout_exit_code=124 (timeout_detected=true)
host_mount_untouched=true
```

## 18. Benchmark Results

Actual results from batch `cd492f12-92b5-4b03-b43d-5460930328c5` (`local_heuristic` offline engine; see [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md)):

- **Total Runs**: 15 (5 bug classes × 3 runs)
- **Resolved**: **12 / 15 (80.0%)** — 4 of 5 bug classes green
- **Mean Edits**: **2.4** applied patch attempts
- **Mean Diff Size**: **1.6** changed lines
- **Mean Execution Time**: **10.229s** (vs **10.952s** with reviewer disabled)
- **Mean Cost**: **$0.000000** (`local_heuristic` — zero external LLM API cost)
- **Reviewer Rejections (Wasted Test Cycles Avoided)**: **6** across 15 runs (2 per `incorrect_rounding` run)

| Bug Category | Runs | Resolved | Resolve Rate | Mean Edits | Mean Diff Lines | Mean Reverts | Reviewer Rejections | Mean Time (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `broken_import` | 3 | 3 | 100.0% | 1.0 | 2.0 | 0.0 | 0.0 | 6.13 |
| `incorrect_rounding` | 3 | 0 | 0.0% | 6.0 | 0.0 | 6.0 | 2.0 | 20.805 |
| `missing_null_check` | 3 | 3 | 100.0% | 2.0 | 2.0 | 1.0 | 0.0 | 9.207 |
| `off_by_one` | 3 | 3 | 100.0% | 2.0 | 2.0 | 1.0 | 0.0 | 9.192 |
| `wrong_branch_condition` | 3 | 3 | 100.0% | 1.0 | 2.0 | 0.0 | 0.0 | 5.81 |

**Failed-Case Diagnosis (`incorrect_rounding`)**: All 3 runs exhausted the 6/6 applied patch cap and reverted cleanly. The failing test cases (`10.00 * 1.0005 -> 10.01` and `2.50 * 1.07 -> 2.68`) expose IEEE-754 binary floating-point error combined with Python's default `ROUND_HALF_EVEN` banker's rounding. The offline heuristic's candidate edits (float rounding, truncation, default `Decimal.quantize()`, epsilon bias, and f-string formatting) all failed strict assertions. The Reviewer Agent caught both `int(...)` truncation shortcuts prior to Docker execution, saving 2 wasted container cycles per run (6 total across the batch).

**Saved Execution Traces (`traces/`)**:
- `security_path_escape_and_tools.json` — full repo-tool transcript plus denied `../../etc/passwd` escape and protected test-file edit rejection.
- `bench_off_by_one_rev.json` — genuine revert on hypothesis 1 before resolving on attempt 2.
- `bench_missing_null_check_rev.json` — partial null guard reverted before full guard succeeded.
- `bench_wrong_branch_condition_rev.json` — minimal 1-attempt boundary fix.
- `bench_broken_import_rev.json` — module typo localized and resolved on attempt 1.
- `bench_incorrect_rounding_rev.json` — 6 failed attempts, 6 rollbacks, 2 reviewer rejections, clean diagnosis.
- `bench_*_norev.json` — reviewer-disabled ablation traces.

## 19. Known Limitations

- The default offline `local_heuristic` planner is intentionally rule-based so the entire Docker/DB/UI loop is verifiable without external API keys; switching `.env` to `LLM_PROVIDER=openai|gemini|anthropic` with a valid key enables open-ended tool-calling LLM reasoning for arbitrary repositories and the `incorrect_rounding` defect.
- Live WebSocket streaming uses an in-memory broker suited to single-worker FastAPI deployments (multi-worker scaling would require Redis Pub/Sub).
- Running the backend itself inside Docker requires mounting the host Docker socket to the control-plane API container only (never into sandbox containers).

## 20. Engineering Reflection

Building an autonomous coding assistant made it clear that generating a patch is the easiest part of the system; the hard engineering problems are verification, containment, and honest failure handling. Early in testing, the platform caught two real defects that would have silently broken a less rigorous implementation. First, our initial Docker sandbox mounted a writable `tmpfs` without explicit `uid=10001,gid=10001` ownership, which blocked copying the read-only host repository into `/work` when running as the unprivileged user. Fixing both the tmpfs ownership and switching from `cp -a` to `cp -r` preserved the strict read-only host mount while guaranteeing untrusted code could never mutate host files. Second, our first live benchmark exposed an error-localization flaw on `broken_import`: `pytest` reported `src/billing/__init__.py` before `src/billing/reporting.py`, causing a naive first-frame match to miss the typo. Reordering localization to prioritize `ModuleNotFoundError` grep searches lifted our real Docker-sandboxed resolve rate from 60% (9/15) to 80% (12/15) across four of the five bug categories.

Enforcing protected test-file SHA-256 checks before and after execution eliminated the risk of reward hacking by altering assertions. Adding the independent Reviewer Agent delivered tangible value on `incorrect_rounding`, blocking two truncation shortcuts per run before container startup and reducing wasted test cycles without consuming the six applied patch attempts. Finally, separating the offline `local_heuristic` planner from real LLM providers and documenting its failure on IEEE-754 banker's rounding ensured every metric reflects genuine execution rather than optimistic assumptions. Running every edit inside disposable, network-disabled containers with explicit rollback turns an unpredictable agent loop into a deterministic, auditable software engineering workflow.
