"""Project management routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.entities import User
from app.schemas.api_schemas import BugTaskResponse, ProjectCreate, ProjectResponse
from app.services.project_service import ProjectService

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=list[ProjectResponse])
def list_projects(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[ProjectResponse]:
    return [ProjectResponse.model_validate(p) for p in ProjectService(db).list_projects(current_user)]


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectResponse:
    project = ProjectService(db).create_project(
        user=current_user,
        name=payload.name,
        description=payload.description,
        repo_name=payload.repo_name,
        default_test_target=payload.default_test_target,
        language=payload.language,
    )
    return ProjectResponse.model_validate(project)


@router.get("/available-repos", response_model=list[str])
def available_repos(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[str]:
    del current_user
    return ProjectService(db).list_available_repos()


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProjectResponse:
    return ProjectResponse.model_validate(ProjectService(db).get_project(project_id, current_user))


@router.get("/{project_id}/bugs", response_model=list[BugTaskResponse])
def list_project_bugs(
    project_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[BugTaskResponse]:
    bugs = ProjectService(db).list_bug_tasks(project_id, current_user)
    return [BugTaskResponse.model_validate(b) for b in bugs]
