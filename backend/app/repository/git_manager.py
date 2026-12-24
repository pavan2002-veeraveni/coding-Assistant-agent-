"""Isolated workspace snapshot management and targeted Git rollback."""

from __future__ import annotations

import hashlib
import os
import shutil
import stat
import subprocess
from pathlib import Path

from app.repository.path_validator import is_protected_test_path


def _on_rm_error(func, path, exc_info) -> None:
    """Clear Windows read-only attribute (common in .git/objects) and retry unlink."""
    del exc_info
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


class GitManager:
    """Manages disposable workspace copies, checkpoints, integrity checks, and targeted rollbacks."""

    def __init__(self, workspace_root: Path) -> None:
        self.root = workspace_root.resolve()

    @staticmethod
    def create_isolated_copy(source_repo: Path, dest_dir: Path, *, bug_patch_path: Path | None = None) -> Path:
        """Clone/copy source_repo into a fresh disposable directory with an isolated git repo."""
        source = source_repo.resolve()
        if dest_dir.exists():
            shutil.rmtree(dest_dir, onexc=_on_rm_error)
        dest_dir.parent.mkdir(parents=True, exist_ok=True)

        shutil.copytree(
            source,
            dest_dir,
            ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "*.pyc"),
        )

        # Initialize clean isolated git repository inside the disposable snapshot
        GitManager._run_git(dest_dir, ["init", "-q"])
        GitManager._run_git(dest_dir, ["config", "core.autocrlf", "false"])
        GitManager._run_git(dest_dir, ["config", "user.email", "sandbox@topic9.local"])
        GitManager._run_git(dest_dir, ["config", "user.name", "Topic 9 Sandbox"])
        GitManager._run_git(dest_dir, ["add", "."])
        GitManager._run_git(dest_dir, ["commit", "-q", "-m", "baseline"])

        # If benchmarking a seeded bug, apply it and commit as the starting buggy HEAD
        # so agent diffs and rollbacks measure strictly the agent's own edits.
        if bug_patch_path is not None:
            patch_text = bug_patch_path.read_text(encoding="utf-8").replace("\r\n", "\n")
            if not patch_text.endswith("\n"):
                patch_text += "\n"
            proc = subprocess.run(
                ["git", "apply", "--ignore-space-change", "--unidiff-zero", "-"],
                input=patch_text.encode("utf-8"),
                capture_output=True,
                cwd=str(dest_dir),
                timeout=30,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"Failed to apply seeded bug patch {bug_patch_path.name}: {proc.stderr.decode('utf-8', 'replace')[:400]}"
                )
            GitManager._run_git(dest_dir, ["add", "."])
            GitManager._run_git(dest_dir, ["commit", "-q", "-m", f"seeded-bug: {bug_patch_path.stem}"])

        return dest_dir

    @staticmethod
    def cleanup_workspace(dest_dir: Path) -> None:
        if dest_dir.exists():
            shutil.rmtree(dest_dir, onexc=_on_rm_error)

    @staticmethod
    def _run_git(cwd: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )

    def head_commit(self) -> str:
        proc = self._run_git(self.root, ["rev-parse", "--short", "HEAD"])
        return proc.stdout.strip() if proc.returncode == 0 else "unknown"

    def snapshot_protected_hashes(self) -> dict[str, str]:
        """Compute SHA-256 hashes of all protected test files for integrity verification."""
        hashes: dict[str, str] = {}
        for path in sorted(self.root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(self.root).as_posix()
            if ".git/" in rel or rel.startswith(".git") or "__pycache__" in rel:
                continue
            if is_protected_test_path(rel):
                hashes[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
        return hashes

    def verify_protected_integrity(self, baseline_hashes: dict[str, str]) -> tuple[bool, list[str]]:
        """Ensure zero protected test files were added, deleted, or modified."""
        current = self.snapshot_protected_hashes()
        violations: list[str] = []
        for rel, expected_hash in baseline_hashes.items():
            if rel not in current:
                violations.append(f"deleted:{rel}")
            elif current[rel] != expected_hash:
                violations.append(f"modified:{rel}")
        for rel in current:
            if rel not in baseline_hashes:
                violations.append(f"added:{rel}")
        return (len(violations) == 0), violations

    def status_files(self) -> tuple[list[str], list[str]]:
        """Return (tracked_modified_files, untracked_files) relative to HEAD."""
        proc = self._run_git(self.root, ["status", "--porcelain"])
        tracked: list[str] = []
        untracked: list[str] = []
        if proc.returncode != 0:
            return tracked, untracked
        for line in proc.stdout.splitlines():
            if len(line) < 4:
                continue
            code = line[:2]
            rel = line[3:].strip()
            if " -> " in rel:
                rel = rel.split(" -> ", 1)[1].strip()
            if code == "??":
                untracked.append(rel)
            else:
                tracked.append(rel)
        return tracked, untracked

    def diff_stat(self) -> str:
        proc = self._run_git(self.root, ["diff", "--stat"])
        return proc.stdout.strip()

    def unified_diff(self) -> str:
        proc = self._run_git(self.root, ["diff"])
        return proc.stdout

    def revert_attempt_files(self, tracked_files: list[str], untracked_files: list[str] | None = None) -> tuple[bool, str]:
        """Revert ONLY the files belonging to the current patch attempt (no blanket reset)."""
        errors: list[str] = []
        reverted: list[str] = []

        for rel in tracked_files:
            proc = self._run_git(self.root, ["checkout", "HEAD", "--", rel])
            if proc.returncode == 0:
                reverted.append(rel)
            else:
                errors.append(f"{rel}: {proc.stderr.strip()}")

        for rel in untracked_files or []:
            candidate = (self.root / rel).resolve()
            try:
                candidate.relative_to(self.root)
            except ValueError:
                errors.append(f"refused out-of-root delete: {rel}")
                continue
            if candidate.exists() and candidate.is_file():
                candidate.unlink()
                reverted.append(f"removed:{rel}")

        if errors:
            return False, f"Rollback errors: {'; '.join(errors)}"
        return True, f"reverted files: {', '.join(reverted) if reverted else 'none'}"

    def verify_clean_workspace(self) -> tuple[bool, str]:
        tracked, untracked = self.status_files()
        # Ignore pytest cache if created
        untracked_clean = [u for u in untracked if ".pytest_cache" not in u and "__pycache__" not in u]
        if tracked or untracked_clean:
            return False, f"Dirty workspace: tracked={tracked}, untracked={untracked_clean}"
        return True, "clean"
