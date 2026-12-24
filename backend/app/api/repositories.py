"""Path-scoped repository inspection, listing, search, and reading routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.entities import User
from app.schemas.api_schemas import RepoInspectRequest, RepoSearchRequest
from app.services.project_service import ProjectService
from app.services.repository_service import RepositoryService

router = APIRouter(prefix="/repositories", tags=["repositories"])


@router.post("/inspect")
def inspect_repository(
    payload: RepoInspectRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    project = ProjectService(db).get_project(payload.project_id, current_user)
    return RepositoryService().inspect_repo(project)


@router.get("/{project_id}/files")
def list_repository_files(
    project_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    project = ProjectService(db).get_project(project_id, current_user)
    return RepositoryService().list_files(project)


@router.post("/{project_id}/search")
def search_repository(
    project_id: UUID,
    payload: RepoSearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    project = ProjectService(db).get_project(project_id, current_user)
    return RepositoryService().search_repo(
        project, pattern=payload.pattern, glob=payload.glob, max_hits=payload.max_hits
    )


@router.get("/{project_id}/read")
def read_repository_file(
    project_id: UUID,
    path: str = Query(..., min_length=1, max_length=300),
    start: int = Query(1, ge=1),
    end: int = Query(200, ge=1, le=2000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    project = ProjectService(db).get_project(project_id, current_user)
    return RepositoryService().read_file(project, rel_path=path, start=start, end=end)
