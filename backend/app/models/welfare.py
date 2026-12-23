"""Welfare rule versions and immutable farm tier snapshot ORM models (Step 4 / 0007).

Design invariants:
- No hardcoded weights, cutoffs, thresholds, or bonus rates.
- `welfare_rule_versions` must be `'approved'` before use in `welfare_tiers`.
- Missing principles (`feeding`, `housing`, and `calf_care` until M6) persist as
  `status: "not_recorded"`, `score: null`, `included_in_tier: false`.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class WelfareRuleVersion(Base):
    """Configurable, versioned welfare scoring specification (governance-controlled)."""

    __tablename__ = "welfare_rule_versions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'approved', 'retired')",
            name="status",
        ),
        CheckConstraint(
            "status <> 'approved' OR (approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL)",
            name="approved_fields_required",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from",
            name="effective_dates_ordered",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    version_code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'draft'"),
    )
    active_principles: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    deferred_principles: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    rule_config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    approved_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    effective_from: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    effective_to: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=func.now(),
    )


class WelfareTier(Base):
    """Immutable periodic welfare snapshot bound to a farm and rule version."""

    __tablename__ = "welfare_tiers"
    __table_args__ = (
        CheckConstraint(
            "period_end >= period_start",
            name="period_ordered",
        ),
        CheckConstraint(
            "tier IN ('gold', 'silver', 'bronze', 'needs_support', 'not_verified')",
            name="tier",
        ),
        CheckConstraint(
            "confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 1)",
            name="confidence_score_range",
        ),
        CheckConstraint(
            "verified_by_user_id IS NULL OR verified_at IS NOT NULL",
            name="verifier_requires_timestamp",
        ),
        CheckConstraint(
            "critical_floor_breached = false OR tier IN ('bronze', 'needs_support')",
            name="critical_floor_tier",
        ),
        UniqueConstraint(
            "id",
            "farm_id",
            name="uq_welfare_tiers_id_farm_id",
        ),
        UniqueConstraint(
            "farm_id",
            "period_start",
            "period_end",
            "rule_version_id",
            name="uq_welfare_tiers_farm_period_rule",
        ),
        Index("ix_welfare_tiers_farm_period_end", "farm_id", text("period_end DESC")),
        Index("ix_welfare_tiers_tier_period_end", "tier", text("period_end DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    rule_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("welfare_rule_versions.id", ondelete="RESTRICT"),
        nullable=False,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    tier: Mapped[str] = mapped_column(String(24), nullable=False)
    principle_scores: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    indicator_inputs: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    confidence_score: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(5, 4),
        nullable=True,
    )
    confidence_breakdown: Mapped[Optional[dict[str, Any]]] = mapped_column(
        JSONB,
        nullable=True,
    )
    reasons: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    critical_floor_breached: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    calculated_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    verified_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
