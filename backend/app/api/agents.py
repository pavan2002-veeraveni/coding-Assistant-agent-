"""Agent run lifecycle, diff, trace, and live WebSocket streaming routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.orm import Session

from app.agents.orchestrator import broker
from app.core.database import SessionLocal, get_db
from app.core.security import get_current_user, get_user_from_token_str
from app.models.entities import User
from app.schemas.api_schemas import (
    AgentRunRequest,
    AgentRunResponse,
    AgentTraceResponse,
    PatchAttemptResponse,
)
from app.services.domain_services import AgentService, PatchService, TraceService
from app.services.project_service import ProjectService

router = APIRouter(prefix="/agents", tags=["agents"])


@router.get("", response_model=list[AgentRunResponse])
def list_agent_runs(
    project_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[AgentRunResponse]:
    runs = AgentService(db).list_runs(current_user, project_id=project_id, limit=limit)
    return [AgentRunResponse.model_validate(r) for r in runs]


@router.post("/run", response_model=AgentRunResponse, status_code=status.HTTP_202_ACCEPTED)
def start_agent_run(
    payload: AgentRunRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentRunResponse:
    project = ProjectService(db).get_project(payload.project_id, current_user)
    run = AgentService(db).create_and_start_run(
        project=project,
        user=current_user,
        task_description=payload.task_description,
        target_test=payload.target_test,
        bug_task_id=payload.bug_task_id,
        reviewer_enabled=payload.reviewer_enabled,
        max_attempts=payload.max_attempts,
        provider_override=payload.provider_override,
        model_override=payload.model_override,
    )
    return AgentRunResponse.model_validate(run)


@router.get("/{run_id}", response_model=AgentRunResponse)
def get_agent_run(
    run_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentRunResponse:
    return AgentRunResponse.model_validate(AgentService(db).get_run(run_id, current_user))


@router.post("/{run_id}/cancel", response_model=AgentRunResponse)
def cancel_agent_run(
    run_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AgentRunResponse:
    return AgentRunResponse.model_validate(AgentService(db).cancel_run(run_id, current_user))


@router.get("/{run_id}/traces", response_model=list[AgentTraceResponse])
def get_agent_traces(
    run_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[AgentTraceResponse]:
    AgentService(db).get_run(run_id, current_user)
    traces = TraceService(db).get_db_traces(run_id)
    return [AgentTraceResponse.model_validate(t) for t in traces]


@router.get("/{run_id}/diff")
def get_agent_diff(
    run_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict:
    run = AgentService(db).get_run(run_id, current_user)
    patches = PatchService(db).get_run_patches(run_id)
    return {
        "run_id": str(run.id),
        "status": run.status,
        "final_diff": run.final_diff,
        "changed_files": run.changed_files,
        "diff_lines_added": run.diff_lines_added,
        "diff_lines_deleted": run.diff_lines_deleted,
        "patch_attempts": [PatchAttemptResponse.model_validate(p).model_dump(mode="json") for p in patches],
    }


@router.websocket("/ws/{run_id}")
async def agent_live_ws(websocket: WebSocket, run_id: str, token: str = Query(default="")) -> None:
    if not token:
        await websocket.close(code=4401)
        return
    with SessionLocal() as db:
        user = get_user_from_token_str(token, db)
        if user is None:
            await websocket.close(code=4401)
            return

    await broker.subscribe(run_id, websocket)
    try:
        while True:
            # Keep socket alive; client may send ping messages
            await websocket.receive_text()
    except WebSocketDisconnect:
        broker.unsubscribe(run_id, websocket)
    except Exception:
        broker.unsubscribe(run_id, websocket)
