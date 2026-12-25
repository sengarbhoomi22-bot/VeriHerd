"""Pydantic response schemas for authenticated identity endpoints."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


class UserProvisionRequest(BaseModel):
    """Optional safe profile fields accepted during self-provisioning.

    Security boundary: `platform_role`, `is_active`, `auth_subject`, `email`,
    `phone`, `practitioner_license_no`, and memberships are forbidden here.
    """

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=160)
    language_pref: Literal["en", "hi", "mr"] | None = None

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        return cleaned


class FarmMembershipSummary(BaseModel):
    """Active farm membership summary returned by `/api/v1/auth/me`."""

    model_config = ConfigDict(from_attributes=True)

    membership_id: uuid.UUID
    farm_id: uuid.UUID
    farm_name: str
    membership_role: Literal["owner", "farmer", "veterinarian", "inspector", "viewer"]
    status: Literal["active"]


class CooperativeMembershipSummary(BaseModel):
    """Active cooperative membership summary returned by `/api/v1/auth/me`."""

    model_config = ConfigDict(from_attributes=True)

    membership_id: uuid.UUID
    cooperative_id: uuid.UUID
    cooperative_name: str
    cooperative_code: str
    membership_role: Literal["coop_admin", "coop_analyst", "coop_viewer"]
    status: Literal["active"]


class CurrentUserResponse(BaseModel):
    """Safe authenticated user profile excluding `auth_subject`, tokens, and secrets."""

    id: uuid.UUID
    full_name: str
    email: str | None
    phone: str | None
    platform_role: Literal["standard", "platform_admin"]
    language_pref: Literal["en", "hi", "mr"]
    practitioner_license_no: str | None
    is_active: bool
    is_demo: bool = False
    created_at: datetime
    farm_memberships: list[FarmMembershipSummary]
    cooperative_memberships: list[CooperativeMembershipSummary]
