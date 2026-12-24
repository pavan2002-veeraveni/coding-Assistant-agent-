"""Sandboxed pytest runner wrapper."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.repository.repo_tools import RepoToolkit, ToolResult


@dataclass
class TestRunOutcome:
    exit_code: int
    passed: bool
    output_tail: str
    duration_seconds: float
    sandbox_status: str
    timed_out: bool
    oom_killed: bool
    container_name: str
    error: str
    tool_result: ToolResult


class TestRunner:
    """Executes pytest through the confined RepoToolkit Docker sandbox."""

    def __init__(self, toolkit: RepoToolkit) -> None:
        self.toolkit = toolkit

    def run(self, target: str = "") -> TestRunOutcome:
        tr = self.toolkit.run_tests(target=target)
        meta = tr.metadata
        return TestRunOutcome(
            exit_code=int(meta.get("exit_code", -1)),
            passed=bool(meta.get("passed", False)),
            output_tail=tr.result,
            duration_seconds=float(meta.get("duration_seconds", tr.duration_ms / 1000.0)),
            sandbox_status=str(meta.get("sandbox_status", "error")),
            timed_out=bool(meta.get("timed_out", False)),
            oom_killed=bool(meta.get("oom_killed", False)),
            container_name=str(meta.get("container_name", "")),
            error=tr.error,
            tool_result=tr,
        )

    @staticmethod
    def workspace_root(toolkit: RepoToolkit) -> Path:
        return toolkit.root
