"""FastAPI application entrypoint for VeriHerd – ReproCare 360.

This initialization setup configures:
- Application metadata and Swagger/OpenAPI documentation.
- Environment-driven CORS middleware.
- The foundational `GET /api/v1/health` endpoint.

Domain routers will be mounted under `API_V1_PREFIX` in future phases.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.api.v1.endpoints.smart_shed import router as smart_shed_router
from app.core.config import get_settings


class HealthResponse(BaseModel):
    """Response payload for the service health-check endpoint."""

    status: str
    service: str
    version: str
    environment: str
    database_configured: bool
    supabase_configured: bool


def create_application() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description=(
            "Backend API foundation for VeriHerd – ReproCare 360, a dairy "
            "reproductive care, recovery tracking, and verifiable welfare platform."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        debug=settings.DEBUG,
    )

    if settings.ALLOWED_ORIGINS:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=settings.ALLOWED_ORIGINS,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @application.get(
        f"{settings.API_V1_PREFIX}/health",
        response_model=HealthResponse,
        tags=["Health"],
        summary="Service health check",
        description=(
            "Verify that the VeriHerd backend API is running and report whether "
            "database and Supabase environment variables are configured."
        ),
    )
    def health_check() -> HealthResponse:
        """Return basic runtime health status without exposing secrets."""
        return HealthResponse(
            status="ok",
            service=settings.APP_NAME,
            version=settings.APP_VERSION,
            environment=settings.ENVIRONMENT,
            database_configured=settings.is_database_configured,
            supabase_configured=settings.is_supabase_configured,
        )

    # Phase 2 Smart Shed recorded-video detection & tracking endpoints
    application.include_router(smart_shed_router, prefix=settings.API_V1_PREFIX)

    return application


app = create_application()
