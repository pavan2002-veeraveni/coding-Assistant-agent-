"""Structured JSON execution trace file routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.entities import User
from app.services.domain_services import TraceService

router = APIRouter(prefix="/traces", tags=["traces"])


@router.get("/files")
def list_trace_files(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:
    del current_user
    return TraceService(db).list_trace_files()


@router.get("/files/{filename}")
def get_trace_file(
    filename: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    del current_user
    return TraceService(db).read_trace_file(filename)
