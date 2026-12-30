"""Step 5 unit and API tests for ephemeral multilingual TTS playback."""

import base64
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Iterator
import uuid

from fastapi.testclient import TestClient
import pytest

from app.api.v1.endpoints.assistant import (
    get_assistant_provider,
    get_tts_rate_limiter,
)
from app.core.config import Settings, get_settings
from app.core.dependencies import get_current_user, get_db
from app.main import app
from app.models.identity import User
from app.schemas.assistant import AssistantLanguage
from app.services.assistant.base import (
    AssistantRateLimitError,
    AssistantTimeoutError,
    AssistantTurn,
    AssistantUnavailableError,
    AssistantUpstreamError,
)
from app.services.assistant.gemini_provider import GeminiAssistantProvider
from app.services.assistant.rate_limit import BoundedUserRateLimiter

client = TestClient(app)
_FAKE_WAV = b"RIFF$\x00\x00\x00WAVEfmt " + b"\x00" * 64


class _FakeSpeechProvider:
    provider_name = "gemini"

    def __init__(
        self,
        *,
        audio_bytes: bytes = _FAKE_WAV,
        mime_type: str = "audio/wav",
        exc: Exception | None = None,
    ) -> None:
        self.audio_bytes = audio_bytes
        self.mime_type = mime_type
        self.exc = exc
        self.calls: list[dict[str, object]] = []

    def generate_reply(
        self,
        *,
        system_instruction: str,
        history: list[AssistantTurn],
        message: str,
        language: AssistantLanguage,
    ) -> str:
        return "unused"

    def transcribe_audio(
        self,
        *,
        audio_bytes: bytes,
        mime_type: str,
        language: AssistantLanguage,
    ) -> str:
        return "unused"

    def synthesize_speech(
        self,
        *,
        text: str,
        language: AssistantLanguage,
    ) -> tuple[bytes, str]:
        self.calls.append({"text_len": len(text), "language": language})
        if self.exc is not None:
            raise self.exc
        return self.audio_bytes, self.mime_type


def _user() -> User:
    return User(
        id=uuid.uuid4(),
        auth_subject=f"sub-{uuid.uuid4()}",
        email="farmer@example.com",
        full_name="Test Farmer",
        platform_role="standard",
        is_active=True,
    )


def _settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "GEMINI_ASSISTANT_ENABLED": True,
        "GEMINI_ASSISTANT_TTS_ENABLED": True,
        "GEMINI_API_KEY": "fake-tts-secret-key-for-tests",
        "GEMINI_ASSISTANT_MODEL": "gemini-2.5-flash",
        "GEMINI_ASSISTANT_TTS_MODEL": "gemini-3.8-flash-lite-tts",
        "GEMINI_ASSISTANT_TTS_VOICE": "Kore",
        "GEMINI_ASSISTANT_TTS_MAX_TEXT_LENGTH": 1500,
        "GEMINI_ASSISTANT_TTS_MAX_AUDIO_MB": 1,
        "GEMINI_ASSISTANT_TTS_RATE_LIMIT_REQUESTS": 10,
        "GEMINI_ASSISTANT_TTS_RATE_LIMIT_WINDOW_SECONDS": 60,
    }
    defaults.update(overrides)
    return Settings(**defaults)


@contextmanager
def _wired(
    *,
    user: User | None = None,
    settings: Settings | None = None,
    provider: _FakeSpeechProvider | None = None,
    rate_limiter: BoundedUserRateLimiter | None = None,
) -> Iterator[BoundedUserRateLimiter]:
    limiter = rate_limiter or BoundedUserRateLimiter()
    prev = dict(app.dependency_overrides)
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_settings] = lambda: settings or _settings()
    app.dependency_overrides[get_assistant_provider] = lambda: provider
    app.dependency_overrides[get_tts_rate_limiter] = lambda: limiter
    try:
        yield limiter
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)


def test_unauthenticated_speak_rejected_401() -> None:
    with _wired(provider=_FakeSpeechProvider()):
        r = client.post(
            "/api/v1/assistant/speak",
            json={"text": "Hello farmer", "language": "en"},
        )
    assert r.status_code == 401


@pytest.mark.parametrize(
    ("lang", "sample_text"),
    [
        ("en", "Your herd has 12 active animals."),
        ("hi", "आपके फार्म में 12 सक्रिय पशु हैं।"),
        ("mr", "तुमच्या शेतात 12 सक्रिय जनावरे आहेत."),
    ],
)
def test_speak_multilingual_returns_ephemeral_audio_without_db(
    lang: AssistantLanguage,
    sample_text: str,
) -> None:
    user = _user()
    provider = _FakeSpeechProvider(audio_bytes=_FAKE_WAV, mime_type="audio/wav")

    class _ForbiddenSession:
        def execute(self, *args: object, **kwargs: object) -> None:
            raise AssertionError("TTS synthesis must not query or persist to PostgreSQL.")

    prev = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = lambda: _ForbiddenSession()
    try:
        with _wired(user=user, provider=provider):
            r = client.post(
                "/api/v1/assistant/speak",
                headers={"X-Request-ID": f"req-tts-{lang}"},
                json={"text": sample_text, "language": lang},
            )
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)

    assert r.status_code == 200
    assert r.content == _FAKE_WAV
    assert r.headers["content-type"].startswith("audio/wav")
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-request-id"] == f"req-tts-{lang}"
    assert provider.calls == [{"text_len": len(sample_text), "language": lang}]


def test_speak_validation_rejects_bad_language_empty_oversized_and_extra_fields() -> None:
    user = _user()
    provider = _FakeSpeechProvider()
    with _wired(
        user=user,
        settings=_settings(GEMINI_ASSISTANT_TTS_MAX_TEXT_LENGTH=100),
        provider=provider,
    ):
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "Hello", "language": "fr"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "   ", "language": "en"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "a" * 101, "language": "en"},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "Hello", "language": "en", "unexpected": "nope"},
            ).status_code
            == 422
        )

    assert provider.calls == []


def test_speak_disabled_and_missing_config_return_503() -> None:
    user = _user()

    with _wired(
        user=user,
        settings=_settings(GEMINI_ASSISTANT_ENABLED=False),
        provider=_FakeSpeechProvider(),
    ):
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "Hello", "language": "en"},
            ).status_code
            == 503
        )

    with _wired(
        user=user,
        settings=_settings(GEMINI_ASSISTANT_TTS_ENABLED=False),
        provider=_FakeSpeechProvider(),
    ):
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "Hello", "language": "en"},
            ).status_code
            == 503
        )

    with _wired(user=user, settings=_settings(), provider=None):
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "Hello", "language": "en"},
            ).status_code
            == 503
        )

    with _wired(
        user=user,
        settings=_settings(GEMINI_ASSISTANT_TTS_MODEL=""),
        provider=_FakeSpeechProvider(),
    ):
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "Hello", "language": "en"},
            ).status_code
            == 503
        )


def test_speak_rate_limit_timeout_quota_auth_and_error_sanitization() -> None:
    user = _user()

    # Dedicated rate limit -> 429
    limiter = BoundedUserRateLimiter(max_users=2)
    with _wired(
        user=user,
        settings=_settings(GEMINI_ASSISTANT_TTS_RATE_LIMIT_REQUESTS=1),
        provider=_FakeSpeechProvider(),
        rate_limiter=limiter,
    ):
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "First", "language": "en"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "Second", "language": "en"},
            ).status_code
            == 429
        )

    # Timeout -> 504
    with _wired(
        user=user,
        provider=_FakeSpeechProvider(exc=AssistantTimeoutError("Timed out.")),
    ):
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "Hello", "language": "en"},
            ).status_code
            == 504
        )

    # Provider quota -> 429
    with _wired(
        user=user,
        provider=_FakeSpeechProvider(exc=AssistantRateLimitError("Quota exceeded.")),
    ):
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "Hello", "language": "en"},
            ).status_code
            == 429
        )

    # Auth/config failure -> 503, no secret leak
    with _wired(
        user=user,
        provider=_FakeSpeechProvider(
            exc=AssistantUnavailableError("The AI assistant service is not properly configured.")
        ),
    ):
        r_auth = client.post(
            "/api/v1/assistant/speak",
            json={"text": "Hello", "language": "en"},
        )
        assert r_auth.status_code == 503
        assert "fake-tts-secret-key-for-tests" not in r_auth.text

    # Unexpected upstream failure -> 502, no secret leak
    with _wired(
        user=user,
        provider=_FakeSpeechProvider(
            exc=AssistantUpstreamError("The AI assistant could not generate a response right now.")
        ),
    ):
        r_up = client.post(
            "/api/v1/assistant/speak",
            json={"text": "Hello", "language": "en"},
        )
        assert r_up.status_code == 502
        assert "fake-tts-secret-key-for-tests" not in r_up.text


def test_speak_rejects_empty_invalid_mime_and_oversized_provider_audio() -> None:
    user = _user()

    with _wired(user=user, provider=_FakeSpeechProvider(audio_bytes=b"")):
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "Hello", "language": "en"},
            ).status_code
            == 502
        )

    with _wired(
        user=user,
        provider=_FakeSpeechProvider(audio_bytes=_FAKE_WAV, mime_type="text/html"),
    ):
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "Hello", "language": "en"},
            ).status_code
            == 502
        )

    with _wired(
        user=user,
        settings=_settings(GEMINI_ASSISTANT_TTS_MAX_AUDIO_MB=1),
        provider=_FakeSpeechProvider(
            audio_bytes=b"x" * (1024 * 1024 + 32),
            mime_type="audio/wav",
        ),
    ):
        assert (
            client.post(
                "/api/v1/assistant/speak",
                json={"text": "Hello", "language": "en"},
            ).status_code
            == 502
        )


def test_gemini_provider_synthesize_speech_decodes_base64_and_sanitizes_errors() -> None:
    encoded = base64.b64encode(_FAKE_WAV).decode("ascii")
    captured: dict[str, object] = {}

    class _FakeInteractions:
        def create(self, **kwargs: object) -> object:
            captured.update(kwargs)
            return SimpleNamespace(
                output_audio=SimpleNamespace(data=encoded, mime_type="audio/wav")
            )

    fake_client = SimpleNamespace(interactions=_FakeInteractions())
    provider = GeminiAssistantProvider(
        api_key="super-secret-api-key",
        model="gemini-2.5-flash",
        tts_model="gemini-3.8-flash-lite-tts",
        tts_voice="Kore",
        client=fake_client,
    )
    provider._get_client_and_types = lambda: (fake_client, SimpleNamespace())  # type: ignore[method-assign]

    audio_bytes, mime_type = provider.synthesize_speech(
        text="नमस्ते, आज आपके पशु स्वस्थ हैं।",
        language="hi",
    )
    assert audio_bytes == _FAKE_WAV
    assert mime_type == "audio/wav"
    assert captured["model"] == "gemini-3.8-flash-lite-tts"
    assert captured["response_format"] == {"type": "audio"}

    # Auth error from SDK must not leak secret key
    class _FailingInteractions:
        def create(self, **kwargs: object) -> object:
            err = RuntimeError("401 API key not valid: super-secret-api-key")
            setattr(err, "status_code", 401)
            raise err

    failing_client = SimpleNamespace(interactions=_FailingInteractions())
    provider._get_client_and_types = lambda: (failing_client, SimpleNamespace())  # type: ignore[method-assign]

    with pytest.raises(AssistantUnavailableError) as exc_info:
        provider.synthesize_speech(text="Hello", language="en")
    assert "super-secret-api-key" not in str(exc_info.value)
