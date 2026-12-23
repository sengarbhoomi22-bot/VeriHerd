"""Pydantic schemas for complication categories, reproductive events, and complications."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

ReproductiveEventType = Literal[
    "service_ai",
    "pregnancy_check",
    "calving",
    "complication",
]
VerificationStatus = Literal["not_verified", "verified", "flagged"]
ComplicationSeverity = Literal["mild", "moderate", "severe", "unknown"]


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


class ComplicationCategoryCreate(BaseModel):
    """Request payload for creating a controlled complication category."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=160)
    group_name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=1000)

    _v_code = field_validator("code")(_strip_required)
    _v_label = field_validator("label")(_strip_required)
    _v_group = field_validator("group_name")(_strip_required)
    _v_desc = field_validator("description")(_strip_optional)


class ComplicationCategoryUpdate(BaseModel):
    """Request payload for administrative edits to a complication category.

    Clinical approval (`is_vet_approved`, `approved_by_user_id`, `approved_at`)
    is intentionally excluded so `platform_admin` cannot self-approve or
    overwrite clinical approval state via administrative category updates.
    """

    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, min_length=1, max_length=160)
    group_name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None

    @field_validator("label", "group_name")
    @classmethod
    def validate_optional_required(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_required(value)

    _v_desc = field_validator("description")(_strip_optional)


class ComplicationCategoryResponse(BaseModel):
    """Response payload representing a complication category."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    label: str
    group_name: str
    description: str | None
    is_vet_approved: bool
    approved_by_user_id: uuid.UUID | None
    approved_at: datetime | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class ComplicationCategoryListResponse(BaseModel):
    """Paginated list of complication categories."""

    items: list[ComplicationCategoryResponse]
    total: int
    limit: int
    offset: int


class ReproductiveEventCreate(BaseModel):
    """Request payload for recording a reproductive event on an animal."""

    model_config = ConfigDict(extra="forbid")

    event_type: ReproductiveEventType
    occurred_at: datetime
    notes: str | None = Field(default=None, max_length=2000)

    _check_tz = field_validator("occurred_at")(_ensure_tz_aware)
    _clean_notes = field_validator("notes")(_strip_optional)


class ReproductiveEventVerificationRequest(BaseModel):
    """Vet-only payload to verify or flag a reproductive event."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    vet_verification_status: Literal["verified", "flagged"]
    verification_note: str | None = Field(default=None, max_length=1000)

    _clean_note = field_validator("verification_note")(_strip_optional)


class ReproductiveEventResponse(BaseModel):
    """Response payload representing a reproductive event."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    animal_id: uuid.UUID
    farm_id: uuid.UUID
    event_type: ReproductiveEventType
    occurred_at: datetime
    notes: str | None
    created_by_user_id: uuid.UUID
    vet_verification_status: VerificationStatus
    verified_by_vet_id: uuid.UUID | None
    verified_at: datetime | None
    verification_note: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class ReproductiveEventListResponse(BaseModel):
    """Paginated list of reproductive events."""

    items: list[ReproductiveEventResponse]
    total: int
    limit: int
    offset: int


class ComplicationCreate(BaseModel):
    """Request payload for recording a complication linked to a reproductive event."""

    model_config = ConfigDict(extra="forbid")

    category_id: uuid.UUID
    severity: ComplicationSeverity = "unknown"
    description: str | None = Field(default=None, max_length=2000)

    _clean_desc = field_validator("description")(_strip_optional)


class ComplicationVerificationRequest(BaseModel):
    """Vet-only payload to approve/verify a complication's controlled category."""

    model_config = ConfigDict(extra="forbid")

    vet_approved_category: bool


class ComplicationResponse(BaseModel):
    """Response payload representing a recorded complication."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reproductive_event_id: uuid.UUID
    farm_id: uuid.UUID
    category_id: uuid.UUID
    severity: ComplicationSeverity
    description: str | None
    vet_approved_category: bool
    verified_by_vet_id: uuid.UUID | None
    verified_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ComplicationListResponse(BaseModel):
    """List of complications linked to a reproductive event."""

    items: list[ComplicationResponse]
