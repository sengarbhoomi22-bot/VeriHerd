"""Deterministic grounded AI lifetime health summary endpoints (Step 5 / Decision 1)."""

from typing import NoReturn
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, get_db, get_request_id
from app.models.identity import User
from app.repositories import ai as ai_repo
from app.schemas.ai import (
    AiSummaryCreate,
    AiSummaryListResponse,
    AiSummaryResponse,
)
from app.services import ai as ai_service
from app.services import animals as animal_service
from app.services.exceptions import ServiceError

router = APIRouter(tags=["Grounded AI Summaries"])


def _raise_http(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@router.post(
    "/animals/{animal_id}/ai-summaries",
    response_model=AiSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a deterministic cited lifetime summary (no external LLM)",
)
def generate_ai_summary(
    animal_id: uuid.UUID,
    payload: AiSummaryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> AiSummaryResponse:
    """Retrieve Option-A-scoped records and cite exact Event IDs."""
    try:
        summary = ai_service.generate_grounded_summary(
            db,
            actor=current_user,
            animal_id=animal_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return AiSummaryResponse.model_validate(summary)


@router.get(
    "/animals/{animal_id}/ai-summaries",
    response_model=AiSummaryListResponse,
    summary="List grounded AI summaries for an animal (Option A)",
)
def list_ai_summaries(
    animal_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AiSummaryListResponse:
    """List summaries scoped strictly to `animal.current_farm_id`."""
    try:
        animal, farm, _ = animal_service.get_animal_for_actor(
            db, actor=current_user, animal_id=animal_id
        )
    except ServiceError as exc:
        _raise_http(exc)
    items, total = ai_repo.list_ai_summaries_for_animal_and_farm(
        db, animal.id, farm.id, limit=limit, offset=offset
    )
    return AiSummaryListResponse(
        items=[AiSummaryResponse.model_validate(s) for s in items],
        total=total,
        limit=limit,
        offset=offset,
    )
