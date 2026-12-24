"""Executes the 5-bug x 3-run (15 total) benchmark suite inside the Docker sandbox."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.orchestrator import AgentOrchestrator
from app.benchmark.bug_seeder import load_benchmark_config
from app.benchmark.metrics import compute_benchmark_summary
from app.core.config import get_settings
from app.models.entities import (
    AgentRun,
    BenchmarkMetric,
    BenchmarkRun,
    BugTask,
    Project,
)


class BenchmarkRunner:
    """Runs seeded bug benchmarks end-to-end against real Docker sandboxes and persists metrics."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()
        self.orchestrator = AgentOrchestrator(db)

    def run_suite(
        self,
        *,
        project: Project,
        user_id: UUID | None = None,
        runs_per_bug: int = 3,
        reviewer_enabled: bool = True,
        provider_override: str | None = None,
        save_example_traces: bool = True,
    ) -> dict[str, Any]:
        _, _, specs = load_benchmark_config()
        batch_id = uuid4()
        created_runs: list[BenchmarkRun] = []

        # Ensure BugTask rows exist for this project
        bug_map: dict[str, BugTask] = {}
        for spec in specs:
            task = self.db.scalar(
                select(BugTask).where(
                    BugTask.project_id == project.id,
                    BugTask.bug_key == spec.bug_key,
                )
            )
            if task is None:
                task = BugTask(
                    project_id=project.id,
                    bug_key=spec.bug_key,
                    category=spec.category,
                    title=spec.title,
                    description=spec.description,
                    difficulty=spec.difficulty,
                    target_test=spec.target_test,
                    bug_patch_path=spec.bug_patch_rel,
                    expected_behavior=spec.expected_behavior,
                    is_seed=True,
                )
                self.db.add(task)
                self.db.flush()
            bug_map[spec.bug_key] = task
        self.db.commit()

        for spec in specs:
            bug_task = bug_map[spec.bug_key]
            for run_number in range(1, runs_per_bug + 1):
                agent_run = AgentRun(
                    project_id=project.id,
                    bug_task_id=bug_task.id,
                    triggered_by_id=user_id,
                    task_description=f"[Benchmark {spec.category} #{run_number}] Make failing tests in {spec.target_test} pass. {spec.title}",
                    target_test=spec.target_test,
                    status="pending",
                    provider_mode=provider_override or self.settings.llm_provider,
                    model_name=self.settings.llm_model,
                    reviewer_enabled=reviewer_enabled,
                    max_attempts=self.settings.agent_max_patch_attempts,
                    is_seed=False,
                )
                self.db.add(agent_run)
                self.db.commit()

                # Save clean canonical traces for run_number == 1 (all 5 bugs -> 5+ rich traces!)
                trace_label = ""
                persist_file = False
                if save_example_traces and run_number == 1:
                    suffix = "rev" if reviewer_enabled else "norev"
                    trace_label = f"bench_{spec.bug_key}_{suffix}"
                    persist_file = True

                result = self.orchestrator.execute_run(
                    run=agent_run,
                    project=project,
                    bug_patch_path=spec.bug_patch_path,
                    provider_override=provider_override,
                    trace_label=trace_label,
                    persist_trace_file=persist_file,
                )

                changed_lines = result.diff_lines_added + result.diff_lines_deleted
                bm_run = BenchmarkRun(
                    batch_id=batch_id,
                    bug_task_id=bug_task.id,
                    agent_run_id=agent_run.id,
                    bug_category=spec.category,
                    run_number=run_number,
                    reviewer_enabled=reviewer_enabled,
                    provider_mode=result.provider_mode,
                    resolved=result.resolved,
                    patch_attempts=result.patch_attempts_count,
                    reviewer_rejections=result.reviewer_rejections_count,
                    reverted_patches=result.reverts_count,
                    changed_files=result.changed_files,
                    changed_lines=changed_lines,
                    test_duration_seconds=result.test_duration_seconds,
                    total_duration_seconds=result.duration_seconds,
                    tokens_used=result.tokens_used,
                    estimated_cost_usd=result.estimated_cost_usd,
                    failure_diagnosis="" if result.resolved else result.final_diagnosis,
                    is_seed=False,
                )
                self.db.add(bm_run)
                self.db.flush()

                metric = BenchmarkMetric(
                    benchmark_run_id=bm_run.id,
                    batch_id=batch_id,
                    resolve_score=1.0 if result.resolved else 0.0,
                    edits_count=result.patch_attempts_count,
                    diff_size=changed_lines,
                    wasted_test_cycles_avoided=result.reviewer_rejections_count if reviewer_enabled else 0,
                    cost_usd=result.estimated_cost_usd,
                    execution_time_seconds=result.duration_seconds,
                    test_time_seconds=result.test_duration_seconds,
                )
                self.db.add(metric)
                self.db.commit()
                created_runs.append(bm_run)

        summary = compute_benchmark_summary(created_runs)
        summary["batch_id"] = str(batch_id)
        summary["reviewer_enabled"] = reviewer_enabled
        return summary
