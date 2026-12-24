"""Test execution and sandbox monitoring routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.entities import User
from app.schemas.api_schemas import SandboxExecutionResponse, TestExecutionResponse, TestRunRequest
from app.services.domain_services import SandboxService, VerificationService
from app.services.project_service import ProjectService

tests_router = APIRouter(prefix="/tests", tags=["tests"])
sandbox_router = APIRouter(prefix="/sandbox", tags=["sandbox"])


@tests_router.post("/run", response_model=TestExecutionResponse)
def run_tests(
    payload: TestRunRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TestExecutionResponse:
    project = ProjectService(db).get_project(payload.project_id, current_user)
    tx = VerificationService(db).run_project_tests(
        project, target=payload.target, bug_task_id=payload.bug_task_id
    )
    return TestExecutionResponse.model_validate(tx)


@tests_router.get("", response_model=list[TestExecutionResponse])
def list_tests(
    limit: int = Query(default=60, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[TestExecutionResponse]:
    rows = VerificationService(db).list_executions(current_user, limit=limit)
    return [TestExecutionResponse.model_validate(r) for r in rows]


@tests_router.get("/{execution_id}", response_model=TestExecutionResponse)
def get_test_execution(
    execution_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TestExecutionResponse:
    return TestExecutionResponse.model_validate(
        VerificationService(db).get_execution(execution_id, current_user)
    )


@sandbox_router.get("/status")
def sandbox_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    del current_user
    return SandboxService(db).status_and_policy()


@sandbox_router.get("/executions", response_model=list[SandboxExecutionResponse])
def list_sandbox_executions(
    limit: int = Query(default=60, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[SandboxExecutionResponse]:
    rows = SandboxService(db).list_executions(current_user, limit=limit)
    return [SandboxExecutionResponse.model_validate(r) for r in rows]
