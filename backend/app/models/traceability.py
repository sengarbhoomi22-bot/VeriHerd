"""Cooperative bonus incentive and aggregate milk batch QR models (Step 4 / 0009).

Design invariants:
- `farm_bonus_lines` and `batch_farm_shares` enforce composite FKs against
  `farms(id, cooperative_id)` so cross-cooperative rows are rejected by the DB.
- Bonus run maker-checker (`approved_by_user_id != calculated_by_user_id`) is
  enforced at both CHECK constraint and service layer (Decision 5).
- `milk_batches.public_qr_code` is an opaque high-entropy token; public QR
  responses expose aggregate tier shares only (never farm PII or cow IDs).
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional
import uuid

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class CooperativeBonusRun(Base):
    """Cooperative monthly welfare incentive run header with maker-checker approval."""

    __tablename__ = "cooperative_bonus_runs"
    __table_args__ = (
        CheckConstraint(
            "period_end >= period_start",
            name="period_ordered",
        ),
        CheckConstraint(
            "run_number >= 1",
            name="run_number_positive",
        ),
        CheckConstraint(
            "status IN ('draft', 'calculated', 'pending_approval', 'approved', 'rejected', 'paid')",
            name="status",
        ),
        CheckConstraint(
            "total_amount >= 0",
            name="total_amount_non_negative",
        ),
        CheckConstraint(
            "status NOT IN ('approved', 'paid') OR (approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL)",
            name="approved_fields_required",
        ),
        CheckConstraint(
            "approved_by_user_id IS NULL OR approved_by_user_id <> calculated_by_user_id",
            name="maker_checker_distinct",
        ),
        UniqueConstraint(
            "id",
            "cooperative_id",
            name="uq_cooperative_bonus_runs_id_coop",
        ),
        UniqueConstraint(
            "cooperative_id",
            "period_start",
            "period_end",
            "run_number",
            name="uq_cooperative_bonus_runs_period_num",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    cooperative_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cooperatives.id", ondelete="RESTRICT"),
        nullable=False,
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    rule_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("welfare_rule_versions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    bonus_rule_config: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    run_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'draft'"),
    )
    currency: Mapped[str] = mapped_column(
        String(3),
        nullable=False,
        server_default=text("'INR'"),
    )
    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
        server_default=text("0"),
    )
    calculated_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    approved_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    approved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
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


class FarmBonusLine(Base):
    """Per-farm incentive calculation line snapshotted under a bonus run."""

    __tablename__ = "farm_bonus_lines"
    __table_args__ = (
        CheckConstraint("litres >= 0", name="litres_non_negative"),
        CheckConstraint(
            "eligible_tier IN ('gold', 'silver', 'bronze', 'needs_support', 'not_verified')",
            name="eligible_tier",
        ),
        CheckConstraint("rate_per_litre >= 0", name="rate_non_negative"),
        CheckConstraint("amount >= 0", name="amount_non_negative"),
        CheckConstraint(
            "verification_state IN ('verified', 'not_verified', 'ineligible', 'adjusted')",
            name="verification_state",
        ),
        UniqueConstraint(
            "bonus_run_id",
            "farm_id",
            name="uq_farm_bonus_lines_run_farm",
        ),
        ForeignKeyConstraint(
            ["bonus_run_id", "cooperative_id"],
            [
                "cooperative_bonus_runs.id",
                "cooperative_bonus_runs.cooperative_id",
            ],
            name="fk_farm_bonus_lines_run_coop",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["farm_id", "cooperative_id"],
            ["farms.id", "farms.cooperative_id"],
            name="fk_farm_bonus_lines_farm_coop",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["welfare_tier_id", "farm_id"],
            ["welfare_tiers.id", "welfare_tiers.farm_id"],
            name="fk_farm_bonus_lines_tier_farm",
            ondelete="RESTRICT",
        ),
        Index("ix_farm_bonus_lines_farm_created", "farm_id", text("created_at DESC")),
        Index("ix_farm_bonus_lines_coop_run", "cooperative_id", "bonus_run_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    bonus_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    cooperative_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cooperatives.id", ondelete="RESTRICT"),
        nullable=False,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    welfare_tier_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    litres: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    eligible_tier: Mapped[str] = mapped_column(String(24), nullable=False)
    rate_per_litre: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    verification_state: Mapped[str] = mapped_column(String(24), nullable=False)
    calculation_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )


class MilkBatch(Base):
    """Cooperative milk collection batch with opaque public QR traceability token."""

    __tablename__ = "milk_batches"
    __table_args__ = (
        CheckConstraint(
            "collection_period_end >= collection_period_start",
            name="period_ordered",
        ),
        CheckConstraint("total_volume > 0", name="total_volume_positive"),
        CheckConstraint(
            "volume_unit IN ('litres', 'kg')",
            name="volume_unit",
        ),
        CheckConstraint(
            "status IN ('draft', 'published', 'withdrawn')",
            name="status",
        ),
        CheckConstraint(
            "status <> 'published' OR (published_at IS NOT NULL AND published_by_user_id IS NOT NULL)",
            name="published_fields_required",
        ),
        UniqueConstraint(
            "id",
            "cooperative_id",
            name="uq_milk_batches_id_coop",
        ),
        UniqueConstraint(
            "cooperative_id",
            "batch_code",
            name="uq_milk_batches_coop_code",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    cooperative_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cooperatives.id", ondelete="RESTRICT"),
        nullable=False,
    )
    batch_code: Mapped[str] = mapped_column(String(80), nullable=False)
    public_qr_code: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        unique=True,
    )
    collection_period_start: Mapped[date] = mapped_column(Date, nullable=False)
    collection_period_end: Mapped[date] = mapped_column(Date, nullable=False)
    total_volume: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    volume_unit: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'litres'"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'draft'"),
    )
    published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    published_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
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


class BatchFarmShare(Base):
    """Farm contribution aggregated strictly by tier on public batch QR endpoints."""

    __tablename__ = "batch_farm_shares"
    __table_args__ = (
        CheckConstraint(
            "tier_at_collection IN ('gold', 'silver', 'bronze', 'needs_support', 'not_verified')",
            name="tier_at_collection",
        ),
        CheckConstraint("share_value >= 0", name="share_value_non_negative"),
        CheckConstraint(
            "share_unit IN ('litres', 'kg', 'percent')",
            name="share_unit",
        ),
        UniqueConstraint(
            "batch_id",
            "farm_id",
            name="uq_batch_farm_shares_batch_farm",
        ),
        ForeignKeyConstraint(
            ["batch_id", "cooperative_id"],
            ["milk_batches.id", "milk_batches.cooperative_id"],
            name="fk_batch_farm_shares_batch_coop",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["farm_id", "cooperative_id"],
            ["farms.id", "farms.cooperative_id"],
            name="fk_batch_farm_shares_farm_coop",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["welfare_tier_id", "farm_id"],
            ["welfare_tiers.id", "welfare_tiers.farm_id"],
            name="fk_batch_farm_shares_tier_farm",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    cooperative_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cooperatives.id", ondelete="RESTRICT"),
        nullable=False,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    welfare_tier_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    tier_at_collection: Mapped[str] = mapped_column(String(24), nullable=False)
    share_value: Mapped[Decimal] = mapped_column(Numeric(14, 4), nullable=False)
    share_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
