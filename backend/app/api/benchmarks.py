"""Benchmark execution, results, metrics, and dashboard analytics routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.entities import User
from app.schemas.api_schemas import BenchmarkRunRequest, BenchmarkRunResponse
from app.services.domain_services import BenchmarkService
from app.services.project_service import ProjectService

router = APIRouter(prefix="/benchmarks", tags=["benchmarks"])
analytics_router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.post("/run")
def run_benchmark(
    payload: BenchmarkRunRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    project = ProjectService(db).get_project(payload.project_id, current_user)
    return BenchmarkService(db).run_benchmark(
        project=project,
        user=current_user,
        runs_per_bug=payload.runs_per_bug,
        reviewer_enabled=payload.reviewer_enabled,
        provider_override=payload.provider_override,
    )


@router.get("/results", response_model=list[BenchmarkRunResponse])
def benchmark_results(
    batch_id: UUID | None = Query(default=None),
    reviewer_enabled: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[BenchmarkRunResponse]:
    del current_user
    rows = BenchmarkService(db).list_results(batch_id=batch_id, reviewer_enabled=reviewer_enabled)
    return [BenchmarkRunResponse.model_validate(r) for r in rows]


@router.get("/metrics")
def benchmark_metrics(
    batch_id: UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    del current_user
    return BenchmarkService(db).get_metrics(batch_id=batch_id)


@analytics_router.get("/dashboard")
def dashboard_analytics(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    return BenchmarkService(db).dashboard_analytics(current_user)
