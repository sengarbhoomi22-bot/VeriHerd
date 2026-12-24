"""Animal registry and farm-transfer ORM models (Step 2 / Migrations 0002 & 0003).

Design invariants:
- `animals.id` is the permanent lifetime UUID identity (never an external tag).
- `pashu_aadhaar_tag` is optional and enforced unique when non-null.
- Death verification columns live on `animals` (no `'death'` reproductive event).
- `animal_transfers` is completely decoupled from `passport_consents`.
- Partial unique index `uq_animal_transfers_one_pending` allows at most one
  pending transfer per animal at any time.
- Historical clinical records (`reproductive_events`, `complications`) retain
  their immutable `farm_id` and are never rewritten or deleted on transfer.
"""

from datetime import date, datetime
from typing import Optional
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.base import Base


class Animal(Base):
    """Permanent lifetime profile for a cow or buffalo."""

    __tablename__ = "animals"
    __table_args__ = (
        CheckConstraint(
            "species IN ('cow', 'buffalo')",
            name="species",
        ),
        CheckConstraint(
            "sex IN ('female', 'male', 'unknown')",
            name="sex",
        ),
        CheckConstraint(
            "status IN ('active', 'transferred', 'sold', 'deceased', 'inactive')",
            name="status",
        ),
        CheckConstraint(
            "death_verification_status IN ('not_applicable', 'pending_vet_verification', 'verified', 'flagged')",
            name="death_verification_status",
        ),
        CheckConstraint(
            "version >= 1",
            name="version_positive",
        ),
        CheckConstraint(
            "mother_animal_id IS NULL OR mother_animal_id <> id",
            name="mother_not_self",
        ),
        CheckConstraint(
            "status <> 'deceased' OR (deceased_at IS NOT NULL AND death_reported_by_user_id IS NOT NULL AND death_verification_status <> 'not_applicable')",
            name="deceased_fields_required",
        ),
        CheckConstraint(
            "status = 'deceased' OR (deceased_at IS NULL AND death_reported_by_user_id IS NULL AND death_verification_status = 'not_applicable' AND death_verified_by_vet_id IS NULL AND death_verified_at IS NULL)",
            name="non_deceased_fields_null",
        ),
        CheckConstraint(
            "death_verification_status <> 'verified' OR (death_verified_by_vet_id IS NOT NULL AND death_verified_at IS NOT NULL)",
            name="death_verified_fields_required",
        ),
        CheckConstraint(
            "death_verified_by_vet_id IS NULL OR death_verified_at IS NOT NULL",
            name="death_verifier_requires_timestamp",
        ),
        Index(
            "uq_animals_pashu_aadhaar",
            "pashu_aadhaar_tag",
            unique=True,
            postgresql_where=text("pashu_aadhaar_tag IS NOT NULL"),
        ),
        Index("ix_animals_current_farm_status", "current_farm_id", "status"),
        Index("ix_animals_mother_animal_id", "mother_animal_id"),
        Index(
            "ix_animals_death_pending_verification",
            "death_verification_status",
            postgresql_where=text("death_verification_status = 'pending_vet_verification'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    current_farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    pashu_aadhaar_tag: Mapped[Optional[str]] = mapped_column(
        String(64),
        nullable=True,
    )
    display_name: Mapped[Optional[str]] = mapped_column(
        String(120),
        nullable=True,
    )
    species: Mapped[str] = mapped_column(String(20), nullable=False)
    breed: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    sex: Mapped[str] = mapped_column(String(16), nullable=False)
    dob: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    dob_is_estimated: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    mother_animal_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("animals.id", ondelete="RESTRICT"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'active'"),
    )
    deceased_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    death_reported_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    death_verification_status: Mapped[str] = mapped_column(
        String(28),
        nullable=False,
        server_default=text("'not_applicable'"),
    )
    death_verified_by_vet_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    death_verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    death_verification_note: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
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

    transfers: Mapped[list["AnimalTransfer"]] = relationship(
        back_populates="animal",
        foreign_keys="AnimalTransfer.animal_id",
    )


class AnimalTransfer(Base):
    """Independent farm-to-farm transfer workflow preserving historical provenance."""

    __tablename__ = "animal_transfers"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'completed', 'cancelled', 'rejected')",
            name="status",
        ),
        CheckConstraint(
            "from_farm_id <> to_farm_id",
            name="distinct_farms",
        ),
        CheckConstraint(
            "status <> 'completed' OR (approved_by_user_id IS NOT NULL AND transferred_at IS NOT NULL)",
            name="completed_fields_required",
        ),
        CheckConstraint(
            "version >= 1",
            name="version_positive",
        ),
        Index(
            "uq_animal_transfers_one_pending",
            "animal_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index(
            "ix_animal_transfers_animal_created",
            "animal_id",
            text("created_at DESC"),
        ),
        Index("ix_animal_transfers_from_farm_status", "from_farm_id", "status"),
        Index("ix_animal_transfers_to_farm_status", "to_farm_id", "status"),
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
    from_farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    to_farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'pending'"),
    )
    initiated_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approved_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    transferred_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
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

    animal: Mapped["Animal"] = relationship(
        back_populates="transfers",
        foreign_keys=[animal_id],
    )
