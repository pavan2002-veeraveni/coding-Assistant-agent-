"""Read-only repository browsing, inspection, and confined search service."""

from __future__ import annotations

from fastapi import HTTPException

from app.core.config import get_settings
from app.models.entities import Project
from app.repository.path_validator import PathEscapeError, PathValidator, is_protected_test_path
from app.repository.repo_tools import RepoToolkit


class RepositoryService:
    def __init__(self) -> None:
        self.settings = get_settings()

    def _repo_root(self, project: Project):
        base = self.settings.workspace_base_dir.resolve()
        repo = (base / project.repo_name).resolve()
        try:
            repo.relative_to(base)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail="Repository path escapes workspace.") from exc
        if not repo.exists() or not repo.is_dir():
            raise HTTPException(status_code=404, detail=f"Repository '{project.repo_name}' not found.")
        return repo

    def inspect_repo(self, project: Project) -> dict:
        root = self._repo_root(project)
        files = self.list_files(project)
        test_files = [f["path"] for f in files if f["is_protected_test"]]
        py_files = [f["path"] for f in files if f["path"].endswith(".py")]
        return {
            "project_id": str(project.id),
            "repo_name": project.repo_name,
            "total_files": len(files),
            "python_files": len(py_files),
            "test_files": len(test_files),
            "has_pyproject": (root / "pyproject.toml").exists(),
            "has_git": (root / ".git").exists(),
        }

    def list_files(self, project: Project) -> list[dict]:
        root = self._repo_root(project)
        items: list[dict] = []
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            parts = rel.split("/")
            if any(p in (".git", "__pycache__", ".pytest_cache") or p.startswith(".env") for p in parts):
                continue
            items.append({
                "path": rel,
                "name": path.name,
                "size_bytes": path.stat().st_size,
                "is_protected_test": is_protected_test_path(rel),
            })
        return items

    def search_repo(self, project: Project, pattern: str, glob: str = "**/*.py", max_hits: int = 40) -> dict:
        root = self._repo_root(project)
        toolkit = RepoToolkit(root)
        res = toolkit.grep_repo(pattern=pattern, glob=glob, max_hits=max_hits)
        if res.status == "denied":
            raise HTTPException(status_code=403, detail=res.error)
        if res.status == "error":
            raise HTTPException(status_code=400, detail=res.error)
        return res.to_dict()

    def read_file(self, project: Project, rel_path: str, start: int = 1, end: int = 200) -> dict:
        root = self._repo_root(project)
        validator = PathValidator(root)
        try:
            target = validator.validate_path(rel_path, for_write=False)
            if not target.exists() or not target.is_file():
                raise HTTPException(status_code=404, detail=f"File not found: {rel_path}")
            validator.check_file_size(target)
        except PathEscapeError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        raw = target.read_text(encoding="utf-8", errors="replace")
        all_lines = raw.splitlines()
        s = max(1, start)
        e = max(s, min(end, len(all_lines) or 1))
        return {
            "path": rel_path,
            "start": s,
            "end": e,
            "total_lines": len(all_lines),
            "is_protected_test": is_protected_test_path(rel_path),
            "content": "\n".join(all_lines[s - 1 : e]),
        }
