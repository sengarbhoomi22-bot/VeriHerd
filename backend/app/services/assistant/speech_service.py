"""Ephemeral text-to-speech synthesis service (Step 5).

Privacy & security invariants:
- Generated audio bytes are kept strictly in memory and returned directly as a
  binary HTTP response with `Cache-Control: no-store`.
- Audio bytes and full response text are NEVER persisted to PostgreSQL,
  filesystem, public object storage, or application logs.
- Dedicated per-user rate limiter isolates TTS usage from chat and transcription.
- Only allowlisted playable audio MIME types are returned to callers.
"""

from app.core.config import Settings
from app.models.identity import User
from app.schemas.assistant import AssistantLanguage, AssistantSpeakRequest
from app.services.assistant.base import (
    AssistantProvider,
    AssistantRateLimitError,
    AssistantUnavailableError,
    AssistantUpstreamError,
)
from app.services.assistant.rate_limit import BoundedUserRateLimiter
from app.services.exceptions import UnprocessableError

SUPPORTED_OUTPUT_AUDIO_MIME_TYPES: frozenset[str] = frozenset(
    {
        "audio/wav",
        "audio/x-wav",
        "audio/mpeg",
        "audio/mp3",
        "audio/ogg",
        "audio/webm",
        "audio/mp4",
        "audio/aac",
        "audio/flac",
    }
)

_OUTPUT_MIME_NORMALIZATION: dict[str, str] = {
    "audio/x-wav": "audio/wav",
    "audio/mp3": "audio/mpeg",
}

_SUPPORTED_LANGUAGES: frozenset[str] = frozenset({"en", "hi", "mr"})


def normalize_output_audio_mime_type(raw_mime: str | None) -> str:
    """Validate and normalize provider-returned audio MIME type."""
    if not raw_mime or not isinstance(raw_mime, str):
        raise AssistantUpstreamError(
            "The AI assistant returned an unsupported audio format."
        )
    base_mime = raw_mime.split(";", 1)[0].strip().lower()
    if base_mime not in SUPPORTED_OUTPUT_AUDIO_MIME_TYPES:
        raise AssistantUpstreamError(
            "The AI assistant returned an unsupported audio format."
        )
    return _OUTPUT_MIME_NORMALIZATION.get(base_mime, base_mime)


def synthesize_speech_reply(
    *,
    actor: User,
    payload: AssistantSpeakRequest,
    settings: Settings,
    provider: AssistantProvider | None,
    rate_limiter: BoundedUserRateLimiter,
) -> tuple[bytes, str]:
    """Validate text, enforce rate limits, and synthesize playable audio bytes."""
    if not settings.GEMINI_ASSISTANT_ENABLED:
        raise AssistantUnavailableError("The AI assistant is currently disabled.")

    if not settings.GEMINI_ASSISTANT_TTS_ENABLED:
        raise AssistantUnavailableError(
            "Voice playback is currently disabled on the server."
        )

    if provider is None or not settings.GEMINI_ASSISTANT_TTS_MODEL.strip():
        raise AssistantUnavailableError(
            "The AI assistant speech service is not configured."
        )

    lang = payload.language.strip().lower()
    if lang not in _SUPPORTED_LANGUAGES:
        raise UnprocessableError("Unsupported language. Use 'en', 'hi', or 'mr'.")

    text = payload.text.strip()
    if not text:
        raise UnprocessableError("Text for speech synthesis must not be empty.")

    if len(text) > settings.GEMINI_ASSISTANT_TTS_MAX_TEXT_LENGTH:
        raise UnprocessableError(
            f"Text exceeds the maximum allowed speech length of "
            f"{settings.GEMINI_ASSISTANT_TTS_MAX_TEXT_LENGTH} characters."
        )

    allowed = rate_limiter.allow(
        str(actor.id),
        limit=settings.GEMINI_ASSISTANT_TTS_RATE_LIMIT_REQUESTS,
        window_seconds=settings.GEMINI_ASSISTANT_TTS_RATE_LIMIT_WINDOW_SECONDS,
    )
    if not allowed:
        raise AssistantRateLimitError(
            "Too many speech synthesis requests. Please wait a moment and try again."
        )

    typed_lang: AssistantLanguage = lang  # type: ignore[assignment]
    audio_bytes, raw_mime = provider.synthesize_speech(
        text=text,
        language=typed_lang,
    )

    if not isinstance(audio_bytes, (bytes, bytearray)) or not audio_bytes:
        raise AssistantUpstreamError(
            "The AI assistant returned empty audio data. Please try again."
        )

    data = bytes(audio_bytes)
    max_bytes = settings.GEMINI_ASSISTANT_TTS_MAX_AUDIO_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise AssistantUpstreamError(
            "The generated audio response exceeded the maximum allowed size."
        )

    mime_type = normalize_output_audio_mime_type(raw_mime)
    return data, mime_type
