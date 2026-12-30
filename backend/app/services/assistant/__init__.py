"""Vatasara AI Assistant service package (Step 2: general multilingual chat)."""

from app.services.assistant.assistant_service import (
    build_system_instruction,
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
from app.services.assistant.gemini_provider import GeminiAssistantProvider
from app.services.assistant.rate_limit import BoundedUserRateLimiter

__all__ = [
    "AssistantError",
    "AssistantProvider",
    "AssistantRateLimitError",
    "AssistantTimeoutError",
    "AssistantTurn",
    "AssistantUnavailableError",
    "AssistantUpstreamError",
    "BoundedUserRateLimiter",
    "GeminiAssistantProvider",
    "build_system_instruction",
    "chat_with_assistant",
    "get_assistant_status",
]
