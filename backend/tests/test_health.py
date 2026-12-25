"""Foundational health-check, readiness, and OpenAPI documentation tests."""

from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> TestClient:
    """Return a TestClient for the FastAPI application."""
    return TestClient(app)


def test_health_check_returns_ok(client: TestClient) -> None:
    """GET /api/v1/health should succeed without external credentials."""
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert isinstance(payload["service"], str) and payload["service"]
    assert isinstance(payload["version"], str) and payload["version"]
    assert isinstance(payload["environment"], str) and payload["environment"]
    assert isinstance(payload["database_configured"], bool)
    assert isinstance(payload["supabase_configured"], bool)


def test_health_check_does_not_expose_secrets(client: TestClient) -> None:
    """Health response must not expose secret configuration values."""
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()

    # Ensure no sensitive keys are in the response
    sensitive_keys = ["database_url", "supabase_anon_key", "supabase_service_role_key"]
    for key in sensitive_keys:
        assert key not in payload, f"Health response exposes secret: {key}"


def test_readiness_endpoint_exists(client: TestClient) -> None:
    """GET /api/v1/ready endpoint should be registered."""
    # The endpoint should exist and return proper response
    response = client.get("/api/v1/ready")
    # Either 200 (ready) or 503 (not ready) - either means endpoint exists
    assert response.status_code in (200, 503)


def test_readiness_check_with_database_available(client: TestClient) -> None:
    """Readiness check returns 200 when database is reachable."""
    # Mock the database connection to succeed
    with patch("app.main.get_engine") as mock_get_engine:
        mock_engine = MagicMock()
        mock_connection = MagicMock()
        mock_engine.connect.return_value.__enter__ = MagicMock(
            return_value=mock_connection
        )
        mock_engine.connect.return_value.__exit__ = MagicMock(return_value=False)
        mock_get_engine.return_value = mock_engine

        response = client.get("/api/v1/ready")

        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "ready"
        assert payload["database"] == "ok"


def test_readiness_check_with_database_unavailable(client: TestClient) -> None:
    """Readiness check returns 503 when database is unreachable."""
    # Mock the database connection to fail
    with patch("app.main.get_engine") as mock_get_engine:
        mock_engine = MagicMock()
        mock_engine.connect.side_effect = Exception("Connection refused")
        mock_get_engine.return_value = mock_engine

        response = client.get("/api/v1/ready")

        assert response.status_code == 503
        payload = response.json()
        assert "detail" in payload
        assert payload["detail"] == "Database is not ready."


def test_readiness_does_not_expose_connection_details(client: TestClient) -> None:
    """Readiness error response must not expose connection strings or credentials."""
    with patch("app.main.get_engine") as mock_get_engine:
        mock_engine = MagicMock()
        # Simulate a connection error with sensitive details
        mock_engine.connect.side_effect = Exception(
            "postgresql+psycopg://user:password@localhost:5432/db"
        )
        mock_get_engine.return_value = mock_engine

        response = client.get("/api/v1/ready")

        assert response.status_code == 503
        payload = response.json()
        response_text = str(payload).lower()

        # Ensure no connection strings or credentials leak
        assert "postgresql" not in response_text
        assert "password" not in response_text
        assert "localhost" not in response_text


def test_liveness_does_not_require_database(client: TestClient) -> None:
    """Liveness /health should work even without database configured."""
    # This tests that health endpoint works without DATABASE_URL
    # by mocking the settings to report database not configured
    with patch("app.main.get_settings") as mock_settings:
        mock_settings.return_value.APP_NAME = "VeriHerd API"
        mock_settings.return_value.APP_VERSION = "1.0.0"
        mock_settings.return_value.ENVIRONMENT = "test"
        mock_settings.return_value.is_database_configured = False
        mock_settings.return_value.is_supabase_configured = False

        response = client.get("/api/v1/health")

        assert response.status_code == 200
        payload = response.json()
        assert payload["database_configured"] is False


def test_openapi_schema_exposes_health_and_ready_endpoints(client: TestClient) -> None:
    """OpenAPI JSON should expose both health and ready endpoints."""
    response = client.get("/api/v1/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/ready" in schema["paths"]


def test_swagger_docs_reachable(client: TestClient) -> None:
    """Swagger UI should load successfully at /docs."""
    response = client.get("/docs")

    assert response.status_code == 200
    assert "swagger" in response.text.lower()