"""Vatasara AI Assistant service package (Step 3: platform & farm-aware intelligence)."""

from app.services.assistant.assistant_service import (
    chat_with_assistant,
    get_assistant_status,
)
from app.services.assistant.base import (
    AssistantError,
    AssistantPayloadTooLargeError,
    AssistantProvider,
    AssistantRateLimitError,
    AssistantTimeoutError,
    AssistantTurn,
    AssistantUnavailableError,
    AssistantUnsupportedMediaError,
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
from app.services.assistant.speech_service import (
    SUPPORTED_OUTPUT_AUDIO_MIME_TYPES,
    normalize_output_audio_mime_type,
    synthesize_speech_reply,
)
from app.services.assistant.transcription_service import (
    SUPPORTED_AUDIO_MIME_TYPES,
    normalize_audio_mime_type,
    transcribe_audio_upload,
)

__all__ = [
    "AssistantError",
    "AssistantIntent",
    "AssistantPayloadTooLargeError",
    "AssistantProvider",
    "AssistantRateLimitError",
    "AssistantTimeoutError",
    "AssistantTurn",
    "AssistantUnavailableError",
    "AssistantUnsupportedMediaError",
    "AssistantUpstreamError",
    "BoundedUserRateLimiter",
    "FarmContextResult",
    "GeminiAssistantProvider",
    "PLATFORM_KNOWLEDGE_SUMMARY",
    "SUPPORTED_AUDIO_MIME_TYPES",
    "SUPPORTED_OUTPUT_AUDIO_MIME_TYPES",
    "build_system_instruction",
    "chat_with_assistant",
    "classify_intent",
    "get_assistant_status",
    "is_mutation_request",
    "normalize_audio_mime_type",
    "normalize_output_audio_mime_type",
    "retrieve_authorized_farm_context",
    "synthesize_speech_reply",
    "transcribe_audio_upload",
]
