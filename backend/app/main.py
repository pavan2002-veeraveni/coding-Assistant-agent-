"""FastAPI entrypoint for the Topic 9 Agentic Coding Assistant."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agents.orchestrator import broker
from app.api.agents import router as agents_router
from app.api.auth import router as auth_router
from app.api.benchmarks import analytics_router, router as benchmarks_router
from app.api.executions import sandbox_router, tests_router
from app.api.projects import router as projects_router
from app.api.repositories import router as repositories_router
from app.api.traces import router as traces_router
from app.core.config import get_settings
from app.core.database import check_db_connectivity
from app.sandbox.docker_manager import DockerSandboxManager

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    del app
    from app.core.bootstrap_demo import bootstrap_sqlite_demo

    broker.set_loop(asyncio.get_running_loop())
    bootstrap_sqlite_demo()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Repository-aware autonomous coding agent with Docker sandbox verification, reviewer gate, and seeded-bug benchmarking.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_V1 = "/api/v1"
app.include_router(auth_router, prefix=API_V1)
app.include_router(projects_router, prefix=API_V1)
app.include_router(repositories_router, prefix=API_V1)
app.include_router(agents_router, prefix=API_V1)
app.include_router(tests_router, prefix=API_V1)
app.include_router(sandbox_router, prefix=API_V1)
app.include_router(benchmarks_router, prefix=API_V1)
app.include_router(analytics_router, prefix=API_V1)
app.include_router(traces_router, prefix=API_V1)


@app.get(f"{API_V1}/health", tags=["system"])
def health() -> dict:
    db_ok, db_err = check_db_connectivity()
    sbx = DockerSandboxManager()
    docker_ok, docker_info = sbx.is_docker_available()
    image_ok = sbx.image_exists() if docker_ok else False
    return {
        "status": "ok" if db_ok else "degraded",
        "app": settings.app_name,
        "database": {"connected": db_ok, "error": db_err},
        "docker_sandbox": {
            "available": docker_ok,
            "image_present": image_ok,
            "image": settings.sandbox_image,
            "info": docker_info,
        },
        "llm_config": {
            "provider": settings.llm_provider,
            "model": settings.llm_model,
            "openai_configured": bool(settings.openai_api_key),
            "gemini_configured": bool(settings.gemini_api_key),
            "anthropic_configured": bool(settings.anthropic_api_key),
        },
        "limits": {
            "max_patch_attempts": settings.agent_max_patch_attempts,
            "max_reviewer_rejections": settings.agent_max_reviewer_rejections,
            "max_steps": settings.agent_max_steps,
            "time_budget_seconds": settings.agent_time_budget_seconds,
        },
    }


@app.get(f"{API_V1}/settings/runtime", tags=["system"])
def runtime_settings() -> dict:
    """Expose non-secret runtime configuration to the Settings page."""
    return {
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "openai_key_set": bool(settings.openai_api_key),
        "gemini_key_set": bool(settings.gemini_api_key),
        "anthropic_key_set": bool(settings.anthropic_api_key),
        "agent_max_patch_attempts": settings.agent_max_patch_attempts,
        "agent_max_reviewer_rejections": settings.agent_max_reviewer_rejections,
        "agent_max_steps": settings.agent_max_steps,
        "agent_time_budget_seconds": settings.agent_time_budget_seconds,
        "agent_default_reviewer_enabled": settings.agent_default_reviewer_enabled,
        "sandbox_image": settings.sandbox_image,
        "sandbox_network_mode": settings.sandbox_network_mode,
        "sandbox_cpu_limit": settings.sandbox_cpu_limit,
        "sandbox_memory_limit": settings.sandbox_memory_limit,
        "sandbox_pids_limit": settings.sandbox_pids_limit,
        "sandbox_timeout_seconds": settings.sandbox_timeout_seconds,
        "sandbox_non_root_user": settings.sandbox_non_root_user,
    }
