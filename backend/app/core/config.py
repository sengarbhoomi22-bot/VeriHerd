"""Centralized application configuration powered by Pydantic Settings.

All runtime settings are loaded from environment variables or a local `.env`
file inside `backend/`. No real credentials are hardcoded in this module.
"""

from functools import lru_cache
import json
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings validated at startup.

    Attributes:
        APP_NAME: Human-readable service title shown in OpenAPI docs.
        APP_VERSION: Semantic version of the backend API.
        ENVIRONMENT: Deployment environment name (e.g., development, staging, production).
        DEBUG: Enables debug behaviors when True. Disable in production.
        API_V1_PREFIX: Base URL prefix for version 1 API endpoints.
        ALLOWED_ORIGINS: Allowed CORS origins as a list or comma-separated string.
        DATABASE_URL: SQLAlchemy connection string for PostgreSQL.
        SUPABASE_URL: Supabase project URL (placeholder until configured).
        SUPABASE_ANON_KEY: Supabase public anonymous key.
        SUPABASE_SERVICE_ROLE_KEY: Supabase privileged server key (backend-only).
        SUPABASE_JWT_SECRET: Secret used to verify Supabase-issued JWTs.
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
    DEBUG: bool = True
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
    SUPABASE_JWT_SECRET: str = ""
    SUPABASE_STORAGE_BUCKET: str = ""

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


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance for the running process."""
    return Settings()
