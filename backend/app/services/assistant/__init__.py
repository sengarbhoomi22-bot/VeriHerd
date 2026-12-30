"""Vatasara AI Assistant service package (Step 3: platform & farm-aware intelligence)."""

from app.services.assistant.assistant_service import (
    chat_with_assistant,
    get_assistant_status,
)
from app.services.assistant.base import (
    AssistantError,
    AssistantProvider,
    AssistantRateLimitError,
    AssistantTimeoutError,
    AssistantTurn,
    AssistantUnavailableError,
    AssistantUpstreamError,
)
from app.services.assistant.context_builder import build_system_instruction
from app.services.assistant.farm_context_service import (
    FarmContextResult,
    retrieve_authorized_farm_context,
)
from app.services.assistant.gemini_provider import GeminiAssistantProvider
from app.services.assistant.knowledge_service import (
    AssistantIntent,
    PLATFORM_KNOWLEDGE_SUMMARY,
    classify_intent,
    is_mutation_request,
)
from app.services.assistant.rate_limit import BoundedUserRateLimiter

__all__ = [
    "AssistantError",
    "AssistantIntent",
    "AssistantProvider",
    "AssistantRateLimitError",
    "AssistantTimeoutError",
    "AssistantTurn",
    "AssistantUnavailableError",
    "AssistantUpstreamError",
    "BoundedUserRateLimiter",
    "FarmContextResult",
    "GeminiAssistantProvider",
    "PLATFORM_KNOWLEDGE_SUMMARY",
    "build_system_instruction",
    "chat_with_assistant",
    "classify_intent",
    "get_assistant_status",
    "is_mutation_request",
    "retrieve_authorized_farm_context",
]
