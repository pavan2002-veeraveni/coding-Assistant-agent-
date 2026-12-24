"""Agent execution, patch, trace, sandbox, verification, rollback, and benchmark services."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.orchestrator import AgentOrchestrator, request_cancel
from app.benchmark.benchmark_runner import BenchmarkRunner
from app.benchmark.metrics import compute_benchmark_summary
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.entities import (
    AgentRun,
    AgentTrace,
    BenchmarkRun,
    BugTask,
    PatchAttempt,
    Project,
    SandboxExecution,
    TestExecution,
    User,
)
from app.repository.git_manager import GitManager
from app.repository.repo_tools import RepoToolkit
from app.sandbox.docker_manager import DockerSandboxManager
from app.sandbox.execution_policy import get_security_policy


class AgentService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()

    def create_and_start_run(
        self,
        *,
        project: Project,
        user: User,
        task_description: str,
        target_test: str = "",
        bug_task_id: UUID | None = None,
        reviewer_enabled: bool = True,
        max_attempts: int = 6,
        provider_override: str | None = None,
        model_override: str | None = None,
    ) -> AgentRun:
        from app.agents.llm_provider import DEFAULT_MODELS

        selected_provider = (provider_override or self.settings.llm_provider or "local_heuristic").strip().lower()
        if selected_provider == "gemini" and not self.settings.gemini_api_key:
            raise HTTPException(
                status_code=400,
                detail="GEMINI_API_KEY is not configured in .env. Add it and restart the backend to use Gemini.",
            )
        if selected_provider == "openai" and not self.settings.openai_api_key:
            raise HTTPException(
                status_code=400,
                detail="OPENAI_API_KEY is not configured in .env. Add it and restart the backend to use OpenAI.",
            )
        if selected_provider == "anthropic" and not self.settings.anthropic_api_key:
            raise HTTPException(
                status_code=400,
                detail="ANTHROPIC_API_KEY is not configured in .env. Add it and restart the backend to use Anthropic.",
            )
        selected_model = (model_override or "").strip() or (
            self.settings.llm_model
            if selected_provider == self.settings.llm_provider
            else DEFAULT_MODELS.get(selected_provider, "local-diagnostic-v1")
        )

        bug_patch_path: Path | None = None
        if bug_task_id is not None:
            bug_task = self.db.get(BugTask, bug_task_id)
            if bug_task is None or bug_task.project_id != project.id:
                raise HTTPException(status_code=404, detail="Bug task not found for this project.")
            if bug_task.bug_patch_path:
                candidate = self.settings.project_root / bug_task.bug_patch_path
                if candidate.exists():
                    bug_patch_path = candidate

        run = AgentRun(
            project_id=project.id,
            bug_task_id=bug_task_id,
            triggered_by_id=user.id,
            task_description=task_description,
            target_test=target_test or project.default_test_target,
            status="pending",
            provider_mode=selected_provider,
            model_name=selected_model,
            reviewer_enabled=reviewer_enabled,
            max_attempts=min(max_attempts, 6),
            is_seed=False,
        )
        self.db.add(run)
        self.db.commit()
        self.db.refresh(run)

        run_id = run.id
        project_id = project.id

        def _worker() -> None:
            with SessionLocal() as bg_db:
                bg_run = bg_db.get(AgentRun, run_id)
                bg_project = bg_db.get(Project, project_id)
                if bg_run is None or bg_project is None:
                    return
                AgentOrchestrator(bg_db).execute_run(
                    run=bg_run,
                    project=bg_project,
                    bug_patch_path=bug_patch_path,
                    provider_override=selected_provider,
                    model_override=selected_model,
                )

        thread = threading.Thread(target=_worker, name=f"agent-run-{str(run_id)[:8]}", daemon=True)
        thread.start()
        return run

    def get_run(self, run_id: UUID, user: User) -> AgentRun:
        run = self.db.get(AgentRun, run_id)
        if run is None:
            raise HTTPException(status_code=404, detail="Agent run not found.")
        project = self.db.get(Project, run.project_id)
        if project and user.role != "admin" and project.owner_id != user.id:
            raise HTTPException(status_code=403, detail="Access denied to this agent run.")
        return run

    def list_runs(self, user: User, project_id: UUID | None = None, limit: int = 50) -> list[AgentRun]:
        stmt = select(AgentRun).join(Project, AgentRun.project_id == Project.id)
        if user.role != "admin":
            stmt = stmt.where(Project.owner_id == user.id)
        if project_id is not None:
            stmt = stmt.where(AgentRun.project_id == project_id)
        stmt = stmt.order_by(AgentRun.created_at.desc()).limit(limit)
        return list(self.db.scalars(stmt).all())

    def cancel_run(self, run_id: UUID, user: User) -> AgentRun:
        run = self.get_run(run_id, user)
        request_cancel(str(run.id))
        if run.status in ("pending", "running"):
            run.status = "cancelled"
            self.db.commit()
            self.db.refresh(run)
        return run


class PatchService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_run_patches(self, run_id: UUID) -> list[PatchAttempt]:
        stmt = (
            select(PatchAttempt)
            .where(PatchAttempt.agent_run_id == run_id)
            .order_by(PatchAttempt.proposal_index.asc())
        )
        return list(self.db.scalars(stmt).all())


class VerificationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()

    def run_project_tests(self, project: Project, target: str = "", bug_task_id: UUID | None = None) -> TestExecution:
        from uuid import uuid4

        source_repo = self.settings.workspace_base_dir / project.repo_name
        bug_patch: Path | None = None
        if bug_task_id is not None:
            bug_task = self.db.get(BugTask, bug_task_id)
            if bug_task and bug_task.bug_patch_path:
                cand = self.settings.project_root / bug_task.bug_patch_path
                if cand.exists():
                    bug_patch = cand

        snap = self.settings.run_workspaces_dir / f"manual_test_{uuid4().hex[:8]}"
        try:
            GitManager.create_isolated_copy(source_repo, snap, bug_patch_path=bug_patch)
            toolkit = RepoToolkit(snap)
            res = toolkit.run_tests(target=target)
            if res.status == "denied":
                raise HTTPException(status_code=403, detail=res.error)
            meta = res.metadata
            sbx = SandboxExecution(
                project_id=project.id,
                container_image=str(meta.get("image", self.settings.sandbox_image)),
                network_mode=str(meta.get("network_mode", "none")),
                cpu_limit=float(meta.get("cpu_limit", 1.0)),
                memory_limit=str(meta.get("memory_limit", "1g")),
                pids_limit=int(meta.get("pids_limit", 128)),
                timeout_seconds=self.settings.sandbox_timeout_seconds,
                read_only_root=bool(meta.get("read_only_root", True)),
                non_root_user=str(meta.get("non_root_user", "10001:10001")),
                command=f"pytest -q {target}".strip(),
                exit_code=meta.get("exit_code"),
                timed_out=bool(meta.get("timed_out", False)),
                oom_killed=bool(meta.get("oom_killed", False)),
                status=str(meta.get("sandbox_status", "completed")),
                stdout_tail=res.result[-2000:],
                stderr_tail=res.error[-1000:],
                duration_seconds=float(meta.get("duration_seconds", 0.0)),
            )
            self.db.add(sbx)
            self.db.flush()

            tx = TestExecution(
                project_id=project.id,
                sandbox_execution_id=sbx.id,
                phase="manual",
                target=target,
                exit_code=int(meta.get("exit_code", -1)),
                passed=bool(meta.get("passed", False)),
                output_tail=res.result[-3000:],
                duration_seconds=float(meta.get("duration_seconds", 0.0)),
            )
            self.db.add(tx)
            self.db.commit()
            self.db.refresh(tx)
            return tx
        finally:
            GitManager.cleanup_workspace(snap)

    def get_execution(self, execution_id: UUID, user: User) -> TestExecution:
        tx = self.db.get(TestExecution, execution_id)
        if tx is None:
            raise HTTPException(status_code=404, detail="Test execution not found.")
        project = self.db.get(Project, tx.project_id)
        if project and user.role != "admin" and project.owner_id != user.id:
            raise HTTPException(status_code=403, detail="Access denied.")
        return tx

    def list_executions(self, user: User, limit: int = 60) -> list[TestExecution]:
        stmt = select(TestExecution).join(Project, TestExecution.project_id == Project.id)
        if user.role != "admin":
            stmt = stmt.where(Project.owner_id == user.id)
        stmt = stmt.order_by(TestExecution.created_at.desc()).limit(limit)
        return list(self.db.scalars(stmt).all())


class RollbackService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_rollbacks_for_run(self, run_id: UUID) -> list[AgentTrace]:
        stmt = (
            select(AgentTrace)
            .where(AgentTrace.agent_run_id == run_id, AgentTrace.tool_name == "revert_patch")
            .order_by(AgentTrace.sequence_number.asc())
        )
        return list(self.db.scalars(stmt).all())


class SandboxService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def status_and_policy(self) -> dict:
        mgr = DockerSandboxManager()
        available, info = mgr.is_docker_available()
        image_ok = mgr.image_exists() if available else False
        return {
            "docker_available": available,
            "docker_info": info,
            "sandbox_image": mgr.config.image,
            "image_present": image_ok,
            "config": {
                "network_mode": mgr.config.network_mode,
                "cpu_limit": mgr.config.cpu_limit,
                "memory_limit": mgr.config.memory_limit,
                "pids_limit": mgr.config.pids_limit,
                "timeout_seconds": mgr.config.timeout_seconds,
                "non_root_user": mgr.config.non_root_user,
                "read_only_root": mgr.config.read_only_root,
            },
            "security_policy": get_security_policy(),
        }

    def list_executions(self, user: User, limit: int = 60) -> list[SandboxExecution]:
        stmt = select(SandboxExecution).join(Project, SandboxExecution.project_id == Project.id)
        if user.role != "admin":
            stmt = stmt.where(Project.owner_id == user.id)
        stmt = stmt.order_by(SandboxExecution.created_at.desc()).limit(limit)
        return list(self.db.scalars(stmt).all())


class BenchmarkService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def run_benchmark(
        self,
        *,
        project: Project,
        user: User,
        runs_per_bug: int = 3,
        reviewer_enabled: bool = True,
        provider_override: str | None = None,
    ) -> dict:
        return BenchmarkRunner(self.db).run_suite(
            project=project,
            user_id=user.id,
            runs_per_bug=runs_per_bug,
            reviewer_enabled=reviewer_enabled,
            provider_override=provider_override,
        )

    def list_results(self, batch_id: UUID | None = None, reviewer_enabled: bool | None = None) -> list[BenchmarkRun]:
        stmt = select(BenchmarkRun)
        if batch_id is not None:
            stmt = stmt.where(BenchmarkRun.batch_id == batch_id)
        if reviewer_enabled is not None:
            stmt = stmt.where(BenchmarkRun.reviewer_enabled == reviewer_enabled)
        stmt = stmt.order_by(BenchmarkRun.created_at.desc())
        return list(self.db.scalars(stmt).all())

    def get_metrics(self, batch_id: UUID | None = None) -> dict:
        if batch_id is None:
            # Pick latest batch with reviewer enabled if available, else overall latest
            latest = self.db.scalar(
                select(BenchmarkRun.batch_id)
                .where(BenchmarkRun.reviewer_enabled.is_(True))
                .order_by(BenchmarkRun.created_at.desc())
                .limit(1)
            )
            if latest is None:
                latest = self.db.scalar(
                    select(BenchmarkRun.batch_id).order_by(BenchmarkRun.created_at.desc()).limit(1)
                )
            batch_id = latest

        runs = self.list_results(batch_id=batch_id) if batch_id else []
        summary = compute_benchmark_summary(runs)
        summary["batch_id"] = str(batch_id) if batch_id else None

        # Provide reviewer-enabled vs reviewer-disabled comparison if both exist
        rev_batch = self.db.scalar(
            select(BenchmarkRun.batch_id)
            .where(BenchmarkRun.reviewer_enabled.is_(True))
            .order_by(BenchmarkRun.created_at.desc())
            .limit(1)
        )
        norev_batch = self.db.scalar(
            select(BenchmarkRun.batch_id)
            .where(BenchmarkRun.reviewer_enabled.is_(False))
            .order_by(BenchmarkRun.created_at.desc())
            .limit(1)
        )
        summary["ablation"] = {
            "with_reviewer": compute_benchmark_summary(self.list_results(batch_id=rev_batch)) if rev_batch else None,
            "without_reviewer": compute_benchmark_summary(self.list_results(batch_id=norev_batch)) if norev_batch else None,
        }
        return summary

    def dashboard_analytics(self, user: User) -> dict:
        proj_stmt = select(func.count(Project.id))
        if user.role != "admin":
            proj_stmt = proj_stmt.where(Project.owner_id == user.id)
        total_projects = int(self.db.scalar(proj_stmt) or 0)

        run_stmt = select(AgentRun).join(Project, AgentRun.project_id == Project.id)
        if user.role != "admin":
            run_stmt = run_stmt.where(Project.owner_id == user.id)
        runs = list(self.db.scalars(run_stmt.order_by(AgentRun.created_at.desc())).all())

        total_runs = len(runs)
        resolved = sum(1 for r in runs if r.status == "resolved")
        failed = sum(1 for r in runs if r.status in ("failed", "error"))
        avg_attempts = round(sum(r.patch_attempts_count for r in runs) / total_runs, 2) if total_runs else 0.0
        avg_duration = round(sum(r.duration_seconds for r in runs) / total_runs, 2) if total_runs else 0.0
        resolve_rate = round((resolved / total_runs) * 100.0, 2) if total_runs else 0.0

        return {
            "total_projects": total_projects,
            "total_agent_executions": total_runs,
            "successful_executions": resolved,
            "failed_executions": failed,
            "overall_resolution_rate_pct": resolve_rate,
            "average_patch_attempts": avg_attempts,
            "average_execution_duration_seconds": avg_duration,
            "recent_activity": [
                {
                    "id": str(r.id),
                    "task_description": r.task_description[:120],
                    "status": r.status,
                    "provider_mode": r.provider_mode,
                    "patch_attempts_count": r.patch_attempts_count,
                    "reverts_count": r.reverts_count,
                    "duration_seconds": r.duration_seconds,
                    "created_at": r.created_at.isoformat(),
                }
                for r in runs[:10]
            ],
        }


class TraceService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()

    def get_db_traces(self, run_id: UUID) -> list[AgentTrace]:
        stmt = (
            select(AgentTrace)
            .where(AgentTrace.agent_run_id == run_id)
            .order_by(AgentTrace.sequence_number.asc())
        )
        return list(self.db.scalars(stmt).all())

    def list_trace_files(self) -> list[dict]:
        tdir = self.settings.traces_dir
        if not tdir.exists():
            return []
        out: list[dict] = []
        for path in sorted(tdir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                out.append({
                    "filename": path.name,
                    "run_id": data.get("run_id"),
                    "task_description": data.get("task_description"),
                    "status": data.get("status"),
                    "resolved": data.get("resolved"),
                    "provider_mode": data.get("provider_mode"),
                    "patch_attempts_count": data.get("patch_attempts_count"),
                    "reverts_count": data.get("reverts_count"),
                    "reviewer_rejections_count": data.get("reviewer_rejections_count"),
                    "event_count": len(data.get("events", [])),
                    "size_bytes": path.stat().st_size,
                })
            except Exception:
                continue
        return out

    def read_trace_file(self, filename: str) -> dict:
        if "/" in filename or "\\" in filename or ".." in filename or not filename.endswith(".json"):
            raise HTTPException(status_code=400, detail="Invalid trace filename.")
        target = (self.settings.traces_dir / filename).resolve()
        try:
            target.relative_to(self.settings.traces_dir.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="Trace path denied.") from exc
        if not target.exists():
            raise HTTPException(status_code=404, detail="Trace file not found.")
        return json.loads(target.read_text(encoding="utf-8"))
