"""Pydantic schemas for animal registry, death lifecycle, and farm transfers."""

from datetime import date, datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

Species = Literal["cow", "buffalo"]
Sex = Literal["female", "male", "unknown"]
AnimalStatus = Literal["active", "transferred", "sold", "deceased", "inactive"]
DeathVerificationStatus = Literal[
    "not_applicable",
    "pending_vet_verification",
    "verified",
    "flagged",
]
TransferStatus = Literal["pending", "completed", "cancelled", "rejected"]


def _strip_optional(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _ensure_tz_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must include timezone information.")
    return value


class AnimalCreate(BaseModel):
    """Request payload for registering an animal on a farm (no colour field per Rev 2.1)."""

    model_config = ConfigDict(extra="forbid")

    pashu_aadhaar_tag: str | None = Field(default=None, max_length=64)
    display_name: str | None = Field(default=None, max_length=120)
    species: Species
    breed: str | None = Field(default=None, max_length=100)
    sex: Sex
    dob: date | None = None
    dob_is_estimated: bool = False
    mother_animal_id: uuid.UUID | None = None

    _clean_tag = field_validator("pashu_aadhaar_tag")(_strip_optional)
    _clean_name = field_validator("display_name")(_strip_optional)
    _clean_breed = field_validator("breed")(_strip_optional)


class AnimalUpdate(BaseModel):
    """Request payload for routine animal profile edits.

    Excludes `current_farm_id`, `status='deceased'`, and all death-verification
    fields so farmers cannot bypass transfers or self-verify deaths.
    """

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    pashu_aadhaar_tag: str | None = Field(default=None, max_length=64)
    display_name: str | None = Field(default=None, max_length=120)
    breed: str | None = Field(default=None, max_length=100)
    sex: Sex | None = None
    dob: date | None = None
    dob_is_estimated: bool | None = None
    mother_animal_id: uuid.UUID | None = None
    status: Literal["active", "sold", "inactive"] | None = None

    _clean_tag = field_validator("pashu_aadhaar_tag")(_strip_optional)
    _clean_name = field_validator("display_name")(_strip_optional)
    _clean_breed = field_validator("breed")(_strip_optional)


class AnimalDeathReportRequest(BaseModel):
    """Request payload to report an animal death (pending vet verification)."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    deceased_at: datetime
    note: str | None = Field(default=None, max_length=1000)

    _check_tz = field_validator("deceased_at")(_ensure_tz_aware)
    _clean_note = field_validator("note")(_strip_optional)


class AnimalDeathVerificationRequest(BaseModel):
    """Vet-only payload to verify or flag a reported animal death."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    death_verification_status: Literal["verified", "flagged"]
    death_verification_note: str | None = Field(default=None, max_length=1000)

    _clean_note = field_validator("death_verification_note")(_strip_optional)


class AnimalResponse(BaseModel):
    """Response payload representing an animal profile."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    current_farm_id: uuid.UUID
    pashu_aadhaar_tag: str | None
    display_name: str | None
    species: Species
    breed: str | None
    sex: Sex
    dob: date | None
    dob_is_estimated: bool
    mother_animal_id: uuid.UUID | None
    status: AnimalStatus
    deceased_at: datetime | None
    death_reported_by_user_id: uuid.UUID | None
    death_verification_status: DeathVerificationStatus
    death_verified_by_vet_id: uuid.UUID | None
    death_verified_at: datetime | None
    death_verification_note: str | None
    created_by_user_id: uuid.UUID
    version: int
    created_at: datetime
    updated_at: datetime


class AnimalListResponse(BaseModel):
    """Paginated list of farm animals."""

    items: list[AnimalResponse]
    total: int
    limit: int
    offset: int


class AnimalTransferCreate(BaseModel):
    """Request payload to initiate a pending transfer from the animal's current farm."""

    model_config = ConfigDict(extra="forbid")

    to_farm_id: uuid.UUID
    notes: str | None = Field(default=None, max_length=1000)

    _clean_notes = field_validator("notes")(_strip_optional)


class AnimalTransferActionRequest(BaseModel):
    """Optional note payload for accept/reject/cancel transfer transitions."""

    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(default=None, max_length=1000)

    _clean_notes = field_validator("notes")(_strip_optional)


class AnimalTransferResponse(BaseModel):
    """Response payload representing an animal transfer record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    animal_id: uuid.UUID
    from_farm_id: uuid.UUID
    to_farm_id: uuid.UUID
    status: TransferStatus
    initiated_by_user_id: uuid.UUID
    approved_by_user_id: uuid.UUID | None
    transferred_at: datetime | None
    notes: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class AnimalTransferListResponse(BaseModel):
    """Paginated list of animal transfer records visible to the caller."""

    items: list[AnimalTransferResponse]
    total: int
    limit: int
    offset: int


class TimelineEntry(BaseModel):
    """Chronological timeline entry scoped to the caller's authorized farm view."""

    entry_type: Literal["reproductive_event", "complication", "transfer"]
    entry_id: uuid.UUID
    farm_id: uuid.UUID
    occurred_at: datetime
    summary: str
    status: str | None = None
    parent_event_id: uuid.UUID | None = None


class AnimalTimelineResponse(BaseModel):
    """Lifetime animal profile with Option A farm-scoped clinical history."""

    animal: AnimalResponse
    entries: list[TimelineEntry]
    visibility_note: str
