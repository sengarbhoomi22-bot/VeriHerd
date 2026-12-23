"""Pydantic schemas for cooperative bonus runs and aggregate milk batch QR."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

BonusRunStatus = Literal[
    "draft",
    "calculated",
    "pending_approval",
    "approved",
    "rejected",
    "paid",
]
BonusVerificationState = Literal["verified", "not_verified", "ineligible", "adjusted"]
TierLabel = Literal["gold", "silver", "bronze", "needs_support", "not_verified"]
VolumeUnit = Literal["litres", "kg"]
ShareUnit = Literal["litres", "kg", "percent"]
BatchStatus = Literal["draft", "published", "withdrawn"]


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


class BonusLineInput(BaseModel):
    """Input line supplied during cooperative bonus run calculation.

    `eligible_tier`, `rate_per_litre`, and the bonus amount are derived
    server-side from the persisted run's `bonus_rule_config` and the farm's
    authoritative `WelfareTier` record; callers cannot supply them.
    """

    model_config = ConfigDict(extra="forbid")

    farm_id: uuid.UUID
    welfare_tier_id: uuid.UUID | None = None
    litres: Decimal = Field(ge=0)
    verification_state: BonusVerificationState = "not_verified"


class BonusRunCreate(BaseModel):
    """Create a draft cooperative bonus run with snapshotted rate schedule."""

    model_config = ConfigDict(extra="forbid")

    period_start: date
    period_end: date
    rule_version_id: uuid.UUID | None = None
    bonus_rule_config: dict[str, Any] = Field(default_factory=dict)
    run_number: int = Field(ge=1)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    notes: str | None = Field(default=None, max_length=1000)

    _clean_notes = field_validator("notes")(_strip_optional)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.strip().upper()

    @model_validator(mode="after")
    def validate_period(self) -> "BonusRunCreate":
        if self.period_end < self.period_start:
            raise ValueError("period_end cannot precede period_start.")
        return self


class BonusRunCalculateRequest(BaseModel):
    """Calculate transparent bonus lines and snapshot inputs on a run."""

    model_config = ConfigDict(extra="forbid")

    lines: list[BonusLineInput] = Field(min_length=1)


class BonusRunApproveRequest(BaseModel):
    """Maker-checker approval payload (approver must differ from calculator)."""

    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(default=None, max_length=1000)

    _clean_notes = field_validator("notes")(_strip_optional)


class FarmBonusLineResponse(BaseModel):
    """Per-farm bonus line response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    bonus_run_id: uuid.UUID
    cooperative_id: uuid.UUID
    farm_id: uuid.UUID
    welfare_tier_id: uuid.UUID | None
    litres: Decimal
    eligible_tier: TierLabel
    rate_per_litre: Decimal
    amount: Decimal
    verification_state: BonusVerificationState
    calculation_snapshot: dict[str, Any]
    created_at: datetime


class BonusRunResponse(BaseModel):
    """Cooperative bonus run header response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    cooperative_id: uuid.UUID
    period_start: date
    period_end: date
    rule_version_id: uuid.UUID | None
    bonus_rule_config: dict[str, Any]
    run_number: int
    status: BonusRunStatus
    currency: str
    total_amount: Decimal
    calculated_by_user_id: uuid.UUID
    calculated_at: datetime
    approved_by_user_id: uuid.UUID | None
    approved_at: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class BonusRunDetailResponse(BaseModel):
    """Bonus run header together with its snapshotted farm lines."""

    run: BonusRunResponse
    lines: list[FarmBonusLineResponse]


class BonusRunListResponse(BaseModel):
    """Paginated list of cooperative bonus runs."""

    items: list[BonusRunResponse]
    total: int
    limit: int
    offset: int


class MilkBatchCreate(BaseModel):
    """Create a draft cooperative milk batch (server generates opaque QR token)."""

    model_config = ConfigDict(extra="forbid")

    batch_code: str = Field(min_length=1, max_length=80)
    collection_period_start: date
    collection_period_end: date
    total_volume: Decimal = Field(gt=0)
    volume_unit: VolumeUnit = "litres"

    _v_code = field_validator("batch_code")(_strip_required)

    @model_validator(mode="after")
    def validate_period(self) -> "MilkBatchCreate":
        if self.collection_period_end < self.collection_period_start:
            raise ValueError(
                "collection_period_end cannot precede collection_period_start."
            )
        return self


class BatchFarmShareInput(BaseModel):
    """Input farm share to attach to a draft milk batch."""

    model_config = ConfigDict(extra="forbid")

    farm_id: uuid.UUID
    welfare_tier_id: uuid.UUID | None = None
    tier_at_collection: TierLabel
    share_value: Decimal = Field(ge=0)
    share_unit: ShareUnit


class BatchFarmShareResponse(BaseModel):
    """Internal cooperative-scoped batch farm share response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    batch_id: uuid.UUID
    cooperative_id: uuid.UUID
    farm_id: uuid.UUID
    welfare_tier_id: uuid.UUID | None
    tier_at_collection: TierLabel
    share_value: Decimal
    share_unit: ShareUnit
    created_at: datetime


class MilkBatchResponse(BaseModel):
    """Internal cooperative-scoped milk batch response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    cooperative_id: uuid.UUID
    batch_code: str
    public_qr_code: str
    collection_period_start: date
    collection_period_end: date
    total_volume: Decimal
    volume_unit: VolumeUnit
    status: BatchStatus
    published_at: datetime | None
    published_by_user_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class MilkBatchListResponse(BaseModel):
    """Paginated list of cooperative milk batches."""

    items: list[MilkBatchResponse]
    total: int
    limit: int
    offset: int


class PublicTierAggregate(BaseModel):
    """Public aggregate share by welfare tier (zero farm PII or IDs)."""

    tier: TierLabel
    share_unit: ShareUnit
    total_share_value: Decimal
    share_percent: Decimal


class PublicMilkBatchResponse(BaseModel):
    """Strict privacy-safe public QR payload (aggregate batch data only)."""

    batch_code: str
    collection_period_start: date
    collection_period_end: date
    total_volume: Decimal
    volume_unit: VolumeUnit
    published_at: datetime
    tier_aggregates: list[PublicTierAggregate]
    privacy_note: str
