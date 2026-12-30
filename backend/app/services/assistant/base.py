"""Normalized domain types and provider protocol for the Vatasara AI Assistant."""

from dataclasses import dataclass
from typing import Protocol

from app.schemas.assistant import AssistantLanguage, AssistantMessageRole
from app.services.exceptions import ServiceError


@dataclass(frozen=True)
class AssistantTurn:
    """Single normalized conversation turn passed to an AI provider."""

    role: AssistantMessageRole
    content: str


class AssistantError(ServiceError):
    """Base error raised by the assistant service or provider layer."""

    status_code = 502


class AssistantUnavailableError(AssistantError):
    """Raised when the assistant is disabled or missing required configuration."""

    status_code = 503


class AssistantTimeoutError(AssistantError):
    """Raised when the upstream AI provider does not respond before timeout."""

    status_code = 504


class AssistantRateLimitError(AssistantError):
    """Raised when per-user or upstream provider rate limits are exceeded."""

    status_code = 429


class AssistantUpstreamError(AssistantError):
    """Raised when the upstream AI provider rejects or fails a request."""

    status_code = 502


class AssistantPayloadTooLargeError(AssistantError):
    """Raised when an uploaded audio file exceeds the configured byte limit."""

    status_code = 413


class AssistantUnsupportedMediaError(AssistantError):
    """Raised when an uploaded audio MIME type is not supported."""

    status_code = 415


class AssistantProvider(Protocol):
    """Adapter interface isolating external LLM SDKs from assistant business logic."""

    provider_name: str

    def generate_reply(
        self,
        *,
        system_instruction: str,
        history: list[AssistantTurn],
        message: str,
        language: AssistantLanguage,
    ) -> str:
        """Generate a text reply for the given prompt and bounded history."""
        ...

    def transcribe_audio(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str,
        language: AssistantLanguage,
    ) -> str:
        """Transcribe ephemeral audio bytes into text without answering the question."""
        ...

    def synthesize_speech(
        self,
        *,
        text: str,
        language: AssistantLanguage,
    ) -> tuple[bytes, str]:
        """Synthesize ephemeral speech audio bytes and return (audio_bytes, mime_type)."""
        ...
