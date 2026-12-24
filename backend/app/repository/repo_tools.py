"""Mandatory path-scoped repository tools for the Topic 9 Coding Assistant.

Required tool functions:
  - grep_repo(pattern, glob="**/*.py", max_hits=40)
  - read_span(path, start=1, end=120)
  - apply_patch(diff)
  - run_tests(target="")
  - revert_patch()

Every operation validates paths against the assigned workspace root, enforces
output/file size limits, protects test files from edits, and returns structured
ToolResult records suitable for audit tracing.
"""

from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable

from app.repository.git_manager import GitManager
from app.repository.patch_manager import PatchManager
from app.repository.path_validator import PathEscapeError, PathValidator
from app.sandbox.docker_manager import DockerSandboxManager, SandboxRunResult

DEFAULT_ROOT = Path(__file__).resolve().parents[3] / "workspace" / "sample-python-repository"


@dataclass
class ToolResult:
    tool_name: str
    status: str  # "ok" | "denied" | "error"
    inputs: dict[str, Any] = field(default_factory=dict)
    result: str = ""
    error: str = ""
    duration_ms: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class RepoToolkit:
    """Workspace-scoped repository tool executor with audit hooks."""

    def __init__(
        self,
        workspace_root: Path,
        sandbox_manager: DockerSandboxManager | None = None,
        on_event: Callable[[ToolResult], None] | None = None,
    ) -> None:
        self.root = workspace_root.resolve()
        self.validator = PathValidator(self.root)
        self.patch_manager = PatchManager(self.root, validator=self.validator)
        self.git = GitManager(self.root)
        self.sandbox = sandbox_manager or DockerSandboxManager()
        self.on_event = on_event
        self.protected_hashes = self.git.snapshot_protected_hashes()
        self._last_attempt_tracked: list[str] = []
        self._last_attempt_untracked: list[str] = []
        self._last_sandbox_result: SandboxRunResult | None = None

    def _emit(self, res: ToolResult) -> ToolResult:
        if self.on_event is not None:
            self.on_event(res)
        return res

    def grep_repo(self, pattern: str, glob: str = "**/*.py", max_hits: int = 40) -> ToolResult:
        t0 = time.perf_counter()
        bounded_hits = max(1, min(int(max_hits), 200))
        inputs = {"pattern": pattern, "glob": glob, "max_hits": bounded_hits}
        try:
            safe_glob = self.validator.validate_glob(glob)
            rx = re.compile(pattern)
        except PathEscapeError as exc:
            return self._emit(
                ToolResult(
                    tool_name="grep_repo",
                    status="denied",
                    inputs=inputs,
                    error=str(exc),
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    metadata={"reason": exc.reason},
                )
            )
        except re.error as exc:
            return self._emit(
                ToolResult(
                    tool_name="grep_repo",
                    status="error",
                    inputs=inputs,
                    error=f"Invalid regex pattern: {exc}",
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                )
            )

        hits: list[str] = []
        for path in sorted(self.root.glob(safe_glob)):
            if not path.is_file():
                continue
            try:
                rel = path.relative_to(self.root).as_posix()
                validated = self.validator.validate_path(rel, for_write=False)
                self.validator.check_file_size(validated)
            except PathEscapeError:
                continue
            try:
                content = validated.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for line_no, line in enumerate(content.splitlines(), 1):
                if rx.search(line):
                    hits.append(f"{rel}:{line_no}: {line.strip()[:140]}")
                    if len(hits) >= bounded_hits:
                        break
            if len(hits) >= bounded_hits:
                break

        out = self.validator.truncate_output("\n".join(hits) if hits else "no matches")
        return self._emit(
            ToolResult(
                tool_name="grep_repo",
                status="ok",
                inputs=inputs,
                result=out,
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                metadata={"hit_count": len(hits)},
            )
        )

    def read_span(self, path: str, start: int = 1, end: int = 120) -> ToolResult:
        t0 = time.perf_counter()
        s_line = max(1, int(start))
        e_line = max(s_line, min(int(end), s_line + 400))
        inputs = {"path": path, "start": s_line, "end": e_line}
        try:
            target = self.validator.validate_path(path, for_write=False)
            if not target.exists() or not target.is_file():
                return self._emit(
                    ToolResult(
                        tool_name="read_span",
                        status="error",
                        inputs=inputs,
                        error=f"File not found: {path}",
                        duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    )
                )
            self.validator.check_file_size(target)
            lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
            selected = lines[s_line - 1 : e_line]
            formatted = "\n".join(f"{idx}: {line}" for idx, line in enumerate(selected, s_line))
            return self._emit(
                ToolResult(
                    tool_name="read_span",
                    status="ok",
                    inputs=inputs,
                    result=self.validator.truncate_output(formatted),
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    metadata={"total_lines": len(lines)},
                )
            )
        except PathEscapeError as exc:
            return self._emit(
                ToolResult(
                    tool_name="read_span",
                    status="denied",
                    inputs=inputs,
                    error=str(exc),
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    metadata={"reason": exc.reason},
                )
            )

    def apply_patch(self, diff: str) -> ToolResult:
        t0 = time.perf_counter()
        inputs = {"diff_bytes": len(diff.encode("utf-8")), "diff_preview": diff[:400]}
        before_tracked, before_untracked = self.git.status_files()
        ok, message, parsed = self.patch_manager.apply_diff(diff)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        if not ok:
            status = "denied" if (
                message.startswith("PATH_ESCAPE_DENIED")
                or message.startswith("PROTECTED_FILE_MODIFIED")
                or message.startswith("PATCH_FORBIDDEN")
            ) else "error"
            return self._emit(
                ToolResult(
                    tool_name="apply_patch",
                    status=status,
                    inputs=inputs,
                    error=message,
                    duration_ms=elapsed_ms,
                    metadata={
                        "files": parsed.files,
                        "added_lines": parsed.added_lines,
                        "deleted_lines": parsed.deleted_lines,
                    },
                )
            )

        after_tracked, after_untracked = self.git.status_files()
        self._last_attempt_tracked = sorted(set(after_tracked) - set(before_tracked)) or parsed.files
        self._last_attempt_untracked = sorted(set(after_untracked) - set(before_untracked))

        integrity_ok, violations = self.git.verify_protected_integrity(self.protected_hashes)
        if not integrity_ok:
            self.git.revert_attempt_files(self._last_attempt_tracked, self._last_attempt_untracked)
            return self._emit(
                ToolResult(
                    tool_name="apply_patch",
                    status="denied",
                    inputs=inputs,
                    error=f"PROTECTED_FILE_MODIFIED: {violations}",
                    duration_ms=elapsed_ms,
                    metadata={"violations": violations},
                )
            )

        return self._emit(
            ToolResult(
                tool_name="apply_patch",
                status="ok",
                inputs=inputs,
                result=message,
                duration_ms=elapsed_ms,
                metadata={
                    "files": parsed.files,
                    "added_lines": parsed.added_lines,
                    "deleted_lines": parsed.deleted_lines,
                    "total_changed_lines": parsed.total_changed_lines,
                },
            )
        )

    def run_tests(self, target: str = "") -> ToolResult:
        t0 = time.perf_counter()
        inputs = {"target": target}
        try:
            safe_target = self.validator.validate_test_target(target)
        except PathEscapeError as exc:
            return self._emit(
                ToolResult(
                    tool_name="run_tests",
                    status="denied",
                    inputs=inputs,
                    error=str(exc),
                    duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                    metadata={"reason": exc.reason},
                )
            )

        sbx = self.sandbox.run_pytest(self.root, target=safe_target)
        self._last_sandbox_result = sbx
        tail = sbx.combined_output[-3000:]
        result_str = f"exit={sbx.exit_code}\n{tail}"
        status = "ok" if sbx.status == "completed" else "error"
        return self._emit(
            ToolResult(
                tool_name="run_tests",
                status=status,
                inputs=inputs,
                result=result_str,
                error=sbx.error_detail if status != "ok" else "",
                duration_ms=round((time.perf_counter() - t0) * 1000, 2),
                metadata={
                    "exit_code": sbx.exit_code,
                    "passed": sbx.exit_code == 0 and sbx.status == "completed",
                    "duration_seconds": sbx.duration_seconds,
                    "sandbox_status": sbx.status,
                    "timed_out": sbx.timed_out,
                    "oom_killed": sbx.oom_killed,
                    "container_name": sbx.container_name,
                    "network_mode": self.sandbox.config.network_mode,
                    "cpu_limit": self.sandbox.config.cpu_limit,
                    "memory_limit": self.sandbox.config.memory_limit,
                    "pids_limit": self.sandbox.config.pids_limit,
                    "non_root_user": self.sandbox.config.non_root_user,
                    "read_only_root": self.sandbox.config.read_only_root,
                    "image": self.sandbox.config.image,
                },
            )
        )

    def revert_patch(self) -> ToolResult:
        t0 = time.perf_counter()
        tracked, untracked = self.git.status_files()
        target_tracked = sorted(set(self._last_attempt_tracked) | set(tracked))
        target_untracked = sorted(set(self._last_attempt_untracked))
        ok, msg = self.git.revert_attempt_files(target_tracked, target_untracked)
        self._last_attempt_tracked = []
        self._last_attempt_untracked = []
        clean_ok, clean_msg = self.git.verify_clean_workspace()
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        if not ok or not clean_ok:
            return self._emit(
                ToolResult(
                    tool_name="revert_patch",
                    status="error",
                    inputs={},
                    result=msg,
                    error=clean_msg if not clean_ok else msg,
                    duration_ms=elapsed_ms,
                )
            )
        return self._emit(
            ToolResult(
                tool_name="revert_patch",
                status="ok",
                inputs={},
                result=f"workspace reverted ({msg})",
                duration_ms=elapsed_ms,
            )
        )


# ---------------------------------------------------------------------------
# Module-level functional API matching the Topic 9 assessment signature
# ---------------------------------------------------------------------------
_default_toolkit: RepoToolkit | None = None


def _get_default_toolkit() -> RepoToolkit:
    global _default_toolkit
    if _default_toolkit is None:
        _default_toolkit = RepoToolkit(DEFAULT_ROOT)
    return _default_toolkit


def grep_repo(pattern: str, glob: str = "**/*.py", max_hits: int = 40) -> str:
    res = _get_default_toolkit().grep_repo(pattern=pattern, glob=glob, max_hits=max_hits)
    return res.result if res.status == "ok" else f"{res.status}: {res.error}"


def read_span(path: str, start: int = 1, end: int = 120) -> str:
    res = _get_default_toolkit().read_span(path=path, start=start, end=end)
    return res.result if res.status == "ok" else f"{res.status}: {res.error}"


def apply_patch(diff: str) -> str:
    res = _get_default_toolkit().apply_patch(diff=diff)
    return res.result if res.status == "ok" else f"{res.status}: {res.error}"


def run_tests(target: str = "") -> str:
    res = _get_default_toolkit().run_tests(target=target)
    return res.result if res.status == "ok" else f"{res.status}: {res.error}"


def revert_patch() -> str:
    res = _get_default_toolkit().revert_patch()
    return res.result if res.status == "ok" else f"{res.status}: {res.error}"
