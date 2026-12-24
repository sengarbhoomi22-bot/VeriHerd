"""Pydantic schemas for NGO governance, calf registration, and male-calf adoption."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

NgoVerificationStatus = Literal["pending", "verified", "suspended", "rejected"]
NgoMembershipRole = Literal["ngo_admin", "ngo_staff"]
NgoMembershipStatus = Literal["active", "suspended", "revoked"]
CalfSex = Literal["male", "female", "unknown"]
CalfRegistrationStatus = Literal[
    "registered",
    "listed_for_adoption",
    "adopted",
    "retained",
    "deceased",
    "not_verified",
]
AdoptionListingStatus = Literal[
    "listed",
    "claimed",
    "handover_completed",
    "survival_confirmed",
    "withdrawn",
    "cancelled",
]
SurvivalCheckStatus = Literal[
    "pending",
    "confirmed_alive",
    "not_verified",
    "concern_flagged",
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


class NgoOrganizationCreate(BaseModel):
    """Any active user may submit an NGO registration (always starts `'pending'`)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=200)
    registration_no: str | None = Field(default=None, max_length=100)
    region: str | None = Field(default=None, max_length=120)
    contact_name: str | None = Field(default=None, max_length=120)
    contact_phone: str | None = Field(default=None, max_length=30)

    _v_name = field_validator("name")(_strip_required)
    _v_reg = field_validator("registration_no")(_strip_optional)
    _v_region = field_validator("region")(_strip_optional)
    _v_cname = field_validator("contact_name")(_strip_optional)
    _v_cphone = field_validator("contact_phone")(_strip_optional)


class NgoVerificationRequest(BaseModel):
    """Platform-admin verification decision for an NGO organization."""

    model_config = ConfigDict(extra="forbid")

    verification_status: Literal["verified", "suspended", "rejected"]
    verification_note: str | None = Field(default=None, max_length=1000)

    _v_note = field_validator("verification_note")(_strip_optional)

    @model_validator(mode="after")
    def require_note_on_reject(self) -> "NgoVerificationRequest":
        if self.verification_status == "rejected" and not self.verification_note:
            raise ValueError(
                "verification_note is required when rejecting an NGO organization."
            )
        return self


class NgoOrganizationResponse(BaseModel):
    """NGO organization response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    registration_no: str | None
    region: str | None
    contact_name: str | None
    contact_phone: str | None
    verification_status: NgoVerificationStatus
    verified_by_user_id: uuid.UUID | None
    verified_at: datetime | None
    verification_note: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class NgoOrganizationListResponse(BaseModel):
    """Paginated list of NGO organizations."""

    items: list[NgoOrganizationResponse]
    total: int
    limit: int
    offset: int


class NgoMembershipCreate(BaseModel):
    """Assign a user to an NGO organization."""

    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    membership_role: NgoMembershipRole


class NgoMembershipResponse(BaseModel):
    """NGO membership response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    ngo_organization_id: uuid.UUID
    membership_role: NgoMembershipRole
    status: NgoMembershipStatus
    granted_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class NgoMembershipListResponse(BaseModel):
    """Paginated list of NGO memberships."""

    items: list[NgoMembershipResponse]
    total: int
    limit: int
    offset: int


class CalfCreate(BaseModel):
    """Register a newborn calf on an authorized farm."""

    model_config = ConfigDict(extra="forbid")

    mother_animal_id: uuid.UUID
    calving_event_id: uuid.UUID | None = None
    calf_animal_id: uuid.UUID | None = None
    sex: CalfSex
    born_at: datetime

    _v_born = field_validator("born_at")(_ensure_tz_aware)

    @model_validator(mode="after")
    def validate_not_mother(self) -> "CalfCreate":
        if (
            self.calf_animal_id is not None
            and self.calf_animal_id == self.mother_animal_id
        ):
            raise ValueError("calf_animal_id cannot equal mother_animal_id.")
        return self


class CalfResponse(BaseModel):
    """Calf record response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    farm_id: uuid.UUID
    mother_animal_id: uuid.UUID
    calving_event_id: uuid.UUID | None
    calf_animal_id: uuid.UUID | None
    sex: CalfSex
    born_at: datetime
    registration_status: CalfRegistrationStatus
    created_by_user_id: uuid.UUID
    version: int
    created_at: datetime
    updated_at: datetime


class CalfListResponse(BaseModel):
    """Paginated list of farm calves."""

    items: list[CalfResponse]
    total: int
    limit: int
    offset: int


class CalfAdoptionCreate(BaseModel):
    """List a male calf for verified NGO adoption (Decision 2)."""

    model_config = ConfigDict(extra="forbid")

    transport_notes: str | None = Field(default=None, max_length=1000)

    _v_notes = field_validator("transport_notes")(_strip_optional)


class CalfAdoptionClaimRequest(BaseModel):
    """Verified active NGO member claims a listed male calf."""

    model_config = ConfigDict(extra="forbid")

    ngo_organization_id: uuid.UUID
    version: int = Field(ge=1)
    transport_notes: str | None = Field(default=None, max_length=1000)

    _v_notes = field_validator("transport_notes")(_strip_optional)


class CalfAdoptionHandoverRequest(BaseModel):
    """Record handover of a claimed calf."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    handover_at: datetime | None = None
    transport_notes: str | None = Field(default=None, max_length=1000)
    handover_file_id: uuid.UUID | None = None

    @field_validator("handover_at")
    @classmethod
    def check_handover_tz(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return _ensure_tz_aware(value)

    _v_notes = field_validator("transport_notes")(_strip_optional)


class CalfAdoptionSurvivalCheckRequest(BaseModel):
    """Record post-handover survival check."""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1)
    survival_check_status: Literal["confirmed_alive", "not_verified", "concern_flagged"]
    survival_checked_at: datetime | None = None
    survival_notes: str | None = Field(default=None, max_length=1000)
    survival_check_file_id: uuid.UUID | None = None

    @field_validator("survival_checked_at")
    @classmethod
    def check_survival_tz(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return _ensure_tz_aware(value)

    _v_notes = field_validator("survival_notes")(_strip_optional)


class CalfAdoptionResponse(BaseModel):
    """Calf adoption workflow response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    calf_id: uuid.UUID
    farm_id: uuid.UUID
    listing_status: AdoptionListingStatus
    claiming_ngo_id: uuid.UUID | None
    claiming_ngo_user_id: uuid.UUID | None
    listed_at: datetime
    claimed_at: datetime | None
    handover_at: datetime | None
    transport_notes: str | None
    handover_file_id: uuid.UUID | None
    survival_check_status: SurvivalCheckStatus
    survival_checked_at: datetime | None
    survival_check_file_id: uuid.UUID | None
    survival_notes: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class CalfAdoptionListResponse(BaseModel):
    """Paginated list of calf adoption records."""

    items: list[CalfAdoptionResponse]
    total: int
    limit: int
    offset: int
