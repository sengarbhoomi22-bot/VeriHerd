"""FastAPI application entrypoint for VeriHerd – ReproCare 360.

This initialization setup configures:
- Application metadata and Swagger/OpenAPI documentation.
- Environment-driven CORS middleware.
- The foundational `GET /api/v1/health` (liveness) and `GET /api/v1/ready`
  (database readiness) endpoints.
- Phase 1 domain routers (`api_v1_router`) and Phase 2 Smart Shed router
  mounted under `API_V1_PREFIX`.
"""

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import text

from app.api.v1.endpoints.smart_shed import router as smart_shed_router
from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.db.session import get_engine


class HealthResponse(BaseModel):
    """Response payload for the service health-check endpoint."""

    status: str
    service: str
    version: str
    environment: str
    database_configured: bool
    supabase_configured: bool


class ReadinessResponse(BaseModel):
    """Response payload for the database readiness-check endpoint."""

    status: str
    database: str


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
        # Fetch settings fresh on each request for testability
        current_settings = get_settings()
        return HealthResponse(
            status="ok",
            service=current_settings.APP_NAME,
            version=current_settings.APP_VERSION,
            environment=current_settings.ENVIRONMENT,
            database_configured=current_settings.is_database_configured,
            supabase_configured=current_settings.is_supabase_configured,
        )

    @application.get(
        f"{settings.API_V1_PREFIX}/ready",
        response_model=ReadinessResponse,
        tags=["Health"],
        summary="Database readiness check",
        description=(
            "Verify that the service can reach its configured PostgreSQL "
            "database with a lightweight `SELECT 1` query. Returns 503 when "
            "the database is unreachable or `DATABASE_URL` is not configured."
        ),
    )
    def readiness_check() -> ReadinessResponse:
        """Return readiness status without exposing connection details."""
        try:
            engine = get_engine()
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database is not ready.",
            )
        return ReadinessResponse(status="ready", database="ok")

    # Phase 1 domain routers
    application.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)
    # Phase 2 Smart Shed recorded-video detection, tracking, behaviour & welfare endpoints
    application.include_router(smart_shed_router, prefix=settings.API_V1_PREFIX)

    return application


app = create_application()
