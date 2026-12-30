"""Google Gemini adapter using the official `google-genai` Python SDK.

All Gemini-specific SDK imports and error mappings live strictly in this module.
Raw SDK errors, API keys, and system instructions are never logged or returned
to callers.
"""

import base64
import logging
from typing import Any

from app.schemas.assistant import AssistantLanguage
from app.services.assistant.base import (
    AssistantRateLimitError,
    AssistantTimeoutError,
    AssistantTurn,
    AssistantUnavailableError,
    AssistantUpstreamError,
)

logger = logging.getLogger(__name__)
_DEFAULT_MAX_OUTPUT_TOKENS = 1024


def _classify_provider_exception(exc: Exception) -> Exception:
    """Map raw SDK exceptions to safe normalized assistant errors."""
    name = type(exc).__name__.lower()
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    text = str(exc).lower()

    if (
        isinstance(exc, TimeoutError)
        or "timeout" in name
        or "deadline" in name
        or "timed out" in text
        or status_code in {408, 504}
    ):
        return AssistantTimeoutError(
            "The AI assistant timed out while responding. Please try again."
        )

    if status_code == 429 or "resource_exhausted" in text or "quota" in text or "rate limit" in text:
        return AssistantRateLimitError(
            "The AI assistant is temporarily busy due to rate limits. Please try again shortly."
        )

    if status_code in {401, 403} or "api key not valid" in text or "permission_denied" in text:
        return AssistantUnavailableError(
            "The AI assistant service is not properly configured."
        )

    return AssistantUpstreamError(
        "The AI assistant could not generate a response right now. Please try again."
    )


class GeminiAssistantProvider:
    """Gemini text-chat provider backed by `google.genai.Client`."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float = 20.0,
        max_output_tokens: int = _DEFAULT_MAX_OUTPUT_TOKENS,
        tts_model: str = "gemini-3.8-flash-lite-tts",
        tts_voice: str = "Kore",
        client: Any | None = None,
    ) -> None:
        self._api_key = api_key.strip()
        self._model = model.strip()
        self._timeout_seconds = timeout_seconds
        self._max_output_tokens = max_output_tokens
        self._tts_model = tts_model.strip()
        self._tts_voice = tts_voice.strip() or "Kore"
        self._client = client

    def _get_client_and_types(self) -> tuple[Any, Any]:
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise AssistantUnavailableError(
                "The AI assistant SDK is not installed on the server."
            ) from exc

        if self._client is not None:
            return self._client, types

        if not self._api_key or not self._model:
            raise AssistantUnavailableError(
                "The AI assistant service is not configured."
            )

        timeout_ms = max(1000, int(self._timeout_seconds * 1000))
        client = genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        self._client = client
        return client, types

    def generate_reply(
        self,
        *,
        system_instruction: str,
        history: list[AssistantTurn],
        message: str,
        language: AssistantLanguage,
    ) -> str:
        """Send a bounded multi-turn text request to Gemini and return the reply."""
        del language  # Language policy is encoded in server-side system_instruction.
        client, types = self._get_client_and_types()

        contents: list[Any] = []
        for turn in history:
            gemini_role = "model" if turn.role == "assistant" else "user"
            contents.append(
                types.Content(
                    role=gemini_role,
                    parts=[types.Part.from_text(text=turn.content)],
                )
            )
        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=message)],
            )
        )

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            max_output_tokens=self._max_output_tokens,
        )

        try:
            response = client.models.generate_content(
                model=self._model,
                contents=contents,
                config=config,
            )
        except Exception as exc:
            logger.warning(
                "Gemini assistant request failed (error_type=%s).",
                type(exc).__name__,
            )
            raise _classify_provider_exception(exc) from exc

        reply_text = getattr(response, "text", None)
        if not isinstance(reply_text, str) or not reply_text.strip():
            raise AssistantUpstreamError(
                "The AI assistant returned an empty response. Please try again."
            )

        return reply_text.strip()

    def transcribe_audio(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str,
        language: AssistantLanguage,
    ) -> str:
        """Transcribe spoken audio bytes strictly to text using Gemini."""
        client, types = self._get_client_and_types()

        lang_hint = {
            "en": "English",
            "hi": "Hindi (Devanagari script)",
            "mr": "Marathi (Devanagari script)",
        }[language]

        system_instruction = (
            "You are a speech-to-text transcription engine. "
            "Transcribe the spoken audio faithfully into plain text. "
            f"The user's expected language hint is {lang_hint}, but ALWAYS preserve the actual spoken language "
            "(English, Hindi in Devanagari, or Marathi in Devanagari). "
            "Do NOT translate. Do NOT answer the question. Do NOT add commentary or prefixes. "
            "Preserve names, numbers, dates, and technical identifiers exactly. "
            "If the audio contains no intelligible speech, return an empty string."
        )

        contents = [
            types.Content(
                role="user",
                parts=[
                    types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                    types.Part.from_text(text="Transcribe this audio verbatim."),
                ],
            )
        ]

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            max_output_tokens=self._max_output_tokens,
        )

        try:
            response = client.models.generate_content(
                model=self._model,
                contents=contents,
                config=config,
            )
        except Exception as exc:
            logger.warning(
                "Gemini audio transcription failed (error_type=%s).",
                type(exc).__name__,
            )
            raise _classify_provider_exception(exc) from exc

        transcript = getattr(response, "text", None)
        if not isinstance(transcript, str):
            return ""
        return transcript.strip()

    def synthesize_speech(
        self,
        *,
        text: str,
        language: AssistantLanguage,
    ) -> tuple[bytes, str]:
        """Synthesize spoken audio (WAV) for assistant text using Gemini TTS."""
        del language  # Gemini 3.8 TTS auto-detects English, Hindi, and Marathi.
        client, _types = self._get_client_and_types()

        if not self._tts_model:
            raise AssistantUnavailableError(
                "The AI assistant speech service is not configured."
            )

        try:
            interaction = client.interactions.create(
                model=self._tts_model,
                input=[
                    {
                        "type": "user_input",
                        "content": [
                            {
                                "type": "text",
                                "text": text,
                            }
                        ],
                    }
                ],
                response_format={"type": "audio"},
                generation_config={
                    "speech_config": [
                        {"voice": self._tts_voice},
                    ]
                },
            )
        except Exception as exc:
            logger.warning(
                "Gemini speech synthesis failed (error_type=%s).",
                type(exc).__name__,
            )
            raise _classify_provider_exception(exc) from exc

        output_audio = getattr(interaction, "output_audio", None)
        raw_data = getattr(output_audio, "data", None) if output_audio is not None else None
        raw_mime = (
            getattr(output_audio, "mime_type", None) if output_audio is not None else None
        )

        if isinstance(raw_data, bytes):
            audio_bytes = raw_data
        elif isinstance(raw_data, str) and raw_data.strip():
            try:
                audio_bytes = base64.b64decode(raw_data, validate=True)
            except Exception as exc:
                raise AssistantUpstreamError(
                    "The AI assistant returned malformed audio data."
                ) from exc
        else:
            raise AssistantUpstreamError(
                "The AI assistant returned empty audio data. Please try again."
            )

        if not audio_bytes:
            raise AssistantUpstreamError(
                "The AI assistant returned empty audio data. Please try again."
            )

        mime_type = str(raw_mime).strip() if isinstance(raw_mime, str) and raw_mime.strip() else "audio/wav"
        return audio_bytes, mime_type
