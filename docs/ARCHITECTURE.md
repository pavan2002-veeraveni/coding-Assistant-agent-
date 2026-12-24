# Architecture Overview

## Layered System Architecture

Matches the Topic 9 reference architecture diagram:

```mermaid
flowchart TD
    User["User"] --> FE["React Frontend (Vite + TS + Tailwind + Monaco + Recharts)"]
    FE -->|REST API| BE["FastAPI Backend"]
    FE <-->|WebSocket| BE

    BE --> Orch["Agent Orchestrator"]
    BE --> Auth["Authentication & Authorization (JWT + bcrypt)"]
    BE --> PM["Project Manager"]
    BE --> DB[("PostgreSQL 16")]

    Orch --> Runtime["Agent Runtime (CoderAgent)"]
    Orch --> LLM["LLM Provider (OpenAI / Gemini / Anthropic / Local Heuristic)"]
    Orch --> Trace["Trace & Audit Manager"]
    Trace --> DB

    Runtime --> Rev["Reviewer Agent"]
    Runtime --> VE["Verification Engine"]
    Runtime --> FR["File Reader (read_span)"]
    Runtime --> Patch["Patch Manager (apply_patch)"]
    Runtime --> Search["Repository Search (grep_repo)"]

    VE --> SB["Docker Sandbox (network=none, ro mount, limits)"]
    SB --> Pytest["pytest Runner"]
    Pytest --> VE
    VE --> RB["Rollback Manager"]
    VE --> DB

    RB --> WS["Isolated Disposable Workspace"]
    Search --> WS
    FR --> WS
    Patch --> WS
```

## Edit-Verify Execution Flow

```mermaid
flowchart TD
    A["User submits bug-fixing task"] --> B["Load repository"]
    B --> C["Create isolated workspace snapshot"]
    C --> D["Run baseline tests (Docker)"]
    D --> E["Analyze failure"]
    E --> F["Search repository (grep_repo)"]
    F --> G["Read relevant source files (read_span)"]
    G --> H["Generate minimal unified-diff patch"]
    H --> I{"Reviewer approves?"}
    I -->|No| J["Reject patch and record reason"]
    J --> K{"Attempts below 6?"}
    I -->|Yes| L["Validate diff and protected paths"]
    L --> M["Apply patch"]
    M --> N["Run tests inside Docker"]
    N --> O{"Exit code zero & integrity OK?"}
    O -->|Yes| P["Accept verified patch"]
    O -->|No| Q["Rollback patch"]
    Q --> K
    K -->|Yes| E
    K -->|No| R["Stop with diagnosis"]
    P --> S["Save traces and metrics"]
    R --> S
    S --> T["Generate final report"]
```

## Deployment Architecture

`docker-compose.yml` defines three core services plus the ephemeral sandbox runner image:
1. `db`: `postgres:16-alpine` with persistent volume `pgdata` and health check.
2. `backend`: FastAPI + Uvicorn container (mounts Docker socket **only** in the control-plane API if spawning sibling sandboxes — never inside the sandbox container itself — or runs locally against host Docker Desktop).
3. `frontend`: Built React SPA served via Nginx with `/api` and `/ws` proxy rules.
4. `coding-agent-sandbox:latest`: Ephemeral execution image invoked per test run with `--rm` and strict containment flags.

## Security Boundary Notes

- **Control Plane** (FastAPI + Orchestrator): holds DB credentials, optional LLM API key, and invokes Docker CLI.
- **Data Plane** (Sandbox Container): receives **zero** secrets, **zero** network access, **read-only** rootfs, **read-only** host repo mount, and runs as unprivileged UID `10001`.
- **Workspace Boundary**: `PathValidator` ensures agent tools cannot traverse outside the run's assigned disposable snapshot directory.
