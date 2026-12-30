"""Ephemeral audio validation and transcription service (Step 4).

Privacy & security invariants:
- Audio bytes are kept strictly in memory during the request and NEVER written
  to PostgreSQL, permanent filesystem storage, or public object storage.
- Raw audio bytes and full transcripts are NEVER logged.
- Audio is transmitted to the configured Gemini provider solely for speech-to-text.
- The transcription prompt forbids answering, translating, or tool/DB access.
"""

from app.core.config import Settings
from app.models.identity import User
from app.schemas.assistant import AssistantLanguage, AssistantTranscribeResponse
from app.services.assistant.base import (
    AssistantPayloadTooLargeError,
    AssistantProvider,
    AssistantRateLimitError,
    AssistantUnavailableError,
    AssistantUnsupportedMediaError,
)
from app.services.assistant.rate_limit import BoundedUserRateLimiter
from app.services.exceptions import UnprocessableError

SUPPORTED_AUDIO_MIME_TYPES: frozenset[str] = frozenset(
    {
        "audio/webm",
        "audio/ogg",
        "audio/mp4",
        "audio/m4a",
        "audio/x-m4a",
        "audio/wav",
        "audio/x-wav",
        "audio/mp3",
        "audio/mpeg",
        "audio/aac",
        "audio/flac",
        "audio/opus",
    }
)

_MIME_NORMALIZATION: dict[str, str] = {
    "audio/x-wav": "audio/wav",
    "audio/x-m4a": "audio/m4a",
}

_SUPPORTED_LANGUAGES: frozenset[str] = frozenset({"en", "hi", "mr"})
_MIN_AUDIO_BYTES = 128
_MIN_DURATION_SECONDS = 0.5


def normalize_audio_mime_type(raw_mime: str | None) -> str:
    """Strip codec parameters and normalize an audio MIME type against the allowlist."""
    if not raw_mime:
        raise AssistantUnsupportedMediaError(
            "Audio content type is missing or unsupported."
        )
    base_mime = raw_mime.split(";", 1)[0].strip().lower()
    if base_mime not in SUPPORTED_AUDIO_MIME_TYPES:
        raise AssistantUnsupportedMediaError(
            "Unsupported audio format. Please record using WebM, OGG, MP4, M4A, or WAV."
        )
    return _MIME_NORMALIZATION.get(base_mime, base_mime)


def transcribe_audio_upload(
    *,
    actor: User,
    audio_bytes: bytes,
    raw_mime_type: str | None,
    language: str,
    duration_seconds: float | None,
    request_id: str,
    settings: Settings,
    provider: AssistantProvider | None,
    rate_limiter: BoundedUserRateLimiter,
) -> AssistantTranscribeResponse:
    """Validate ephemeral audio bytes, rate-limit, and transcribe via provider."""
    if not settings.GEMINI_ASSISTANT_ENABLED:
        raise AssistantUnavailableError("The AI assistant is currently disabled.")

    if provider is None:
        raise AssistantUnavailableError(
            "The AI assistant transcription service is not configured."
        )

    lang = language.strip().lower()
    if lang not in _SUPPORTED_LANGUAGES:
        raise UnprocessableError("Unsupported language. Use 'en', 'hi', or 'mr'.")

    mime_type = normalize_audio_mime_type(raw_mime_type)

    max_bytes = settings.GEMINI_ASSISTANT_MAX_AUDIO_MB * 1024 * 1024
    if not audio_bytes or len(audio_bytes) < _MIN_AUDIO_BYTES:
        raise UnprocessableError(
            "Recorded audio is empty or too short. Please try again."
        )
    if len(audio_bytes) > max_bytes:
        raise AssistantPayloadTooLargeError(
            f"Audio upload exceeds the maximum allowed size of "
            f"{settings.GEMINI_ASSISTANT_MAX_AUDIO_MB} MB."
        )

    if duration_seconds is not None:
        if duration_seconds < _MIN_DURATION_SECONDS:
            raise UnprocessableError(
                "Recording is too short. Please speak for at least half a second."
            )
        if duration_seconds > settings.GEMINI_ASSISTANT_MAX_AUDIO_SECONDS:
            raise UnprocessableError(
                f"Recording exceeds the maximum allowed duration of "
                f"{settings.GEMINI_ASSISTANT_MAX_AUDIO_SECONDS} seconds."
            )

    allowed = rate_limiter.allow(
        str(actor.id),
        limit=settings.GEMINI_ASSISTANT_TRANSCRIBE_RATE_LIMIT_REQUESTS,
        window_seconds=settings.GEMINI_ASSISTANT_TRANSCRIBE_RATE_LIMIT_WINDOW_SECONDS,
    )
    if not allowed:
        raise AssistantRateLimitError(
            "Too many transcription requests. Please wait a moment and try again."
        )

    typed_lang: AssistantLanguage = lang  # type: ignore[assignment]
    transcript = provider.transcribe_audio(
        audio_bytes=audio_bytes,
        mime_type=mime_type,
        language=typed_lang,
    )
    if not isinstance(transcript, str) or not transcript.strip():
        raise UnprocessableError(
            "No speech was detected in the recording. Please try again."
        )

    return AssistantTranscribeResponse(
        transcript=transcript.strip(),
        language=typed_lang,
        provider=provider.provider_name,
        request_id=request_id,
    )
