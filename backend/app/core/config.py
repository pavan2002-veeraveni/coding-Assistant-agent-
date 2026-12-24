"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_db_url() -> str:
    if os.getenv("VERCEL") or os.getenv("DEMO_SQLITE"):
        return "sqlite:////tmp/topic9_demo.db"
    return "postgresql+psycopg://agentic:agentic_dev_pass@localhost:5439/coding_assistant"


def _detect_project_root() -> Path:
    """Resolve the repository root whether running locally, in Docker, or on Vercel."""
    here = Path(__file__).resolve()
    for candidate in (here.parents[3], here.parents[2], Path.cwd()):
        if (candidate / "workspace").exists() and (candidate / "benchmarks").exists():
            return candidate
    return here.parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Topic 9 Agentic Coding Assistant"
    app_env: str = "development"
    secret_key: str = "dev-only-insecure-secret-change-in-production-32chars"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720

    database_url: str = _default_db_url()
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # LLM settings
    llm_provider: str = "local_heuristic"
    llm_model: str = "local-diagnostic-v1"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    gemini_api_key: str = ""
    anthropic_api_key: str = ""

    # Agent limits
    agent_max_patch_attempts: int = 6
    agent_max_reviewer_rejections: int = 6
    agent_max_steps: int = 24
    agent_time_budget_seconds: int = 300
    agent_default_reviewer_enabled: bool = True

    # Sandbox limits
    sandbox_image: str = "coding-agent-sandbox:latest"
    sandbox_cpu_limit: float = 1.0
    sandbox_memory_limit: str = "1g"
    sandbox_pids_limit: int = 128
    sandbox_timeout_seconds: int = 180
    sandbox_network_mode: str = "none"
    sandbox_non_root_user: str = "10001:10001"
    sandbox_require_docker: bool = True

    # Seed defaults (overridable via env)
    seed_admin_email: str = "admin@topic9.local"
    seed_admin_username: str = "admin"
    seed_admin_password: str = "ChangeMe123!"

    @property
    def project_root(self) -> Path:
        return _detect_project_root()

    @property
    def workspace_base_dir(self) -> Path:
        return self.project_root / "workspace"

    @property
    def run_workspaces_dir(self) -> Path:
        if os.getenv("VERCEL"):
            path = Path("/tmp/run_workspaces")
        else:
            path = self.project_root / "backend" / ".run_workspaces"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def benchmarks_dir(self) -> Path:
        return self.project_root / "benchmarks"

    @property
    def traces_dir(self) -> Path:
        path = self.project_root / "traces"
        if os.getenv("VERCEL"):
            return path
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
