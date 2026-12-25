"""Pydantic schemas for media metadata, recovery cases, follow-ups, and reminders."""

from datetime import date, datetime
import re
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

MediaPurpose = Literal[
    "prescription",
    "followup_evidence",
    "field_check_evidence",
    "calf_handover_photo",
    "calf_survival_photo",
    "passport_pdf",
]
MediaStatus = Literal["active", "quarantined", "deleted"]
ALLOWED_MIME_TYPES: frozenset[str] = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
        "application/pdf",
    }
)
MAX_MEDIA_SIZE_BYTES = 20 * 1024 * 1024  # 20 MiB metadata validation ceiling
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

RecoveryCaseStatus = Literal["planned", "completed", "overdue", "not_verified"]
FollowupStatus = Literal[
    "planned",
    "completed",
    "overdue",
    "not_verified",
    "cancelled",
]
ReminderType = Literal["upcoming_due", "due_today", "overdue_followup"]
ReminderStatus = Literal[
    "pending",
    "dispatched",
    "acknowledged",
    "cancelled",
    "failed",
]


def _strip_required(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value must not be empty or whitespace.")
    return cleaned


def _strip_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _ensure_tz_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must include timezone information.")
    return value


# ---------------------------------------------------------------------------
# Media metadata (metadata-only per Decision 3)
# ---------------------------------------------------------------------------


class MediaFileCreate(BaseModel):
    """Metadata-only registration payload (no uploads, URLs, or client object keys)."""

    model_config = ConfigDict(extra="forbid")

    purpose: MediaPurpose
    original_filename: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    size_bytes: int = Field(gt=0, le=MAX_MEDIA_SIZE_BYTES)
    sha256_checksum: str | None = Field(default=None, min_length=64, max_length=64)

    _clean_filename = field_validator("original_filename")(_strip_required)

    @field_validator("mime_type")
    @classmethod
    def validate_mime(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in ALLOWED_MIME_TYPES:
            raise ValueError(
                f"Unsupported mime_type. Allowed: {sorted(ALLOWED_MIME_TYPES)}."
            )
        return normalized

    @field_validator("sha256_checksum")
    @classmethod
    def validate_checksum(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().lower()
        if not _SHA256_RE.match(normalized):
            raise ValueError("sha256_checksum must be 64 lowercase hex characters.")
        return normalized


class MediaFileResponse(BaseModel):
    """Private media metadata response (no public or signed URLs)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    farm_id: uuid.UUID
    uploaded_by_user_id: uuid.UUID
    storage_bucket: str
    object_key: str
    purpose: MediaPurpose
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256_checksum: str | None
    visibility: Literal["private"]
    status: MediaStatus
    created_at: datetime
    updated_at: datetime


class MediaSignedUrlResponse(BaseModel):
    """Short-lived server-issued signed URL for private Supabase Storage access."""

    media_id: uuid.UUID
    storage_bucket: str
    object_key: str
    http_method: Literal["PUT", "GET"]
    signed_url: str
    token: str | None = None
    expires_in_seconds: int = Field(ge=60, le=900)


# ---------------------------------------------------------------------------
# Recovery cases
# ---------------------------------------------------------------------------


class RecoveryCaseCreate(BaseModel):
    """Open a recovery case tied to a reproductive event (Decision 2)."""

    model_config = ConfigDict(extra="forbid")

    due_date: date
    assigned_vet_id: uuid.UUID | None = None
    opened_at: datetime | None = None

    @field_validator("opened_at")
    @classmethod
    def check_opened_at_tz(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return _ensure_tz_aware(value)


class RecoveryCaseUpdate(BaseModel):
    """Routine recovery-case edits (excludes closure and verification fields)."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    due_date: date | None = None
    assigned_vet_id: uuid.UUID | None = None
    status: Literal["planned", "not_verified"] | None = None


class RecoveryCaseCloseRequest(BaseModel):
    """Vet-only closure request setting `status='completed'`."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    closure_note: str | None = Field(default=None, max_length=2000)

    _clean_note = field_validator("closure_note")(_strip_optional)


class RecoveryCaseResponse(BaseModel):
    """Recovery case response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    animal_id: uuid.UUID
    farm_id: uuid.UUID
    linked_event_id: uuid.UUID
    opened_at: datetime
    due_date: date | None
    status: RecoveryCaseStatus
    assigned_vet_id: uuid.UUID | None
    closed_at: datetime | None
    closed_by_vet_id: uuid.UUID | None
    closure_note: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class RecoveryCaseListResponse(BaseModel):
    """Paginated list of farm recovery cases."""

    items: list[RecoveryCaseResponse]
    total: int
    limit: int
    offset: int


# ---------------------------------------------------------------------------
# Follow-ups (includes 'cancelled' per Decision 1)
# ---------------------------------------------------------------------------


class FollowupCreate(BaseModel):
    """Schedule a follow-up check against a recovery case."""

    model_config = ConfigDict(extra="forbid")

    due_at: datetime
    notes: str | None = Field(default=None, max_length=2000)
    reminder_recipient_user_id: uuid.UUID | None = None

    _check_due = field_validator("due_at")(_ensure_tz_aware)
    _clean_notes = field_validator("notes")(_strip_optional)


class FollowupCompleteRequest(BaseModel):
    """Complete a follow-up with observation notes and optional evidence metadata ID."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    completed_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)
    evidence_file_id: uuid.UUID | None = None

    @field_validator("completed_at")
    @classmethod
    def check_completed_tz(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return _ensure_tz_aware(value)

    _clean_notes = field_validator("notes")(_strip_optional)


class FollowupCancelRequest(BaseModel):
    """Explicit auditable cancellation payload for a follow-up (Decision 1)."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    reason: str | None = Field(default=None, max_length=1000)

    _clean_reason = field_validator("reason")(_strip_optional)


class FollowupVerificationRequest(BaseModel):
    """Vet-only verification payload for a completed follow-up."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    notes: str | None = Field(default=None, max_length=2000)

    _clean_notes = field_validator("notes")(_strip_optional)


class FollowupResponse(BaseModel):
    """Follow-up response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    recovery_case_id: uuid.UUID
    farm_id: uuid.UUID
    due_at: datetime
    completed_at: datetime | None
    status: FollowupStatus
    performed_by_user_id: uuid.UUID | None
    verified_by_vet_id: uuid.UUID | None
    verified_at: datetime | None
    notes: str | None
    evidence_file_id: uuid.UUID | None
    version: int
    created_at: datetime
    updated_at: datetime


class FollowupListResponse(BaseModel):
    """Paginated list of follow-ups."""

    items: list[FollowupResponse]
    total: int
    limit: int
    offset: int


# ---------------------------------------------------------------------------
# Reminders (DB-backed per Decision 5)
# ---------------------------------------------------------------------------


class ReminderJobResponse(BaseModel):
    """DB-backed reminder record response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    recovery_case_id: uuid.UUID
    followup_id: uuid.UUID | None
    farm_id: uuid.UUID
    recipient_user_id: uuid.UUID
    reminder_type: ReminderType
    scheduled_for: datetime
    idempotency_key: str
    status: ReminderStatus
    attempt_count: int
    last_attempt_at: datetime | None
    dispatched_at: datetime | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class ReminderJobListResponse(BaseModel):
    """Paginated list of farm reminder jobs."""

    items: list[ReminderJobResponse]
    total: int
    limit: int
    offset: int


class OverdueSyncResponse(BaseModel):
    """Summary returned by idempotent overdue synchronization."""

    overdue_followups_marked: int
    overdue_cases_marked: int
    reminders_created: int
