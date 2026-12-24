# Implementation Plan

| Phase | Scope | Key Deliverables | Verification |
|---|---|---|---|
| 1 | Repository inspection & requirements analysis | `CODEBASE_ANALYSIS.md`, `REQUIREMENTS_ANALYSIS.md` | Directory & runtime inspection complete |
| 2 | Architecture & database design | `SYSTEM_DESIGN.md`, `ARCHITECTURE.md`, `DATABASE_DESIGN.md`, `IMPLEMENTATION_PLAN.md` | Aligned with reference diagrams |
| 3 | Scaffolding & sample Python repo | Directory tree, `.gitignore`, `.env.example`, `workspace/sample-python-repository/` | Baseline `pytest` green |
| 4 | PostgreSQL & Alembic migrations | `docker-compose.yml` (db), SQLAlchemy models, Alembic migration, `seed.py` | Migration applied to live Postgres 16 |
| 5 | Repository tools & path security | `path_validator.py`, `repo_tools.py`, `patch_manager.py`, `git_manager.py` | Unit tests incl. traversal, symlink & protected test checks |
| 6 | Docker sandbox | `sandbox/Dockerfile`, `sandbox.sh`, `security_policy.py`, `backend/app/sandbox/` | Built image & verified isolation tests |
| 7 | Verification engine & test runner | `test_runner.py`, `verification_engine.py` | Exit-code & integrity gates tested |
| 8 | Rollback manager | `rollback_manager.py` | Rollback & clean state tests |
| 9 | Coding agent orchestration | `llm_provider.py`, `prompts.py`, `coder_agent.py`, `orchestrator.py` | End-to-end single-bug solve + 6-attempt cap test |
| 10 | Reviewer agent | `reviewer_agent.py` | Test-modification rejection & scope review tests |
| 11 | Benchmark & 5 seeded bugs | `benchmarks/seeded_bugs/`, `expected_results/`, `benchmark_runner.py`, `metrics.py` | 15 real Docker-sandboxed benchmark runs + ablation |
| 12 | FastAPI REST + WebSocket API | `api/`, `services/`, `schemas/`, `main.py` | API integration tests (auth, RBAC, projects, agents, benchmarks, traces) |
| 13 | React + Vite + TS frontend | 12 responsive screens, Monaco, Recharts, TanStack Query | TypeScript check + production `vite build` |
| 14 | Real-time monitoring & traces | WebSocket stream, `traces/*.json` (3+ real traces) | Live run verified end-to-end |
| 15 | Full testing & security audit | Backend pytest suite, path-escape denial trace, secret scan | All suites passing / issues documented |
| 16 | Documentation & submission prep | `README.md` (with 300-word reflection), `BENCHMARK_REPORT.md`, `SECURITY_MODEL.md` | Checklist verified |
