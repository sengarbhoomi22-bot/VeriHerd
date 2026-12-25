"""Reproductive event, complication category, and complication ORM models (Step 2).

Design invariants:
- `reproductive_events.farm_id` is an immutable snapshot of the animal's farm
  when the event occurred; it is never updated when an animal transfers.
- Composite unique targets `(id, farm_id)` and `(id, animal_id, farm_id)` support
  strict parent-child farm consistency across `complications` and later-milestone
  tables (`recovery_cases`, `intervention_logs`, `calves`).
- `complications` enforces `(reproductive_event_id, farm_id)` composite FK to
  `reproductive_events(id, farm_id)`.
- All foreign keys use `ON DELETE RESTRICT` to preserve historical welfare data.
"""

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.base import Base


class ComplicationCategory(Base):
    """Vet-approved controlled category for grouping reproductive complications."""

    __tablename__ = "complication_categories"
    __table_args__ = (
        CheckConstraint(
            "is_vet_approved = false OR (approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL)",
            name="approved_fields_required",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    group_name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_vet_approved: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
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
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("true"),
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

    complications: Mapped[list["Complication"]] = relationship(
        back_populates="category"
    )


class ReproductiveEvent(Base):
    """Lifetime reproductive event permanently linked to an animal and historical farm."""

    __tablename__ = "reproductive_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('service_ai', 'pregnancy_check', 'calving', 'complication')",
            name="event_type",
        ),
        CheckConstraint(
            "vet_verification_status IN ('not_verified', 'verified', 'flagged')",
            name="vet_verification_status",
        ),
        CheckConstraint(
            "vet_verification_status <> 'verified' OR (verified_by_vet_id IS NOT NULL AND verified_at IS NOT NULL)",
            name="verified_fields_required",
        ),
        CheckConstraint(
            "verified_by_vet_id IS NULL OR verified_at IS NOT NULL",
            name="verifier_requires_timestamp",
        ),
        CheckConstraint(
            "version >= 1",
            name="version_positive",
        ),
        UniqueConstraint(
            "id",
            "farm_id",
            name="uq_reproductive_events_id_farm_id",
        ),
        UniqueConstraint(
            "id",
            "animal_id",
            "farm_id",
            name="uq_reproductive_events_id_animal_farm",
        ),
        Index(
            "ix_reproductive_events_animal_occurred",
            "animal_id",
            text("occurred_at DESC"),
        ),
        Index(
            "ix_reproductive_events_farm_type_occurred",
            "farm_id",
            "event_type",
            text("occurred_at DESC"),
        ),
        Index(
            "ix_reproductive_events_verification_status",
            "vet_verification_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    animal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("animals.id", ondelete="RESTRICT"),
        nullable=False,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    vet_verification_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'not_verified'"),
    )
    verified_by_vet_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    verification_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("1"),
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

    complications: Mapped[list["Complication"]] = relationship(
        back_populates="reproductive_event",
        foreign_keys="Complication.reproductive_event_id",
        primaryjoin="and_(ReproductiveEvent.id == Complication.reproductive_event_id, ReproductiveEvent.farm_id == Complication.farm_id)",
    )


class Complication(Base):
    """Complication entry linked to a reproductive event within the same farm."""

    __tablename__ = "complications"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('mild', 'moderate', 'severe', 'unknown')",
            name="severity",
        ),
        CheckConstraint(
            "vet_approved_category = false OR (verified_by_vet_id IS NOT NULL AND verified_at IS NOT NULL)",
            name="approved_fields_required",
        ),
        ForeignKeyConstraint(
            ["reproductive_event_id", "farm_id"],
            ["reproductive_events.id", "reproductive_events.farm_id"],
            name="fk_complications_event_farm_repro",
            ondelete="RESTRICT",
        ),
        Index("ix_complications_event_id", "reproductive_event_id"),
        Index("ix_complications_farm_category", "farm_id", "category_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    reproductive_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("complication_categories.id", ondelete="RESTRICT"),
        nullable=False,
    )
    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'unknown'"),
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    vet_approved_category: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    verified_by_vet_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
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

    reproductive_event: Mapped["ReproductiveEvent"] = relationship(
        back_populates="complications",
        foreign_keys=[reproductive_event_id],
        primaryjoin="and_(Complication.reproductive_event_id == ReproductiveEvent.id, Complication.farm_id == ReproductiveEvent.farm_id)",
        overlaps="farm_id",
    )
    category: Mapped["ComplicationCategory"] = relationship(
        back_populates="complications"
    )
