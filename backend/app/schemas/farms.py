"""Pydantic schemas for farm and farm-membership management."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

HousingType = Literal["tied", "loose", "mixed", "unknown"]
FarmMembershipRole = Literal["owner", "farmer", "veterinarian", "inspector", "viewer"]
FarmMembershipStatus = Literal["active", "invited", "suspended", "revoked"]


def _strip_required(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value must not be empty or whitespace.")
    return cleaned


class FarmCreate(BaseModel):
    """Request payload for creating a farm."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    cooperative_id: uuid.UUID | None = None
    region: str | None = Field(default=None, max_length=120)
    address_text: str | None = Field(default=None, max_length=1000)
    housing_type: HousingType = "unknown"

    _validate_name = field_validator("name")(_strip_required)


class FarmUpdate(BaseModel):
    """Request payload for updating farm metadata."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    cooperative_id: uuid.UUID | None = None
    region: str | None = Field(default=None, max_length=120)
    address_text: str | None = Field(default=None, max_length=1000)
    housing_type: HousingType | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def validate_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_required(value)


class FarmResponse(BaseModel):
    """Response payload representing a farm."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    cooperative_id: uuid.UUID | None
    name: str
    region: str | None
    address_text: str | None
    housing_type: HousingType
    is_active: bool
    created_at: datetime
    updated_at: datetime


class FarmListResponse(BaseModel):
    """Paginated list of accessible farms."""

    items: list[FarmResponse]
    total: int
    limit: int
    offset: int


class FarmMembershipCreate(BaseModel):
    """Request payload for granting a scoped farm membership."""

    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    membership_role: FarmMembershipRole
    status: FarmMembershipStatus = "active"


class FarmMembershipUpdate(BaseModel):
    """Request payload for updating a farm membership role or status."""

    model_config = ConfigDict(extra="forbid")

    membership_role: FarmMembershipRole | None = None
    status: FarmMembershipStatus | None = None


class FarmMembershipResponse(BaseModel):
    """Response payload representing a farm membership."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    farm_id: uuid.UUID
    membership_role: FarmMembershipRole
    status: FarmMembershipStatus
    granted_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class FarmMembershipListResponse(BaseModel):
    """Paginated list of farm memberships."""

    items: list[FarmMembershipResponse]
    total: int
    limit: int
    offset: int
