"""Pydantic schemas for cooperative and cooperative-membership management."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator

CooperativeMembershipRole = Literal["coop_admin", "coop_analyst", "coop_viewer"]
CooperativeMembershipStatus = Literal["active", "suspended", "revoked"]


def _strip_required(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value must not be empty or whitespace.")
    return cleaned


class CooperativeCreate(BaseModel):
    """Request payload for creating a cooperative (`platform_admin` only)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    code: str = Field(min_length=1, max_length=50)
    region: str | None = Field(default=None, max_length=120)

    _validate_name = field_validator("name")(_strip_required)
    _validate_code = field_validator("code")(_strip_required)


class CooperativeUpdate(BaseModel):
    """Request payload for updating cooperative metadata."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    region: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def validate_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _strip_required(value)


class CooperativeResponse(BaseModel):
    """Response payload representing a cooperative."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    code: str
    region: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CooperativeListResponse(BaseModel):
    """Paginated list of accessible cooperatives."""

    items: list[CooperativeResponse]
    total: int
    limit: int
    offset: int


class CooperativeMembershipCreate(BaseModel):
    """Request payload for granting a scoped cooperative membership."""

    model_config = ConfigDict(extra="forbid")

    user_id: uuid.UUID
    membership_role: CooperativeMembershipRole
    status: CooperativeMembershipStatus = "active"


class CooperativeMembershipUpdate(BaseModel):
    """Request payload for updating a cooperative membership role or status."""

    model_config = ConfigDict(extra="forbid")

    membership_role: CooperativeMembershipRole | None = None
    status: CooperativeMembershipStatus | None = None


class CooperativeMembershipResponse(BaseModel):
    """Response payload representing a cooperative membership."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    cooperative_id: uuid.UUID
    membership_role: CooperativeMembershipRole
    status: CooperativeMembershipStatus
    granted_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class CooperativeMembershipListResponse(BaseModel):
    """Paginated list of cooperative memberships."""

    items: list[CooperativeMembershipResponse]
    total: int
    limit: int
    offset: int
