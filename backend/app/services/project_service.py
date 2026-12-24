"""Project CRUD and authorization service."""

from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import BugTask, Project, User


class ProjectService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.settings = get_settings()

    def list_available_repos(self) -> list[str]:
        base = self.settings.workspace_base_dir
        if not base.exists():
            return []
        return sorted(p.name for p in base.iterdir() if p.is_dir() and not p.name.startswith("."))

    def list_projects(self, user: User) -> list[Project]:
        stmt = select(Project).order_by(Project.created_at.desc())
        if user.role != "admin":
            stmt = stmt.where(Project.owner_id == user.id)
        return list(self.db.scalars(stmt).all())

    def get_project(self, project_id: UUID, user: User) -> Project:
        project = self.db.get(Project, project_id)
        if project is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
        if user.role != "admin" and project.owner_id != user.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to this project.")
        return project

    def create_project(
        self,
        *,
        user: User,
        name: str,
        description: str,
        repo_name: str,
        default_test_target: str = "",
        language: str = "python",
    ) -> Project:
        if "/" in repo_name or "\\" in repo_name or ".." in repo_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid repo_name. Provide only the logical repository name inside workspace/.",
            )
        repo_path = (self.settings.workspace_base_dir / repo_name).resolve()
        try:
            repo_path.relative_to(self.settings.workspace_base_dir.resolve())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Repository escapes workspace root.") from exc
        if not repo_path.exists() or not repo_path.is_dir():
            raise HTTPException(status_code=404, detail=f"Repository '{repo_name}' does not exist in workspace/.")

        existing = self.db.scalar(
            select(Project).where(Project.owner_id == user.id, Project.name == name)
        )
        if existing is not None:
            raise HTTPException(status_code=409, detail=f"Project '{name}' already exists.")

        project = Project(
            owner_id=user.id,
            name=name,
            description=description,
            repo_name=repo_name,
            default_test_target=default_test_target,
            language=language,
            is_seed=False,
        )
        self.db.add(project)
        self.db.commit()
        self.db.refresh(project)
        return project

    def list_bug_tasks(self, project_id: UUID, user: User) -> list[BugTask]:
        self.get_project(project_id, user)
        stmt = select(BugTask).where(BugTask.project_id == project_id).order_by(BugTask.bug_key)
        return list(self.db.scalars(stmt).all())
