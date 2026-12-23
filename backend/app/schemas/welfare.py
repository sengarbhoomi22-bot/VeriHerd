"""Pydantic schemas for configurable welfare rule versions and farm tier snapshots."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

WelfareRuleStatus = Literal["draft", "approved", "retired"]
WelfareTierLabel = Literal[
    "gold",
    "silver",
    "bronze",
    "needs_support",
    "not_verified",
]


def _strip_required(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Value must not be empty or whitespace.")
    return cleaned


class WelfareRuleVersionCreate(BaseModel):
    """Draft welfare rule specification (no hardcoded weights or cutoffs)."""

    model_config = ConfigDict(extra="forbid")

    version_code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=160)
    active_principles: list[str] = Field(min_length=1)
    deferred_principles: list[str] = Field(default_factory=list)
    rule_config: dict[str, Any] = Field(default_factory=dict)
    effective_from: date | None = None
    effective_to: date | None = None

    _v_code = field_validator("version_code")(_strip_required)
    _v_name = field_validator("name")(_strip_required)

    @model_validator(mode="after")
    def validate_dates(self) -> "WelfareRuleVersionCreate":
        if (
            self.effective_from is not None
            and self.effective_to is not None
            and self.effective_to < self.effective_from
        ):
            raise ValueError("effective_to cannot precede effective_from.")
        return self


class WelfareRuleVersionResponse(BaseModel):
    """Welfare rule version response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_code: str
    name: str
    status: WelfareRuleStatus
    active_principles: list[str]
    deferred_principles: list[str]
    rule_config: dict[str, Any]
    approved_by_user_id: uuid.UUID | None
    approved_at: datetime | None
    effective_from: date | None
    effective_to: date | None
    created_at: datetime
    updated_at: datetime


class WelfareRuleVersionListResponse(BaseModel):
    """Paginated list of welfare rule versions."""

    items: list[WelfareRuleVersionResponse]
    total: int
    limit: int
    offset: int


class WelfareTierCalculateRequest(BaseModel):
    """Request to compute an immutable welfare snapshot for a farm."""

    model_config = ConfigDict(extra="forbid")

    rule_version_id: uuid.UUID
    period_start: date
    period_end: date
    reproductive_health_score: Decimal | None = Field(default=None, ge=0, le=100)
    indicator_inputs: dict[str, Any] = Field(default_factory=dict)
    confidence_score: Decimal | None = Field(default=None, ge=0, le=1)
    confidence_breakdown: dict[str, Any] | None = None
    critical_floor_breached: bool = False
    reasons: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_period(self) -> "WelfareTierCalculateRequest":
        if self.period_end < self.period_start:
            raise ValueError("period_end cannot precede period_start.")
        return self


class WelfareTierResponse(BaseModel):
    """Immutable periodic welfare snapshot response payload."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    farm_id: uuid.UUID
    rule_version_id: uuid.UUID
    period_start: date
    period_end: date
    tier: WelfareTierLabel
    principle_scores: dict[str, Any]
    indicator_inputs: dict[str, Any]
    confidence_score: Decimal | None
    confidence_breakdown: dict[str, Any] | None
    reasons: list[str]
    critical_floor_breached: bool
    calculated_at: datetime
    calculated_by_user_id: uuid.UUID | None
    verified_by_user_id: uuid.UUID | None
    verified_at: datetime | None


class WelfareTierListResponse(BaseModel):
    """Paginated list of farm welfare tier snapshots."""

    items: list[WelfareTierResponse]
    total: int
    limit: int
    offset: int
