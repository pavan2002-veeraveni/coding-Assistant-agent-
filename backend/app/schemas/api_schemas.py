"""Typed Pydantic v2 schemas for all Topic 9 REST endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth ---
class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    username: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: str
    username: str
    role: str
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- Projects ---
class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str = Field(default="", max_length=1000)
    repo_name: str = Field(default="sample-python-repository", min_length=1, max_length=120)
    default_test_target: str = Field(default="", max_length=255)
    language: str = Field(default="python", max_length=50)


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    owner_id: UUID
    name: str
    description: str
    repo_name: str
    default_test_target: str
    language: str
    is_seed: bool
    created_at: datetime
    updated_at: datetime


class BugTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    project_id: UUID
    bug_key: str
    category: str
    title: str
    description: str
    difficulty: str
    target_test: str
    expected_behavior: str
    is_seed: bool


# --- Repository browsing ---
class RepoInspectRequest(BaseModel):
    project_id: UUID


class RepoSearchRequest(BaseModel):
    pattern: str = Field(min_length=1, max_length=200)
    glob: str = Field(default="**/*.py", max_length=120)
    max_hits: int = Field(default=40, ge=1, le=200)


# --- Agents ---
class AgentRunRequest(BaseModel):
    project_id: UUID
    task_description: str = Field(min_length=5, max_length=2000)
    target_test: str = Field(default="", max_length=255)
    bug_task_id: UUID | None = None
    reviewer_enabled: bool = True
    max_attempts: int = Field(default=6, ge=1, le=6)
    provider_override: str | None = Field(default=None, pattern="^(local_heuristic|openai|gemini|anthropic)$")
    model_override: str | None = Field(default=None, max_length=100)


class PatchAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    attempt_number: int
    proposal_index: int
    hypothesis: str
    unified_diff: str
    changed_files: list[str]
    lines_added: int
    lines_deleted: int
    reviewer_decision: str
    reviewer_reason: str
    reviewer_risk_level: str
    reviewer_suggestions: str
    applied: bool
    accepted: bool
    reverted: bool
    status: str
    error_detail: str
    created_at: datetime


class AgentTraceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    agent_run_id: UUID
    sequence_number: int
    agent_state: str
    event_type: str
    tool_name: str
    tool_args: dict[str, Any]
    tool_output: str
    patch_attempt_number: int
    reviewer_decision: str
    rollback_status: str
    status: str
    duration_ms: float
    created_at: datetime


class AgentRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    project_id: UUID
    bug_task_id: UUID | None
    task_description: str
    target_test: str
    status: str
    provider_mode: str
    model_name: str
    reviewer_enabled: bool
    patch_attempts_count: int
    reviewer_rejections_count: int
    reverts_count: int
    max_attempts: int
    changed_files: list[str]
    diff_lines_added: int
    diff_lines_deleted: int
    final_diff: str
    final_diagnosis: str
    tokens_used: int
    estimated_cost_usd: float
    duration_seconds: float
    trace_file_path: str
    is_seed: bool
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


# --- Tests & Sandbox ---
class TestRunRequest(BaseModel):
    project_id: UUID
    target: str = Field(default="", max_length=255)
    bug_task_id: UUID | None = None


class TestExecutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    agent_run_id: UUID | None
    project_id: UUID
    sandbox_execution_id: UUID | None
    phase: str
    target: str
    exit_code: int
    passed: bool
    output_tail: str
    duration_seconds: float
    created_at: datetime


class SandboxExecutionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    agent_run_id: UUID | None
    project_id: UUID
    container_image: str
    network_mode: str
    cpu_limit: float
    memory_limit: str
    pids_limit: int
    timeout_seconds: int
    read_only_root: bool
    non_root_user: str
    command: str
    exit_code: int | None
    timed_out: bool
    oom_killed: bool
    status: str
    stdout_tail: str
    stderr_tail: str
    duration_seconds: float
    created_at: datetime


# --- Benchmarks ---
class BenchmarkRunRequest(BaseModel):
    project_id: UUID
    runs_per_bug: int = Field(default=3, ge=1, le=5)
    reviewer_enabled: bool = True
    provider_override: str | None = Field(default=None, pattern="^(local_heuristic|openai|gemini|anthropic)$")


class BenchmarkRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    batch_id: UUID
    bug_task_id: UUID
    agent_run_id: UUID | None
    bug_category: str
    run_number: int
    reviewer_enabled: bool
    provider_mode: str
    resolved: bool
    patch_attempts: int
    reviewer_rejections: int
    reverted_patches: int
    changed_files: list[str]
    changed_lines: int
    test_duration_seconds: float
    total_duration_seconds: float
    tokens_used: int
    estimated_cost_usd: float
    failure_diagnosis: str
    is_seed: bool
    created_at: datetime
