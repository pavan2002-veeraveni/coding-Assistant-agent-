"""Agent Orchestrator bridging isolated workspaces, CoderAgent, DB persistence, JSON traces, and WebSockets."""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from fastapi import WebSocket
from sqlalchemy.orm import Session

from app.agents.coder_agent import AgentRunResult, CoderAgent, TraceEvent
from app.agents.llm_provider import create_llm_provider
from app.core.config import get_settings
from app.models.entities import (
    AgentRun,
    AgentTrace,
    PatchAttempt,
    Project,
    SandboxExecution,
    TestExecution,
)
from app.repository.git_manager import GitManager
from app.repository.repo_tools import RepoToolkit
from app.sandbox.docker_manager import DockerSandboxManager


class LiveEventBroker:
    """In-memory WebSocket broadcast hub keyed by run_id string."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[WebSocket]] = defaultdict(set)
        self._loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def subscribe(self, run_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self._subscribers[run_id].add(ws)

    def unsubscribe(self, run_id: str, ws: WebSocket) -> None:
        self._subscribers[run_id].discard(ws)

    def publish_threadsafe(self, run_id: str, payload: dict[str, Any]) -> None:
        if self._loop is None or self._loop.is_closed():
            return
        asyncio.run_coroutine_threadsafe(self._broadcast(run_id, payload), self._loop)

    async def _broadcast(self, run_id: str, payload: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in list(self._subscribers.get(run_id, ())):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._subscribers[run_id].discard(ws)


broker = LiveEventBroker()
_cancelled_runs: set[str] = set()


def request_cancel(run_id: str) -> None:
    _cancelled_runs.add(run_id)


def is_run_cancelled(run_id: str) -> bool:
    return run_id in _cancelled_runs


def clear_cancel(run_id: str) -> None:
    _cancelled_runs.discard(run_id)


def _write_trace_json(
    *,
    run: AgentRun,
    project: Project,
    result: AgentRunResult,
    traces_dir: Path,
    file_label: str = "",
) -> Path:
    traces_dir.mkdir(parents=True, exist_ok=True)
    slug = file_label or f"run_{str(run.id)[:8]}"
    out_path = traces_dir / f"{slug}.json"
    doc = {
        "run_id": str(run.id),
        "project_id": str(project.id),
        "repository": project.repo_name,
        "task_description": run.task_description,
        "target_test": run.target_test,
        "provider_mode": result.provider_mode,
        "model_name": result.model_name,
        "reviewer_enabled": result.reviewer_enabled,
        "status": result.status,
        "resolved": result.resolved,
        "patch_attempts_count": result.patch_attempts_count,
        "reviewer_rejections_count": result.reviewer_rejections_count,
        "reverts_count": result.reverts_count,
        "changed_files": result.changed_files,
        "diff_lines_added": result.diff_lines_added,
        "diff_lines_deleted": result.diff_lines_deleted,
        "diff_stat": result.diff_stat,
        "final_diff": result.final_diff,
        "baseline_exit_code": result.baseline_exit_code,
        "final_exit_code": result.final_exit_code,
        "tokens_used": result.tokens_used,
        "estimated_cost_usd": result.estimated_cost_usd,
        "duration_seconds": result.duration_seconds,
        "test_duration_seconds": result.test_duration_seconds,
        "final_diagnosis": result.final_diagnosis,
        "patch_attempts": [
            {
                "proposal_index": a.proposal_index,
                "attempt_number": a.attempt_number,
                "hypothesis": a.hypothesis,
                "changed_files": a.changed_files,
                "lines_added": a.lines_added,
                "lines_deleted": a.lines_deleted,
                "reviewer_decision": a.reviewer_decision,
                "reviewer_reason": a.reviewer_reason,
                "reviewer_risk_level": a.reviewer_risk_level,
                "applied": a.applied,
                "accepted": a.accepted,
                "reverted": a.reverted,
                "status": a.status,
                "test_exit_code": a.test_exit_code,
                "test_duration_seconds": a.test_duration_seconds,
                "unified_diff": a.unified_diff,
            }
            for a in result.patch_attempts
        ],
        "events": [t.to_dict() for t in result.trace_events],
    }
    out_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return out_path


class AgentOrchestrator:
    """Runs CoderAgent inside a disposable workspace and persists every artifact to PostgreSQL."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()

    def execute_run(
        self,
        *,
        run: AgentRun,
        project: Project,
        bug_patch_path: Path | None = None,
        provider_override: str | None = None,
        model_override: str | None = None,
        trace_label: str = "",
        persist_trace_file: bool = True,
    ) -> AgentRunResult:
        run_id_str = str(run.id)
        source_repo = self.settings.workspace_base_dir / project.repo_name
        if not source_repo.exists() or not source_repo.is_dir():
            raise FileNotFoundError(f"Repository '{project.repo_name}' not found inside workspace root.")

        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        self.db.commit()

        snapshot_dir = self.settings.run_workspaces_dir / f"{run_id_str}_{uuid4().hex[:6]}"
        sandbox_mgr = DockerSandboxManager()
        sandbox_records: list[SandboxExecution] = []
        test_records: list[TestExecution] = []

        def on_tool_event(tr: Any) -> None:
            if tr.tool_name == "run_tests":
                meta = tr.metadata
                sbx = SandboxExecution(
                    agent_run_id=run.id,
                    project_id=project.id,
                    container_image=str(meta.get("image", self.settings.sandbox_image)),
                    network_mode=str(meta.get("network_mode", "none")),
                    cpu_limit=float(meta.get("cpu_limit", 1.0)),
                    memory_limit=str(meta.get("memory_limit", "1g")),
                    pids_limit=int(meta.get("pids_limit", 128)),
                    timeout_seconds=self.settings.sandbox_timeout_seconds,
                    read_only_root=bool(meta.get("read_only_root", True)),
                    non_root_user=str(meta.get("non_root_user", "10001:10001")),
                    command=f"pytest -q {tr.inputs.get('target', '')}".strip(),
                    exit_code=meta.get("exit_code"),
                    timed_out=bool(meta.get("timed_out", False)),
                    oom_killed=bool(meta.get("oom_killed", False)),
                    status=str(meta.get("sandbox_status", "completed")),
                    stdout_tail=tr.result[-2000:],
                    stderr_tail=tr.error[-1000:],
                    duration_seconds=float(meta.get("duration_seconds", 0.0)),
                )
                self.db.add(sbx)
                self.db.flush()
                sandbox_records.append(sbx)

                phase = "baseline" if len(test_records) == 0 else "verify"
                tx = TestExecution(
                    agent_run_id=run.id,
                    project_id=project.id,
                    sandbox_execution_id=sbx.id,
                    phase=phase,
                    target=str(tr.inputs.get("target", "")),
                    exit_code=int(meta.get("exit_code", -1)),
                    passed=bool(meta.get("passed", False)),
                    output_tail=tr.result[-3000:],
                    duration_seconds=float(meta.get("duration_seconds", 0.0)),
                )
                self.db.add(tx)
                self.db.flush()
                test_records.append(tx)

        def on_trace(evt: TraceEvent) -> None:
            self.db.add(
                AgentTrace(
                    agent_run_id=run.id,
                    sequence_number=evt.sequence_number,
                    agent_state=evt.agent_state,
                    event_type=evt.event_type,
                    tool_name=evt.tool_name,
                    tool_args=evt.tool_args,
                    tool_output=evt.tool_output,
                    patch_attempt_number=evt.patch_attempt_number,
                    reviewer_decision=evt.reviewer_decision,
                    rollback_status=evt.rollback_status,
                    status=evt.status,
                    duration_ms=evt.duration_ms,
                )
            )
            self.db.commit()
            broker.publish_threadsafe(run_id_str, {"type": "trace", "run_id": run_id_str, "event": evt.to_dict()})

        try:
            GitManager.create_isolated_copy(source_repo, snapshot_dir, bug_patch_path=bug_patch_path)
            toolkit = RepoToolkit(snapshot_dir, sandbox_manager=sandbox_mgr, on_event=on_tool_event)
            provider = create_llm_provider(
                provider_override=provider_override,
                model_override=model_override,
                strict=bool(provider_override),
            )
            agent = CoderAgent(
                toolkit,
                reviewer_enabled=run.reviewer_enabled,
                provider=provider,
                max_patch_attempts=run.max_attempts or self.settings.agent_max_patch_attempts,
                max_reviewer_rejections=self.settings.agent_max_reviewer_rejections,
                max_steps=self.settings.agent_max_steps,
                time_budget_seconds=self.settings.agent_time_budget_seconds,
                on_trace=on_trace,
                is_cancelled=lambda: is_run_cancelled(run_id_str),
            )
            result = agent.run(task_description=run.task_description, target_test=run.target_test)

            # Persist patch attempts
            for att in result.patch_attempts:
                self.db.add(
                    PatchAttempt(
                        agent_run_id=run.id,
                        attempt_number=att.attempt_number,
                        proposal_index=att.proposal_index,
                        hypothesis=att.hypothesis,
                        unified_diff=att.unified_diff,
                        changed_files=att.changed_files,
                        lines_added=att.lines_added,
                        lines_deleted=att.lines_deleted,
                        reviewer_decision=att.reviewer_decision,
                        reviewer_reason=att.reviewer_reason,
                        reviewer_risk_level=att.reviewer_risk_level,
                        reviewer_suggestions=att.reviewer_suggestions,
                        applied=att.applied,
                        accepted=att.accepted,
                        reverted=att.reverted,
                        status=att.status,
                        error_detail=att.error_detail,
                    )
                )

            trace_rel = ""
            if persist_trace_file:
                trace_path = _write_trace_json(
                    run=run,
                    project=project,
                    result=result,
                    traces_dir=self.settings.traces_dir,
                    file_label=trace_label,
                )
                trace_rel = trace_path.relative_to(self.settings.project_root).as_posix()

            run.status = result.status
            run.provider_mode = result.provider_mode
            run.model_name = result.model_name
            run.patch_attempts_count = result.patch_attempts_count
            run.reviewer_rejections_count = result.reviewer_rejections_count
            run.reverts_count = result.reverts_count
            run.changed_files = result.changed_files
            run.diff_lines_added = result.diff_lines_added
            run.diff_lines_deleted = result.diff_lines_deleted
            run.final_diff = result.final_diff
            run.final_diagnosis = result.final_diagnosis
            run.tokens_used = result.tokens_used
            run.estimated_cost_usd = result.estimated_cost_usd
            run.duration_seconds = result.duration_seconds
            run.trace_file_path = trace_rel
            run.completed_at = datetime.now(timezone.utc)
            self.db.commit()

            broker.publish_threadsafe(
                run_id_str,
                {
                    "type": "completed",
                    "run_id": run_id_str,
                    "status": result.status,
                    "resolved": result.resolved,
                    "final_diagnosis": result.final_diagnosis,
                },
            )
            return result
        except Exception as exc:
            run.status = "error"
            run.final_diagnosis = f"Orchestrator error: {exc}"
            run.completed_at = datetime.now(timezone.utc)
            self.db.commit()
            raise
        finally:
            clear_cancel(run_id_str)
            GitManager.cleanup_workspace(snapshot_dir)
