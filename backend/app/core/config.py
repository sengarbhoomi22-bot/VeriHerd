"""Centralized application configuration powered by Pydantic Settings.

All runtime settings are loaded from environment variables or a local `.env`
file inside `backend/`. No real credentials are hardcoded in this module.
"""

from functools import lru_cache
import json
from typing import Annotated
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings validated at startup.

    Attributes:
        APP_NAME: Human-readable service title shown in OpenAPI docs.
        APP_VERSION: Semantic version of the backend API.
        ENVIRONMENT: Deployment environment name (e.g., development, staging, production).
        DEBUG: Enables debug behaviors when True. Defaults to False; enable
            only for local development.
        API_V1_PREFIX: Base URL prefix for version 1 API endpoints.
        ALLOWED_ORIGINS: Allowed CORS origins as a list or comma-separated string.
        DATABASE_URL: SQLAlchemy connection string for PostgreSQL.
        SUPABASE_URL: Supabase project URL (placeholder until configured).
        SUPABASE_ANON_KEY: Supabase public anonymous key.
        SUPABASE_SERVICE_ROLE_KEY: Supabase privileged server key (backend-only).
        SUPABASE_JWT_AUDIENCE: Expected `aud` claim on Supabase access tokens.
        SUPABASE_JWT_ISSUER: Optional override for JWT `iss` (defaults to `<SUPABASE_URL>/auth/v1`).
        SUPABASE_JWKS_URL: Optional override for JWKS URL (defaults to `<SUPABASE_URL>/auth/v1/.well-known/jwks.json`).
        SUPABASE_JWT_ALGORITHMS: Strictly restricted to `["ES256"]`.
        JWT_LEEWAY_SECONDS: Allowed clock skew leeway when validating token timestamps.
        JWT_JWKS_CACHE_SECONDS: TTL for cached JWKS key sets.
        JWT_JWKS_TIMEOUT_SECONDS: HTTP timeout for fetching JWKS keys.
        SUPABASE_STORAGE_BUCKET: Default Supabase Storage bucket name for documents/media.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application metadata
    APP_NAME: str = "VeriHerd – ReproCare 360"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    # CORS configuration (supports JSON array or comma-separated string in .env)
    ALLOWED_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ]
    )

    # PostgreSQL / SQLAlchemy configuration
    DATABASE_URL: str = ""

    # Supabase configuration placeholders (authentication and file storage)
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_AUDIENCE: str = "authenticated"
    SUPABASE_JWT_ISSUER: str = ""
    SUPABASE_JWKS_URL: str = ""
    SUPABASE_JWT_ALGORITHMS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["ES256"]
    )
    JWT_LEEWAY_SECONDS: int = Field(default=10, ge=0, le=60)
    JWT_JWKS_CACHE_SECONDS: int = Field(default=300, ge=0, le=3600)
    JWT_JWKS_TIMEOUT_SECONDS: float = Field(default=5.0, gt=0.0, le=30.0)
    SUPABASE_STORAGE_BUCKET: str = ""

    @field_validator("SUPABASE_JWT_ALGORITHMS", mode="before")
    @classmethod
    def parse_jwt_algorithms(cls, value: object) -> list[str]:
        """Parse and enforce ES256-only JWT verification (no HS256 or alg=none)."""
        if isinstance(value, list):
            algorithms = [str(item).strip().upper() for item in value if str(item).strip()]
        elif isinstance(value, str):
            raw = value.strip()
            if not raw:
                algorithms = []
            elif raw.startswith("["):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError("SUPABASE_JWT_ALGORITHMS must be a list containing only 'ES256'.")
                algorithms = [str(item).strip().upper() for item in parsed if str(item).strip()]
            else:
                algorithms = [item.strip().upper() for item in raw.split(",") if item.strip()]
        else:
            raise ValueError("SUPABASE_JWT_ALGORITHMS must be a list or comma-separated string.")

        if algorithms != ["ES256"]:
            raise ValueError(
                "Only 'ES256' is permitted for SUPABASE_JWT_ALGORITHMS (asymmetric JWKS verification)."
            )
        return algorithms

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def parse_allowed_origins(cls, value: object) -> list[str]:
        """Parse ALLOWED_ORIGINS from a list, JSON array string, or CSV string."""
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]

        if isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [str(origin).strip() for origin in parsed if str(origin).strip()]
            return [origin.strip() for origin in raw.split(",") if origin.strip()]

        raise ValueError("ALLOWED_ORIGINS must be a list of URLs or a comma-separated string.")

    @property
    def is_database_configured(self) -> bool:
        """Return True when a non-empty DATABASE_URL has been supplied."""
        return bool(self.DATABASE_URL.strip())

    @property
    def is_supabase_configured(self) -> bool:
        """Return True when core Supabase configuration values are supplied."""
        return bool(self.SUPABASE_URL.strip() and self.SUPABASE_ANON_KEY.strip())

    @property
    def effective_jwt_issuer(self) -> str:
        """Return the configured JWT issuer or derive it from SUPABASE_URL."""
        explicit = self.SUPABASE_JWT_ISSUER.strip().rstrip("/")
        if explicit:
            return explicit
        base_url = self.SUPABASE_URL.strip().rstrip("/")
        return f"{base_url}/auth/v1" if base_url else ""

    @property
    def effective_jwks_url(self) -> str:
        """Return the configured JWKS URL or derive it from SUPABASE_URL."""
        explicit = self.SUPABASE_JWKS_URL.strip()
        if explicit:
            return explicit
        base_url = self.SUPABASE_URL.strip().rstrip("/")
        return f"{base_url}/auth/v1/.well-known/jwks.json" if base_url else ""

    @property
    def is_jwt_verification_configured(self) -> bool:
        """Return True when ES256 JWKS verification settings are complete and use HTTPS."""
        jwks_url = self.effective_jwks_url
        parsed_jwks = urlparse(jwks_url)
        jwks_is_https = parsed_jwks.scheme == "https" and bool(parsed_jwks.netloc)
        return bool(
            jwks_is_https
            and self.effective_jwt_issuer
            and self.SUPABASE_JWT_AUDIENCE.strip()
        )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance for the running process."""
    return Settings()
