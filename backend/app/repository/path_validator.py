"""Central path validation and repository confinement security controls."""

from __future__ import annotations

import fnmatch
from pathlib import Path, PurePosixPath
from typing import Iterable


class PathEscapeError(PermissionError):
    """Raised when a path escapes the assigned workspace or hits a denied location."""

    def __init__(self, message: str, requested: str = "", reason: str = "path_escape") -> None:
        super().__init__(message)
        self.requested = requested
        self.reason = reason


PROTECTED_TEST_PATTERNS: tuple[str, ...] = (
    "tests/*",
    "tests/**/*",
    "test_*.py",
    "**/test_*.py",
    "*_test.py",
    "**/*_test.py",
    "conftest.py",
    "**/conftest.py",
    "pyproject.toml",
    "pytest.ini",
)

DENIED_READ_SEGMENTS: frozenset[str] = frozenset({
    ".git",
    ".env",
    ".env.local",
    ".env.production",
    "expected_results",
    "__pycache__",
})

MAX_FILE_BYTES = 1_048_576  # 1 MB
MAX_OUTPUT_CHARS = 65_536   # 64 KB
MAX_PATCH_BYTES = 65_536    # 64 KB
MAX_PATCH_FILES = 5
MAX_PATCH_LINES = 120


def normalize_posix_rel(raw: str) -> str:
    """Normalize a relative path string into POSIX form without leading ./"""
    cleaned = raw.replace("\\", "/").strip()
    if cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def is_protected_test_path(rel_path: str) -> bool:
    """Return True if rel_path points to a protected test or test-config file."""
    norm = normalize_posix_rel(rel_path)
    if not norm:
        return False
    p = PurePosixPath(norm)
    parts = p.parts
    if "tests" in parts or "test" in parts:
        return True
    name = p.name
    for pat in PROTECTED_TEST_PATTERNS:
        if fnmatch.fnmatch(norm, pat) or fnmatch.fnmatch(name, pat):
            return True
    return False


class PathValidator:
    """Confines every repository read, search, test target, and patch write to workspace_root."""

    def __init__(
        self,
        workspace_root: Path,
        max_file_bytes: int = MAX_FILE_BYTES,
        max_output_chars: int = MAX_OUTPUT_CHARS,
    ) -> None:
        self.root = workspace_root.resolve()
        if not self.root.exists() or not self.root.is_dir():
            raise ValueError(f"Workspace root does not exist or is not a directory: {workspace_root}")
        self.max_file_bytes = max_file_bytes
        self.max_output_chars = max_output_chars

    def validate_path(self, rel_path: str, *, allow_root: bool = False, for_write: bool = False) -> Path:
        """Resolve rel_path and reject escapes, symlinks leaving root, or forbidden segments."""
        if raw_has_null := ("\x00" in rel_path):
            raise PathEscapeError(f"Null byte rejected in path: {rel_path!r}", rel_path, "null_byte")
        del raw_has_null

        cleaned = rel_path.replace("\\", "/").strip()
        if not cleaned:
            if allow_root:
                return self.root
            raise PathEscapeError("Empty path is not allowed.", rel_path, "empty_path")

        # Reject obvious absolute paths (POSIX or Windows drive/UNC)
        candidate_raw = Path(cleaned)
        if candidate_raw.is_absolute() or (len(cleaned) >= 2 and cleaned[1] == ":"):
            # Allow only if resolved path genuinely resides inside root (never on writes to arbitrary paths)
            resolved_abs = candidate_raw.resolve()
            if not self._is_within_root(resolved_abs):
                raise PathEscapeError(
                    f"Absolute path escapes workspace: {rel_path}", rel_path, "absolute_escape"
                )
            target = resolved_abs
        else:
            joined = self.root / cleaned
            # Check symlink target explicitly before accepting
            if joined.is_symlink():
                symlink_target = joined.resolve()
                if not self._is_within_root(symlink_target):
                    raise PathEscapeError(
                        f"Symlink escapes workspace: {rel_path}", rel_path, "symlink_escape"
                    )
            target = joined.resolve()

        if not self._is_within_root(target):
            raise PathEscapeError(
                f"Path escapes workspace root: {rel_path}", rel_path, "traversal_escape"
            )

        if target == self.root and not allow_root:
            raise PathEscapeError("Path resolves to workspace root directory.", rel_path, "root_target")

        # Check every relative path component against denied sensitive segments
        rel_resolved = target.relative_to(self.root)
        for part in rel_resolved.parts:
            if part in DENIED_READ_SEGMENTS or part.startswith(".env"):
                raise PathEscapeError(
                    f"Access to restricted path segment denied: {part}", rel_path, "restricted_segment"
                )

        # Also check intermediate symlinks along the path
        cursor = self.root
        for part in rel_resolved.parts:
            cursor = cursor / part
            if cursor.is_symlink():
                resolved_link = cursor.resolve()
                if not self._is_within_root(resolved_link):
                    raise PathEscapeError(
                        f"Intermediate symlink escapes workspace: {rel_path}", rel_path, "symlink_escape"
                    )

        if for_write:
            rel_posix = rel_resolved.as_posix()
            if is_protected_test_path(rel_posix):
                raise PathEscapeError(
                    f"Modification of protected test file denied: {rel_posix}",
                    rel_posix,
                    "protected_test_file",
                )

        return target

    def validate_glob(self, pattern: str) -> str:
        """Reject unsafe glob patterns attempting traversal or absolute matching."""
        cleaned = pattern.replace("\\", "/").strip()
        if not cleaned:
            return "**/*.py"
        if "\x00" in cleaned:
            raise PathEscapeError("Null byte rejected in glob pattern.", pattern, "null_byte")
        if cleaned.startswith("/") or (len(cleaned) >= 2 and cleaned[1] == ":"):
            raise PathEscapeError(f"Absolute glob pattern denied: {pattern}", pattern, "absolute_glob")
        parts = cleaned.split("/")
        if ".." in parts:
            raise PathEscapeError(f"Parent traversal in glob pattern denied: {pattern}", pattern, "traversal_glob")
        return cleaned

    def validate_test_target(self, target: str) -> str:
        """Validate optional pytest target (may include ::TestClass::test_fn)."""
        cleaned = target.strip()
        if not cleaned:
            return ""
        path_part = cleaned.split("::", 1)[0]
        resolved = self.validate_path(path_part, allow_root=False, for_write=False)
        rel_posix = resolved.relative_to(self.root).as_posix()
        if "::" in cleaned:
            node_suffix = cleaned.split("::", 1)[1]
            # Restrict node selector characters to safe identifier chars
            for ch in node_suffix:
                if not (ch.isalnum() or ch in "_-:.[], "):
                    raise PathEscapeError(
                        f"Invalid character in pytest node selector: {target}", target, "invalid_target"
                    )
            return f"{rel_posix}::{node_suffix}"
        return rel_posix

    def validate_patch_paths(self, touched_files: Iterable[str]) -> list[str]:
        """Validate all destination paths referenced in a unified diff."""
        validated: list[str] = []
        for raw_path in touched_files:
            if raw_path in ("/dev/null", "dev/null"):
                continue
            resolved = self.validate_path(raw_path, allow_root=False, for_write=True)
            validated.append(resolved.relative_to(self.root).as_posix())
        return validated

    def check_file_size(self, path: Path) -> None:
        size = path.stat().st_size
        if size > self.max_file_bytes:
            raise PathEscapeError(
                f"File exceeds maximum readable size ({size} > {self.max_file_bytes} bytes).",
                str(path.name),
                "file_too_large",
            )

    def truncate_output(self, text: str) -> str:
        if len(text) <= self.max_output_chars:
            return text
        return text[: self.max_output_chars] + f"\n... [truncated {len(text) - self.max_output_chars} chars]"

    def _is_within_root(self, candidate: Path) -> bool:
        try:
            candidate.relative_to(self.root)
            return True
        except ValueError:
            return False
