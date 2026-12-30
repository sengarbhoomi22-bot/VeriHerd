"""Step 4 unit and API tests for ephemeral multilingual voice transcription."""

from contextlib import contextmanager
from typing import Iterator
import uuid

from fastapi.testclient import TestClient

from app.api.v1.endpoints.assistant import (
    get_assistant_provider,
    get_transcription_rate_limiter,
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
    AssistantUpstreamError,
)
from app.services.assistant.rate_limit import BoundedUserRateLimiter

client = TestClient(app)
_FAKE_AUDIO = b"\x1a\x45\xdf\xa3" + b"0" * 512


class _FakeTranscribeProvider:
    provider_name = "gemini"

    def __init__(self, transcript: str = "मेरे फार्म में कितने पशु हैं?", exc: Exception | None = None) -> None:
        self.transcript = transcript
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
        self.calls.append(
            {
                "byte_len": len(audio_bytes),
                "mime_type": mime_type,
                "language": language,
            }
        )
        if self.exc is not None:
            raise self.exc
        return self.transcript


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
        "GEMINI_API_KEY": "fake-key-for-tests",
        "GEMINI_ASSISTANT_MODEL": "gemini-2.5-flash",
        "GEMINI_ASSISTANT_TIMEOUT_SECONDS": 20.0,
        "GEMINI_ASSISTANT_MAX_AUDIO_MB": 1,
        "GEMINI_ASSISTANT_MAX_AUDIO_SECONDS": 60,
        "GEMINI_ASSISTANT_TRANSCRIBE_RATE_LIMIT_REQUESTS": 10,
        "GEMINI_ASSISTANT_TRANSCRIBE_RATE_LIMIT_WINDOW_SECONDS": 60,
    }
    defaults.update(overrides)
    return Settings(**defaults)


@contextmanager
def _wired(
    *,
    user: User | None = None,
    settings: Settings | None = None,
    provider: _FakeTranscribeProvider | None = None,
    rate_limiter: BoundedUserRateLimiter | None = None,
) -> Iterator[BoundedUserRateLimiter]:
    limiter = rate_limiter or BoundedUserRateLimiter()
    prev = dict(app.dependency_overrides)
    if user is not None:
        app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_settings] = lambda: settings or _settings()
    app.dependency_overrides[get_assistant_provider] = lambda: provider
    app.dependency_overrides[get_transcription_rate_limiter] = lambda: limiter
    try:
        yield limiter
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)


def test_unauthenticated_transcribe_rejected_401() -> None:
    with _wired(provider=_FakeTranscribeProvider()):
        r = client.post(
            "/api/v1/assistant/transcribe",
            files={"audio": ("voice.webm", _FAKE_AUDIO, "audio/webm")},
            data={"language": "en"},
        )
    assert r.status_code == 401


def test_valid_webm_opus_transcription_succeeds_without_db() -> None:
    user = _user()
    provider = _FakeTranscribeProvider(transcript="माझ्या शेतात किती जनावरे आहेत?")

    class _ForbiddenSession:
        def execute(self, *args: object, **kwargs: object) -> None:
            raise AssertionError("Transcription must not query PostgreSQL.")

    prev = dict(app.dependency_overrides)
    app.dependency_overrides[get_db] = lambda: _ForbiddenSession()
    try:
        with _wired(user=user, provider=provider):
            r = client.post(
                "/api/v1/assistant/transcribe",
                headers={"X-Request-ID": "req-tx-1"},
                files={"audio": ("voice.webm", _FAKE_AUDIO, "audio/webm;codecs=opus")},
                data={"language": "mr", "duration_seconds": "3.2"},
            )
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)

    assert r.status_code == 200
    assert r.json() == {
        "transcript": "माझ्या शेतात किती जनावरे आहेत?",
        "language": "mr",
        "provider": "gemini",
        "request_id": "req-tx-1",
    }
    assert provider.calls[0]["mime_type"] == "audio/webm"
    assert provider.calls[0]["language"] == "mr"


def test_invalid_mime_spoofed_filename_empty_oversized_and_duration() -> None:
    user = _user()
    provider = _FakeTranscribeProvider()
    with _wired(user=user, provider=provider):
        # Unsupported MIME even with .wav filename (filename spoofing rejected)
        r_mime = client.post(
            "/api/v1/assistant/transcribe",
            files={"audio": ("fake.wav", _FAKE_AUDIO, "text/plain")},
            data={"language": "en"},
        )
        assert r_mime.status_code == 415

        # Empty / too-short audio
        r_empty = client.post(
            "/api/v1/assistant/transcribe",
            files={"audio": ("tiny.webm", b"tiny", "audio/webm")},
            data={"language": "en"},
        )
        assert r_empty.status_code == 422

        # Oversized audio (> 1 MB configured)
        r_big = client.post(
            "/api/v1/assistant/transcribe",
            files={"audio": ("big.webm", b"x" * (1024 * 1024 + 10), "audio/webm")},
            data={"language": "en"},
        )
        assert r_big.status_code == 413

        # Excessive duration (> 60s configured)
        r_long = client.post(
            "/api/v1/assistant/transcribe",
            files={"audio": ("long.webm", _FAKE_AUDIO, "audio/webm")},
            data={"language": "en", "duration_seconds": "61.5"},
        )
        assert r_long.status_code == 422

        # Unsupported language
        r_lang = client.post(
            "/api/v1/assistant/transcribe",
            files={"audio": ("voice.webm", _FAKE_AUDIO, "audio/webm")},
            data={"language": "de"},
        )
        assert r_lang.status_code == 422

    assert provider.calls == []


def test_disabled_empty_transcript_timeout_quota_and_rate_limit() -> None:
    user = _user()

    # Disabled / missing key -> 503
    with _wired(user=user, settings=_settings(GEMINI_ASSISTANT_ENABLED=False), provider=None):
        assert (
            client.post(
                "/api/v1/assistant/transcribe",
                files={"audio": ("v.webm", _FAKE_AUDIO, "audio/webm")},
                data={"language": "en"},
            ).status_code
            == 503
        )

    # Empty transcript -> 422
    with _wired(user=user, provider=_FakeTranscribeProvider(transcript="   ")):
        assert (
            client.post(
                "/api/v1/assistant/transcribe",
                files={"audio": ("v.webm", _FAKE_AUDIO, "audio/webm")},
                data={"language": "en"},
            ).status_code
            == 422
        )

    # Timeout -> 504
    with _wired(user=user, provider=_FakeTranscribeProvider(exc=AssistantTimeoutError("Timed out."))):
        assert (
            client.post(
                "/api/v1/assistant/transcribe",
                files={"audio": ("v.webm", _FAKE_AUDIO, "audio/webm")},
                data={"language": "en"},
            ).status_code
            == 504
        )

    # Quota -> 429
    with _wired(user=user, provider=_FakeTranscribeProvider(exc=AssistantRateLimitError("Rate limit."))):
        assert (
            client.post(
                "/api/v1/assistant/transcribe",
                files={"audio": ("v.webm", _FAKE_AUDIO, "audio/webm")},
                data={"language": "en"},
            ).status_code
            == 429
        )

    # Upstream error -> 502 (does not leak raw key)
    with _wired(user=user, provider=_FakeTranscribeProvider(exc=AssistantUpstreamError("Upstream failure."))):
        r_up = client.post(
            "/api/v1/assistant/transcribe",
            files={"audio": ("v.webm", _FAKE_AUDIO, "audio/webm")},
            data={"language": "en"},
        )
        assert r_up.status_code == 502
        assert "fake-key-for-tests" not in r_up.text

    # Per-user rate limit -> 429
    limiter = BoundedUserRateLimiter(max_users=2)
    with _wired(
        user=user,
        settings=_settings(GEMINI_ASSISTANT_TRANSCRIBE_RATE_LIMIT_REQUESTS=1),
        provider=_FakeTranscribeProvider(transcript="Hello"),
        rate_limiter=limiter,
    ):
        assert (
            client.post(
                "/api/v1/assistant/transcribe",
                files={"audio": ("v.webm", _FAKE_AUDIO, "audio/webm")},
                data={"language": "en"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/assistant/transcribe",
                files={"audio": ("v.webm", _FAKE_AUDIO, "audio/webm")},
                data={"language": "en"},
            ).status_code
            == 429
        )
