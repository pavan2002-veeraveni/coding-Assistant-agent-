"""Unified diff parsing, validation, and safe application."""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from app.repository.path_validator import (
    MAX_PATCH_BYTES,
    MAX_PATCH_FILES,
    MAX_PATCH_LINES,
    PathEscapeError,
    PathValidator,
    is_protected_test_path,
    normalize_posix_rel,
)


@dataclass
class ParsedDiff:
    files: list[str] = field(default_factory=list)
    added_lines: int = 0
    deleted_lines: int = 0
    hunks: int = 0
    added_content: list[str] = field(default_factory=list)
    deleted_content: list[str] = field(default_factory=list)

    @property
    def total_changed_lines(self) -> int:
        return self.added_lines + self.deleted_lines


@dataclass
class PatchValidationResult:
    valid: bool
    reason: str = ""
    error_code: str = ""
    parsed: ParsedDiff = field(default_factory=ParsedDiff)


def parse_unified_diff(diff_text: str) -> ParsedDiff:
    """Extract touched files, hunk count, and added/deleted line counts from a unified diff."""
    parsed = ParsedDiff()
    seen_files: set[str] = set()

    for line in diff_text.splitlines():
        if line.startswith("--- ") or line.startswith("+++ "):
            raw = line[4:].strip().split("\t", 1)[0]
            if raw == "/dev/null":
                continue
            if raw.startswith("a/") or raw.startswith("b/"):
                raw = raw[2:]
            norm = normalize_posix_rel(raw)
            if norm and norm not in seen_files:
                seen_files.add(norm)
                parsed.files.append(norm)
        elif line.startswith("diff --git "):
            match = re.match(r"^diff --git a/(.+?) b/(.+?)$", line)
            if match:
                for grp in (match.group(1), match.group(2)):
                    norm = normalize_posix_rel(grp)
                    if norm and norm not in seen_files:
                        seen_files.add(norm)
                        parsed.files.append(norm)
        elif line.startswith("@@ "):
            parsed.hunks += 1
        elif line.startswith("+") and not line.startswith("+++"):
            parsed.added_lines += 1
            parsed.added_content.append(line[1:])
        elif line.startswith("-") and not line.startswith("---"):
            parsed.deleted_lines += 1
            parsed.deleted_content.append(line[1:])

    return parsed


class PatchManager:
    """Validates and applies minimal unified-diff patches inside a confined workspace."""

    def __init__(
        self,
        workspace_root: Path,
        validator: PathValidator | None = None,
        max_files: int = MAX_PATCH_FILES,
        max_changed_lines: int = MAX_PATCH_LINES,
    ) -> None:
        self.root = workspace_root.resolve()
        self.validator = validator or PathValidator(self.root)
        self.max_files = max_files
        self.max_changed_lines = max_changed_lines

    def validate_diff(self, diff_text: str) -> PatchValidationResult:
        if not diff_text or not diff_text.strip():
            return PatchValidationResult(False, "Empty diff provided.", "PATCH_INVALID")

        if len(diff_text.encode("utf-8")) > MAX_PATCH_BYTES:
            return PatchValidationResult(
                False, f"Patch exceeds {MAX_PATCH_BYTES} byte limit.", "PATCH_TOO_LARGE"
            )

        normalized_diff = diff_text.replace("\r\n", "\n")
        if not normalized_diff.endswith("\n"):
            normalized_diff += "\n"

        parsed = parse_unified_diff(normalized_diff)
        if not parsed.files or parsed.hunks == 0:
            return PatchValidationResult(
                False,
                "Diff must contain valid unified diff file headers (---/+++) and at least one @@ hunk.",
                "PATCH_INVALID",
                parsed,
            )

        if len(parsed.files) > self.max_files:
            return PatchValidationResult(
                False,
                f"Patch touches {len(parsed.files)} files (limit {self.max_files}). Keep diffs minimal.",
                "PATCH_TOO_BROAD",
                parsed,
            )

        if parsed.total_changed_lines > self.max_changed_lines:
            return PatchValidationResult(
                False,
                f"Patch changes {parsed.total_changed_lines} lines (limit {self.max_changed_lines}).",
                "PATCH_TOO_LARGE",
                parsed,
            )

        # Reject binary/mode/symlink changes in diffs
        for line in normalized_diff.splitlines():
            if line.startswith("GIT binary patch") or line.startswith("new file mode 120000"):
                return PatchValidationResult(
                    False, "Binary or symlink patches are forbidden.", "PATCH_FORBIDDEN", parsed
                )

        # Validate every destination path & block protected test files
        for rel in parsed.files:
            if is_protected_test_path(rel):
                return PatchValidationResult(
                    False,
                    f"Modification of protected test file is forbidden: {rel}",
                    "PROTECTED_FILE_MODIFIED",
                    parsed,
                )
        try:
            self.validator.validate_patch_paths(parsed.files)
        except PathEscapeError as exc:
            return PatchValidationResult(False, str(exc), "PATH_ESCAPE_DENIED", parsed)

        # Dry-run with git apply --check
        proc = subprocess.run(
            ["git", "apply", "--check", "--ignore-space-change", "--unidiff-zero", "-"],
            input=normalized_diff.encode("utf-8"),
            capture_output=True,
            cwd=str(self.root),
            timeout=30,
        )
        if proc.returncode != 0:
            stderr = (proc.stderr.decode("utf-8", "replace") or proc.stdout.decode("utf-8", "replace") or "git apply --check failed").strip()[:600]
            return PatchValidationResult(False, f"Patch conflict: {stderr}", "PATCH_CONFLICT", parsed)

        return PatchValidationResult(True, "Patch validated.", "", parsed)

    def apply_diff(self, diff_text: str) -> tuple[bool, str, ParsedDiff]:
        normalized_diff = diff_text.replace("\r\n", "\n")
        if not normalized_diff.endswith("\n"):
            normalized_diff += "\n"

        validation = self.validate_diff(normalized_diff)
        if not validation.valid:
            return False, f"{validation.error_code}: {validation.reason}", validation.parsed

        proc = subprocess.run(
            ["git", "apply", "--ignore-space-change", "--unidiff-zero", "-"],
            input=normalized_diff.encode("utf-8"),
            capture_output=True,
            cwd=str(self.root),
            timeout=30,
        )
        if proc.returncode != 0:
            stderr = (proc.stderr.decode("utf-8", "replace") or proc.stdout.decode("utf-8", "replace") or "git apply failed").strip()[:600]
            return False, f"PATCH_CONFLICT: {stderr}", validation.parsed

        return True, "patch applied", validation.parsed
