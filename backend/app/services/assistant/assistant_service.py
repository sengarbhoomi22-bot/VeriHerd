"""Business logic for Step 3 platform-knowledge & authorized farm-aware AI chat.

Security & scope invariants:
- Authenticated user identity comes exclusively from `get_current_user()`.
- Optional `farm_id` is always validated server-side via
  `require_active_farm_member()` (zero `platform_admin` bypass; respects
  `DEMO_FARM_ID` pinning and Option A post-transfer privacy).
- When `farm_id` is omitted, no database queries are executed.
- Strictly read-only: zero mutations or write-capable tools are exposed to Gemini.
- Conversations are not persisted in PostgreSQL.
"""

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.identity import User
from app.schemas.assistant import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantStatusResponse,
)
from app.services.assistant.base import (
    AssistantProvider,
    AssistantRateLimitError,
    AssistantTurn,
    AssistantUnavailableError,
    AssistantUpstreamError,
)
from app.services.assistant.context_builder import build_system_instruction
from app.services.assistant.farm_context_service import (
    FarmContextResult,
    retrieve_authorized_farm_context,
)
from app.services.assistant.knowledge_service import (
    classify_intent,
    is_mutation_request,
)
from app.services.assistant.rate_limit import BoundedUserRateLimiter
from app.services.exceptions import UnprocessableError


def get_assistant_status(settings: Settings) -> AssistantStatusResponse:
    """Return safe readiness metadata without exposing API keys or secrets."""
    return AssistantStatusResponse(
        enabled=settings.GEMINI_ASSISTANT_ENABLED,
        configured=settings.is_assistant_configured,
        provider="gemini",
    )


def chat_with_assistant(
    *,
    actor: User,
    payload: AssistantChatRequest,
    request_id: str,
    settings: Settings,
    provider: AssistantProvider | None,
    rate_limiter: BoundedUserRateLimiter,
    db: Session | None = None,
) -> AssistantChatResponse:
    """Validate, authorize farm context if requested, rate-limit, and call provider."""
    user_key = str(actor.id)

    if not settings.GEMINI_ASSISTANT_ENABLED:
        raise AssistantUnavailableError(
            "The AI assistant is currently disabled."
        )

    if provider is None:
        raise AssistantUnavailableError(
            "The AI assistant service is not configured."
        )

    if len(payload.message) > settings.GEMINI_ASSISTANT_MAX_MESSAGE_LENGTH:
        raise UnprocessableError(
            f"Message exceeds the maximum allowed length of "
            f"{settings.GEMINI_ASSISTANT_MAX_MESSAGE_LENGTH} characters."
        )

    max_messages = settings.GEMINI_ASSISTANT_MAX_HISTORY_TURNS * 2
    if len(payload.history) > max_messages:
        raise UnprocessableError(
            f"Conversation history exceeds the maximum allowed limit of "
            f"{settings.GEMINI_ASSISTANT_MAX_HISTORY_TURNS} turns."
        )

    allowed = rate_limiter.allow(
        user_key,
        limit=settings.GEMINI_ASSISTANT_RATE_LIMIT_REQUESTS,
        window_seconds=settings.GEMINI_ASSISTANT_RATE_LIMIT_WINDOW_SECONDS,
    )
    if not allowed:
        raise AssistantRateLimitError(
            "Too many assistant requests. Please wait a moment and try again."
        )

    intent = classify_intent(payload.message)
    mutation_attempt = is_mutation_request(payload.message)

    farm_context: FarmContextResult | None = None
    if payload.farm_id is not None:
        if db is None:
            raise AssistantUnavailableError(
                "Farm context service is temporarily unavailable."
            )
        farm_context = retrieve_authorized_farm_context(
            db,
            actor=actor,
            farm_id=payload.farm_id,
            intent=intent,
        )

    history = [
        AssistantTurn(role=item.role, content=item.content)
        for item in payload.history
    ]
    system_instruction = build_system_instruction(
        payload.language,
        intent=intent,
        farm_context=farm_context,
        is_mutation_attempt=mutation_attempt,
    )

    reply = provider.generate_reply(
        system_instruction=system_instruction,
        history=history,
        message=payload.message,
        language=payload.language,
    )
    if not isinstance(reply, str) or not reply.strip():
        raise AssistantUpstreamError(
            "The AI assistant returned an empty response. Please try again."
        )

    return AssistantChatResponse(
        reply=reply.strip(),
        language=payload.language,
        provider=provider.provider_name,
        request_id=request_id,
        context_used=farm_context is not None,
        citations=farm_context.citations if farm_context is not None else [],
        farm_id=farm_context.farm_id if farm_context is not None else None,
    )
