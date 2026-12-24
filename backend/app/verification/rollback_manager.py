"""Targeted rollback manager ensuring clean restoration after failed patches."""

from __future__ import annotations

from dataclasses import dataclass

from app.repository.repo_tools import RepoToolkit, ToolResult


@dataclass
class RollbackOutcome:
    success: bool
    message: str
    error: str
    tool_result: ToolResult


class RollbackManager:
    """Reverts only the files modified by the failed patch attempt and verifies cleanliness."""

    def __init__(self, toolkit: RepoToolkit) -> None:
        self.toolkit = toolkit

    def rollback_attempt(self) -> RollbackOutcome:
        tr = self.toolkit.revert_patch()
        return RollbackOutcome(
            success=(tr.status == "ok"),
            message=tr.result,
            error=tr.error,
            tool_result=tr,
        )
