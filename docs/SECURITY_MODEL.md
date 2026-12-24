# Security Model & Threat Mitigation

## Threat Surface

Autonomous coding agents read repository source code, generate patches, and execute untrusted Python code inside a test harness. The primary security risks are:

1. **Prompt injection / arbitrary file exfiltration** (reading `.env`, credentials, host files, or benchmark answer keys).
2. **Test tampering** (modifying `tests/` to make failing assertions pass without fixing the bug).
3. **Host filesystem corruption** (generated code modifying files outside the disposable workspace).
4. **Network exfiltration & supply-chain callbacks** (malicious code opening sockets or downloading payloads).
5. **Resource exhaustion & fork bombs** (infinite loops, runaway RAM, PID exhaustion).
6. **Privilege escalation / container escape** (running as root, mounting Docker socket, inheriting host env vars).

## Layered Defense Controls

### Layer 1 — Path Confinement (`backend/app/repository/path_validator.py`)
- Resolves both `workspace_root` and every requested path via `Path.resolve()`.
- Rejects relative traversal (`..`), null bytes, absolute escapes, symlink escapes (including intermediate symlinks), and unsafe globs.
- Blocks sensitive segments (`.git`, `.env*`, `expected_results`, `__pycache__`).
- Enforces file size (`1 MB`), output size (`64 KB`), patch size (`64 KB`), touched files (`5`), and changed lines (`120`).
- Protects all test files (`tests/**`, `test_*.py`, `*_test.py`, `conftest.py`, `pyproject.toml`, `pytest.ini`) with SHA-256 baseline hashing verified both before and after test execution.
- Every denied access is emitted as an audit trace event (`status="denied"`).

### Layer 2 — Independent Reviewer Gate (`backend/app/agents/reviewer_agent.py`)
- Inspects every unified diff prior to patch application or Docker execution.
- Rejects diffs modifying tests or security-sensitive files, overly broad diffs, `eval`/`exec`/`os.system`/`shell=True`, outbound HTTP/socket imports, `pytest.skip`, silent `except: pass`, and rounding truncation shortcuts.
- Reviewer rejections are logged separately and do not consume the 6 applied patch attempts.

### Layer 3 — Hardened Docker Sandbox (`backend/app/sandbox/docker_manager.py` & `sandbox/`)

| Restriction | Value | Threat Prevented | Rationale |
|---|---|---|---|
| `--network` | `none` | Data exfiltration & C2 callbacks | Disables all network interfaces inside the container |
| `--cpus` | `1.0` | Runaway CPU / host starvation | Caps container CPU quota to 1 core |
| `--memory` / `--memory-swap` | `1g` | Memory exhaustion / host OOM | Hard 1 GB RAM cgroup limit |
| `--pids-limit` | `128` | Fork bombs / PID exhaustion | Caps concurrent processes/threads |
| `timeout` | `180s` | Hanging tests / infinite loops | Guarantees deterministic termination |
| `-v <ws>:/repo:ro` + tmpfs `/work` | Read-only host mount | Host writes & repo corruption | Untrusted code only writes to ephemeral tmpfs inside container |
| `--read-only` | Read-only rootfs | OS / library tampering | Prevents writes outside bounded tmpfs |
| `--user` | `10001:10001` | Container privilege escalation | Unprivileged `sandboxuser` with no login shell |
| `--cap-drop ALL` + `no-new-privileges` | Minimal capabilities | Kernel & setuid escalation | Drops all Linux capabilities |
| No `docker.sock` / no host env | Omitted | Container escape & secret theft | Zero host credentials passed into sandbox |

### Layer 4 — API & Persistence Security
- Passwords hashed with `bcrypt` (cost 12).
- Short-lived JWT bearer auth (`HS256`) enforced across all mutating, browsing, trace, and WebSocket endpoints.
- Project-level ownership checks (`owner_id` or `admin` role).
- Arbitrary host filesystem paths are never accepted by API endpoints (logical `repo_name` only inside `workspace/`).
- No LLM API keys persisted in PostgreSQL or exposed to the frontend.
