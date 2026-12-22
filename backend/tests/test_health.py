"""Foundational health-check and OpenAPI documentation tests."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_check_returns_ok() -> None:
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


def test_openapi_schema_exposes_health_endpoint() -> None:
    """OpenAPI JSON should be served and include the health endpoint."""
    response = client.get("/api/v1/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    assert "/api/v1/health" in schema["paths"]


def test_swagger_docs_reachable() -> None:
    """Swagger UI should load successfully at /docs."""
    response = client.get("/docs")

    assert response.status_code == 200
    assert "swagger" in response.text.lower()
