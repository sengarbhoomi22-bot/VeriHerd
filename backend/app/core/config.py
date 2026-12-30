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
        DEMO_ENABLED: Enables dedicated read-only demo viewer mode.
        DEMO_USER_AUTH_SUBJECT: Immutable Supabase Auth user UUID (`sub`) for demo mode.
        DEMO_USER_EMAIL: Optional secondary email check for the demo viewer account.
        DEMO_FARM_ID: Optional UUID pinning demo user access to a single farm.
        DEMO_COOPERATIVE_ID: Optional UUID pinning demo user access to a single cooperative.
        SMART_SHED_ENABLED: Feature flag enabling the Phase 2 Smart Shed video pipeline.
        SMART_SHED_STORAGE_DIR: Local filesystem directory for uploaded videos and artifacts.
        SMART_SHED_MAX_UPLOAD_MB: Maximum allowed uploaded video size in megabytes.
        SMART_SHED_MAX_DURATION_SECONDS: Maximum allowed video duration in seconds.
        SMART_SHED_ALLOWED_EXTENSIONS: Allowed video file extensions (JSON array or CSV).
        SMART_SHED_MODEL_WEIGHTS: Path or model identifier for YOLO detection weights.
        SMART_SHED_CONFIDENCE_THRESHOLD: Minimum detection confidence score (0.0–1.0].
        SMART_SHED_IOU_THRESHOLD: IoU threshold for non-maximum suppression (0.0–1.0].
        SMART_SHED_FRAME_STRIDE: Frame sampling interval (1 processes every frame).
        SMART_SHED_TRACKER_CONFIG: ByteTrack tracker configuration file or preset name.
        SMART_SHED_IMAGE_SIZE: Inference image size passed to YOLO (pixels).
        SMART_SHED_DEVICE: Inference device ('auto', 'cpu', 'cuda', 'cuda:0', etc.).
        SMART_SHED_TARGET_CLASSES: Allowed model class IDs (COCO 19 = cow by default).
        SMART_SHED_PIPELINE_VERSION: Pipeline version tag recorded in processing summaries.
        SMART_SHED_BEHAVIOR_ENABLED: Enables Task 5 behaviour recognition and timelines.
        SMART_SHED_BEHAVIOR_CONFIDENCE_THRESHOLD: Minimum confidence to emit non-UNKNOWN behaviour.
        SMART_SHED_BEHAVIOR_MIN_DURATION_SECONDS: Minimum duration before committing a transition.
        SMART_SHED_BEHAVIOR_SMOOTHING_WINDOW: Observation count for temporal smoothing.
        SMART_SHED_BEHAVIOR_MOVEMENT_THRESHOLD: Normalized speed threshold (diag/sec) for WALKING.
        SMART_SHED_BEHAVIOR_INACTIVE_SECONDS: Continuous low-motion seconds for INACTIVE descriptor.
        SMART_SHED_BEHAVIOR_MAX_GAP_SECONDS: Maximum gap before closing segment on occlusion.
        SMART_SHED_BEHAVIOR_OVERLAY_ENABLED: Renders behaviour labels onto annotated video frames.
        SMART_SHED_BEHAVIOR_MODEL_PATH: Optional path to a trained posture/behaviour classifier.
        SMART_SHED_BEHAVIOR_MODEL_CONFIDENCE_THRESHOLD: Validation-calibrated confidence threshold for model abstention.
        SMART_SHED_BEHAVIOR_MODEL_IMGSZ: Input image size passed to the trained posture classifier.
        SMART_SHED_BEHAVIOR_ABSTAIN_EDGE_CLIPPED: Return UNKNOWN for frame-edge clipped detections.
        SMART_SHED_BEHAVIOR_CROP_PADDING: Relative bbox padding applied when cropping animals for classification.
        SMART_SHED_FEEDING_ZONES: JSON array of normalized feeding zones (camera-optional).
        SMART_SHED_WATER_ZONES: JSON array of normalized water zones (camera-optional).
        SMART_SHED_WELFARE_MIN_DURATION_SECONDS: Minimum observed duration for assessment.
        SMART_SHED_WELFARE_MIN_KNOWN_PERCENT: Minimum known-behaviour coverage percent.
        SMART_SHED_WELFARE_MIN_CONFIDENCE: Minimum average confidence for reliable assessment.
        SMART_SHED_WELFARE_MIN_OBSERVATIONS: Minimum deduplicated observations per track.
        SMART_SHED_WELFARE_MAX_GAP_SECONDS: Gap threshold separating distinct observation bouts.
        SMART_SHED_WELFARE_ATTENTION_LYING_BOUT_SECONDS: Prolonged reliable lying bout threshold.
        SMART_SHED_WELFARE_ATTENTION_INACTIVE_SECONDS: Sustained reliable inactivity threshold.
        SMART_SHED_WELFARE_ALERT_MIN_CONFIDENCE: Minimum confidence required to trigger alerts.
        SMART_SHED_WELFARE_ALERT_MIN_RELIABLE_OBSERVATIONS: Minimum reliable observations above alert confidence required to trigger alerts.
        SMART_SHED_WELFARE_SCORING_ENABLED: Optional numerical scoring flag (default False).
        SMART_SHED_WELFARE_SCORE_WEIGHTS: JSON object of configurable indicator weights.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application metadata
    APP_NAME: str = "Vatasara – ReproCare 360"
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

    # Read-only Demo Mode (disabled by default; uses existing viewer/coop_viewer roles)
    DEMO_ENABLED: bool = False
    DEMO_USER_AUTH_SUBJECT: str = ""
    DEMO_USER_EMAIL: str = ""
    DEMO_FARM_ID: str = ""
    DEMO_COOPERATIVE_ID: str = ""

    # AI Assistant (Step 2: backend-only Gemini multilingual text chat)
    GEMINI_API_KEY: str = ""
    GEMINI_ASSISTANT_ENABLED: bool = False
    GEMINI_ASSISTANT_MODEL: str = "gemini-2.5-flash"
    GEMINI_ASSISTANT_TIMEOUT_SECONDS: float = Field(default=20.0, gt=0.0, le=120.0)
    GEMINI_ASSISTANT_MAX_HISTORY_TURNS: int = Field(default=10, ge=0, le=30)
    GEMINI_ASSISTANT_MAX_MESSAGE_LENGTH: int = Field(default=2000, ge=1, le=8000)
    GEMINI_ASSISTANT_RATE_LIMIT_REQUESTS: int = Field(default=20, ge=1, le=300)
    GEMINI_ASSISTANT_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1, le=3600)
    GEMINI_ASSISTANT_MAX_AUDIO_MB: int = Field(default=10, ge=1, le=20)
    GEMINI_ASSISTANT_MAX_AUDIO_SECONDS: int = Field(default=60, ge=5, le=300)
    GEMINI_ASSISTANT_TRANSCRIBE_RATE_LIMIT_REQUESTS: int = Field(default=15, ge=1, le=120)
    GEMINI_ASSISTANT_TRANSCRIBE_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1, le=3600)
    GEMINI_ASSISTANT_TTS_ENABLED: bool = False
    GEMINI_ASSISTANT_TTS_MODEL: str = "gemini-3.8-flash-lite-tts"
    GEMINI_ASSISTANT_TTS_VOICE: str = "Kore"
    GEMINI_ASSISTANT_TTS_MAX_TEXT_LENGTH: int = Field(default=1500, ge=1, le=5000)
    GEMINI_ASSISTANT_TTS_MAX_AUDIO_MB: int = Field(default=10, ge=1, le=20)
    GEMINI_ASSISTANT_TTS_RATE_LIMIT_REQUESTS: int = Field(default=15, ge=1, le=120)
    GEMINI_ASSISTANT_TTS_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1, le=3600)

    # Phase 2 Smart Shed (recorded-video detection & tracking) configuration
    SMART_SHED_ENABLED: bool = False
    SMART_SHED_STORAGE_DIR: str = "data/smart_shed"
    SMART_SHED_MAX_UPLOAD_MB: int = Field(default=100, ge=1)
    SMART_SHED_MAX_DURATION_SECONDS: int = Field(default=300, ge=1)
    SMART_SHED_ALLOWED_EXTENSIONS: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [".mp4", ".avi", ".mov", ".mkv"]
    )
    SMART_SHED_MODEL_WEIGHTS: str = "yolo11n.pt"
    SMART_SHED_CONFIDENCE_THRESHOLD: float = Field(default=0.25, gt=0.0, le=1.0)
    SMART_SHED_IOU_THRESHOLD: float = Field(default=0.45, gt=0.0, le=1.0)
    SMART_SHED_FRAME_STRIDE: int = Field(default=1, ge=1)
    SMART_SHED_TRACKER_CONFIG: str = "bytetrack.yaml"
    SMART_SHED_IMAGE_SIZE: int = Field(default=640, ge=160)
    SMART_SHED_DEVICE: str = "auto"
    SMART_SHED_TARGET_CLASSES: Annotated[list[int], NoDecode] = Field(
        default_factory=lambda: [19]
    )
    SMART_SHED_PIPELINE_VERSION: str = "0.3.0"

    # Phase 2 Task 5: Animal behaviour recognition & temporal monitoring
    SMART_SHED_BEHAVIOR_ENABLED: bool = True
    SMART_SHED_BEHAVIOR_CONFIDENCE_THRESHOLD: float = Field(default=0.45, gt=0.0, le=1.0)
    SMART_SHED_BEHAVIOR_MIN_DURATION_SECONDS: float = Field(default=1.0, ge=0.0)
    SMART_SHED_BEHAVIOR_SMOOTHING_WINDOW: int = Field(default=5, ge=1, le=60)
    SMART_SHED_BEHAVIOR_MOVEMENT_THRESHOLD: float = Field(default=0.05, gt=0.0)
    SMART_SHED_BEHAVIOR_INACTIVE_SECONDS: float = Field(default=15.0, ge=1.0)
    SMART_SHED_BEHAVIOR_MAX_GAP_SECONDS: float = Field(default=2.0, gt=0.0)
    SMART_SHED_BEHAVIOR_OVERLAY_ENABLED: bool = True
    SMART_SHED_BEHAVIOR_MODEL_PATH: str = ""
    SMART_SHED_BEHAVIOR_MODEL_CONFIDENCE_THRESHOLD: float = Field(default=0.85, gt=0.0, le=1.0)
    SMART_SHED_BEHAVIOR_MODEL_IMGSZ: int = Field(default=160, ge=64, le=640)
    SMART_SHED_BEHAVIOR_ABSTAIN_EDGE_CLIPPED: bool = True
    SMART_SHED_BEHAVIOR_CROP_PADDING: float = Field(default=0.10, ge=0.0, le=0.35)
    SMART_SHED_FEEDING_ZONES: str = "[]"
    SMART_SHED_WATER_ZONES: str = "[]"

    # Phase 2 Task 6: Evidence-based welfare assessment engine
    SMART_SHED_WELFARE_MIN_DURATION_SECONDS: float = Field(default=15.0, ge=1.0)
    SMART_SHED_WELFARE_MIN_KNOWN_PERCENT: float = Field(default=60.0, ge=10.0, le=100.0)
    SMART_SHED_WELFARE_MIN_CONFIDENCE: float = Field(default=0.50, gt=0.0, le=1.0)
    SMART_SHED_WELFARE_MIN_OBSERVATIONS: int = Field(default=10, ge=1)
    SMART_SHED_WELFARE_MAX_GAP_SECONDS: float = Field(default=2.0, gt=0.0)
    SMART_SHED_WELFARE_ATTENTION_LYING_BOUT_SECONDS: float = Field(default=300.0, ge=5.0)
    SMART_SHED_WELFARE_ATTENTION_INACTIVE_SECONDS: float = Field(default=180.0, ge=5.0)
    SMART_SHED_WELFARE_ALERT_MIN_CONFIDENCE: float = Field(default=0.65, gt=0.0, le=1.0)
    SMART_SHED_WELFARE_ALERT_MIN_RELIABLE_OBSERVATIONS: int = Field(default=3, ge=1)
    SMART_SHED_WELFARE_SCORING_ENABLED: bool = False
    SMART_SHED_WELFARE_SCORE_WEIGHTS: str = (
        '{"resting_pattern":0.25,"movement_pattern":0.20,'
        '"feeding_activity":0.25,"drinking_activity":0.15,"inactivity":0.15}'
    )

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

    @field_validator("SMART_SHED_ALLOWED_EXTENSIONS", mode="before")
    @classmethod
    def parse_smart_shed_allowed_extensions(cls, value: object) -> list[str]:
        """Parse and normalize allowed video extensions from a list, JSON array, or CSV."""
        if isinstance(value, list):
            raw_items = [str(ext).strip() for ext in value if str(ext).strip()]
        elif isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError(
                        "SMART_SHED_ALLOWED_EXTENSIONS JSON value must be a list."
                    )
                raw_items = [str(ext).strip() for ext in parsed if str(ext).strip()]
            else:
                raw_items = [ext.strip() for ext in raw.split(",") if ext.strip()]
        else:
            raise ValueError(
                "SMART_SHED_ALLOWED_EXTENSIONS must be a list or comma-separated string."
            )

        normalized: list[str] = []
        for ext in raw_items:
            lower = ext.lower()
            normalized.append(lower if lower.startswith(".") else f".{lower}")
        return normalized

    @field_validator("SMART_SHED_TARGET_CLASSES", mode="before")
    @classmethod
    def parse_smart_shed_target_classes(cls, value: object) -> list[int]:
        """Parse target model class IDs from a list, JSON array, or CSV string."""
        if isinstance(value, list):
            raw_items = value
        elif isinstance(value, str):
            raw = value.strip()
            if not raw:
                return []
            if raw.startswith("["):
                parsed = json.loads(raw)
                if not isinstance(parsed, list):
                    raise ValueError(
                        "SMART_SHED_TARGET_CLASSES JSON value must be a list of integers."
                    )
                raw_items = parsed
            else:
                raw_items = [item.strip() for item in raw.split(",") if item.strip()]
        else:
            raise ValueError(
                "SMART_SHED_TARGET_CLASSES must be a list or comma-separated integers."
            )

        classes: list[int] = []
        for item in raw_items:
            class_id = int(item)
            if class_id < 0:
                raise ValueError("Target class IDs must be non-negative integers.")
            classes.append(class_id)
        return classes

    @property
    def is_database_configured(self) -> bool:
        """Return True when a non-empty DATABASE_URL has been supplied."""
        return bool(self.DATABASE_URL.strip())

    @property
    def is_supabase_configured(self) -> bool:
        """Return True when core Supabase configuration values are supplied."""
        return bool(self.SUPABASE_URL.strip() and self.SUPABASE_ANON_KEY.strip())

    @property
    def is_assistant_configured(self) -> bool:
        """Return True when the Gemini assistant is enabled and minimally configured."""
        return bool(
            self.GEMINI_ASSISTANT_ENABLED
            and self.GEMINI_API_KEY.strip()
            and self.GEMINI_ASSISTANT_MODEL.strip()
        )

    @property
    def is_assistant_tts_configured(self) -> bool:
        """Return True when Gemini assistant TTS is enabled and minimally configured."""
        return bool(
            self.GEMINI_ASSISTANT_ENABLED
            and self.GEMINI_ASSISTANT_TTS_ENABLED
            and self.GEMINI_API_KEY.strip()
            and self.GEMINI_ASSISTANT_TTS_MODEL.strip()
        )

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
