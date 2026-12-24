"""Normalized SQLAlchemy ORM schema (10 tables matching DATABASE_DESIGN.md)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="developer", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    projects: Mapped[list[Project]] = relationship(back_populates="owner", cascade="all, delete-orphan")


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("owner_id", "name", name="uq_projects_owner_name"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    repo_name: Mapped[str] = mapped_column(String(150), nullable=False, default="sample-python-repository")
    default_test_target: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    language: Mapped[str] = mapped_column(String(50), default="python", nullable=False)
    is_seed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    owner: Mapped[User] = relationship(back_populates="projects")
    bug_tasks: Mapped[list[BugTask]] = relationship(back_populates="project", cascade="all, delete-orphan")
    agent_runs: Mapped[list[AgentRun]] = relationship(back_populates="project", cascade="all, delete-orphan")


class BugTask(Base):
    __tablename__ = "bug_tasks"
    __table_args__ = (UniqueConstraint("project_id", "bug_key", name="uq_bug_tasks_project_key"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bug_key: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    difficulty: Mapped[str] = mapped_column(String(32), default="Medium", nullable=False)
    target_test: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    bug_patch_path: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    expected_behavior: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_seed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    project: Mapped[Project] = relationship(back_populates="bug_tasks")
    benchmark_runs: Mapped[list[BenchmarkRun]] = relationship(back_populates="bug_task", cascade="all, delete-orphan")


class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = (Index("ix_agent_runs_project_status_created", "project_id", "status", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bug_task_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("bug_tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    triggered_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    task_description: Mapped[str] = mapped_column(Text, nullable=False)
    target_test: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    provider_mode: Mapped[str] = mapped_column(String(50), default="local_heuristic", nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), default="local-diagnostic-v1", nullable=False)
    reviewer_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    patch_attempts_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reviewer_rejections_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reverts_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=6, nullable=False)
    changed_files: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    diff_lines_added: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    diff_lines_deleted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    final_diff: Mapped[str] = mapped_column(Text, default="", nullable=False)
    final_diagnosis: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    trace_file_path: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    is_seed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    project: Mapped[Project] = relationship(back_populates="agent_runs")
    patch_attempts: Mapped[list[PatchAttempt]] = relationship(back_populates="agent_run", cascade="all, delete-orphan")
    test_executions: Mapped[list[TestExecution]] = relationship(back_populates="agent_run", cascade="all, delete-orphan")
    traces: Mapped[list[AgentTrace]] = relationship(back_populates="agent_run", cascade="all, delete-orphan")
    sandbox_executions: Mapped[list[SandboxExecution]] = relationship(
        back_populates="agent_run", cascade="all, delete-orphan"
    )


class PatchAttempt(Base):
    __tablename__ = "patch_attempts"
    __table_args__ = (Index("ix_patch_attempts_run_proposal", "agent_run_id", "proposal_index"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attempt_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    proposal_index: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    hypothesis: Mapped[str] = mapped_column(Text, default="", nullable=False)
    unified_diff: Mapped[str] = mapped_column(Text, default="", nullable=False)
    changed_files: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    lines_added: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lines_deleted: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reviewer_decision: Mapped[str] = mapped_column(String(32), default="SKIPPED", nullable=False)
    reviewer_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reviewer_risk_level: Mapped[str] = mapped_column(String(32), default="LOW", nullable=False)
    reviewer_suggestions: Mapped[str] = mapped_column(Text, default="", nullable=False)
    applied: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    accepted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reverted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="proposed", nullable=False)
    error_detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    agent_run: Mapped[AgentRun] = relationship(back_populates="patch_attempts")


class SandboxExecution(Base):
    __tablename__ = "sandbox_executions"
    __table_args__ = (Index("ix_sandbox_executions_run_created", "agent_run_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=True, index=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    container_image: Mapped[str] = mapped_column(String(150), nullable=False)
    network_mode: Mapped[str] = mapped_column(String(32), default="none", nullable=False)
    cpu_limit: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    memory_limit: Mapped[str] = mapped_column(String(32), default="1g", nullable=False)
    pids_limit: Mapped[int] = mapped_column(Integer, default=128, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=180, nullable=False)
    read_only_root: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    non_root_user: Mapped[str] = mapped_column(String(50), default="10001:10001", nullable=False)
    command: Mapped[str] = mapped_column(Text, default="", nullable=False)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timed_out: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    oom_killed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="completed", nullable=False)
    stdout_tail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    stderr_tail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    agent_run: Mapped[AgentRun | None] = relationship(back_populates="sandbox_executions")


class TestExecution(Base):
    __tablename__ = "test_executions"
    __table_args__ = (Index("ix_test_executions_run_created", "agent_run_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=True, index=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    patch_attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("patch_attempts.id", ondelete="SET NULL"), nullable=True
    )
    sandbox_execution_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("sandbox_executions.id", ondelete="SET NULL"), nullable=True
    )
    phase: Mapped[str] = mapped_column(String(32), default="verify", nullable=False)
    target: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    exit_code: Mapped[int] = mapped_column(Integer, nullable=False, default=-1)
    passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    output_tail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    agent_run: Mapped[AgentRun | None] = relationship(back_populates="test_executions")


class AgentTrace(Base):
    __tablename__ = "agent_traces"
    __table_args__ = (Index("ix_agent_traces_run_seq", "agent_run_id", "sequence_number"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    agent_state: Mapped[str] = mapped_column(String(64), default="init", nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), default="tool_call", nullable=False)
    tool_name: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    tool_args: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    tool_output: Mapped[str] = mapped_column(Text, default="", nullable=False)
    patch_attempt_number: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reviewer_decision: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    rollback_status: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ok", nullable=False)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    agent_run: Mapped[AgentRun] = relationship(back_populates="traces")


class BenchmarkRun(Base):
    __tablename__ = "benchmark_runs"
    __table_args__ = (
        UniqueConstraint(
            "batch_id",
            "bug_category",
            "run_number",
            "reviewer_enabled",
            name="uq_benchmark_batch_bug_run_rev",
        ),
        Index("ix_benchmark_runs_batch_category", "batch_id", "bug_category"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    bug_task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bug_tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_runs.id", ondelete="SET NULL"), nullable=True
    )
    bug_category: Mapped[str] = mapped_column(String(80), nullable=False)
    run_number: Mapped[int] = mapped_column(Integer, nullable=False)
    reviewer_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    provider_mode: Mapped[str] = mapped_column(String(50), default="local_heuristic", nullable=False)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    patch_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reviewer_rejections: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reverted_patches: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    changed_files: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    changed_lines: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    test_duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    total_duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    failure_diagnosis: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_seed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    bug_task: Mapped[BugTask] = relationship(back_populates="benchmark_runs")
    metric: Mapped[BenchmarkMetric | None] = relationship(
        back_populates="benchmark_run", uselist=False, cascade="all, delete-orphan"
    )


class BenchmarkMetric(Base):
    __tablename__ = "benchmark_metrics"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    benchmark_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("benchmark_runs.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    resolve_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    edits_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    diff_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wasted_test_cycles_avoided: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    execution_time_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    test_time_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    benchmark_run: Mapped[BenchmarkRun] = relationship(back_populates="metric")
