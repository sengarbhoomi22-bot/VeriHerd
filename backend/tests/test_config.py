"""Configuration-loading tests for production-safe defaults (M11)."""

import pytest

from app.core.config import Settings, get_settings
from app.main import create_application


@pytest.fixture
def clean_debug_env(monkeypatch: pytest.MonkeyPatch):
    """Ensure no ambient DEBUG value leaks into Settings under test."""
    monkeypatch.delenv("DEBUG", raising=False)
    yield
    get_settings.cache_clear()


def test_debug_defaults_to_false(clean_debug_env) -> None:
    """An unset DEBUG environment variable must resolve to False."""
    assert Settings(_env_file=None).DEBUG is False


def test_debug_explicit_false(clean_debug_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Explicit DEBUG=false stays disabled."""
    monkeypatch.setenv("DEBUG", "false")
    assert Settings(_env_file=None).DEBUG is False


def test_debug_explicit_true(clean_debug_env, monkeypatch: pytest.MonkeyPatch) -> None:
    """Explicit DEBUG=true still enables debugging for local development."""
    monkeypatch.setenv("DEBUG", "true")
    assert Settings(_env_file=None).DEBUG is True


def test_application_debug_disabled_by_default(clean_debug_env) -> None:
    """Application construction must not enable debug under safe defaults."""
    get_settings.cache_clear()
    application = create_application()
    try:
        assert application.debug is False
    finally:
        get_settings.cache_clear()


def test_application_debug_enabled_when_configured(
    clean_debug_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Application construction honours an explicit DEBUG=true override."""
    monkeypatch.setenv("DEBUG", "true")
    get_settings.cache_clear()
    application = create_application()
    try:
        assert application.debug is True
    finally:
        get_settings.cache_clear()
