"""Pydantic response schemas for authenticated identity endpoints."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict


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
    created_at: datetime
    farm_memberships: list[FarmMembershipSummary]
    cooperative_memberships: list[CooperativeMembershipSummary]
