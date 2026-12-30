"""Authenticated Vatasara AI Assistant endpoints (Step 2: general text chat)."""

from functools import lru_cache
from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.dependencies import get_current_user, get_db, get_request_id
from app.models.identity import User
from app.schemas.assistant import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantStatusResponse,
)
from app.services.assistant import (
    AssistantProvider,
    BoundedUserRateLimiter,
    GeminiAssistantProvider,
    chat_with_assistant,
    get_assistant_status,
)
from app.services.exceptions import ServiceError

router = APIRouter(prefix="/assistant", tags=["Vatasara Assistant"])

_DEFAULT_RATE_LIMITER = BoundedUserRateLimiter()


def _raise_http(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


@lru_cache(maxsize=4)
def _cached_gemini_provider(
    api_key: str,
    model: str,
    timeout_seconds: float,
) -> GeminiAssistantProvider:
    return GeminiAssistantProvider(
        api_key=api_key,
        model=model,
        timeout_seconds=timeout_seconds,
    )


def get_assistant_provider(
    settings: Settings = Depends(get_settings),
) -> AssistantProvider | None:
    """Return the configured assistant provider, or None when unconfigured."""
    if not settings.is_assistant_configured:
        return None
    return _cached_gemini_provider(
        settings.GEMINI_API_KEY.strip(),
        settings.GEMINI_ASSISTANT_MODEL.strip(),
        settings.GEMINI_ASSISTANT_TIMEOUT_SECONDS,
    )


def get_assistant_rate_limiter() -> BoundedUserRateLimiter:
    """Return the process-local bounded per-user rate limiter."""
    return _DEFAULT_RATE_LIMITER


@router.get(
    "/status",
    response_model=AssistantStatusResponse,
    summary="Check AI assistant configuration readiness",
)
def assistant_status(
    _current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> AssistantStatusResponse:
    """Return safe readiness status without exposing secrets or model keys."""
    return get_assistant_status(settings)


@router.post(
    "/chat",
    response_model=AssistantChatResponse,
    summary="Send a multilingual question to Vatasara Assistant (optional authorized farm context)",
)
def assistant_chat(
    payload: AssistantChatRequest,
    current_user: User = Depends(get_current_user),
    request_id: str = Depends(get_request_id),
    settings: Settings = Depends(get_settings),
    provider: AssistantProvider | None = Depends(get_assistant_provider),
    rate_limiter: BoundedUserRateLimiter = Depends(get_assistant_rate_limiter),
    db: Session = Depends(get_db),
) -> AssistantChatResponse:
    """Execute authenticated chat with optional strictly authorized farm context."""
    try:
        return chat_with_assistant(
            actor=current_user,
            payload=payload,
            request_id=request_id,
            settings=settings,
            provider=provider,
            rate_limiter=rate_limiter,
            db=db if payload.farm_id is not None else None,
        )
    except ServiceError as exc:
        _raise_http(exc)
