"""CalfCare and verified Gaushala/NGO ORM models (Step 5 / Migration 0010).

Design invariants:
- `ngo_organizations` starts `'pending'`; only `platform_admin` verifies/suspends/rejects.
- `ngo_memberships` breaks any circular FK with `users` and enforces
  `UNIQUE (user_id, ngo_organization_id)` as a composite FK target for `calf_adoptions`.
- `calves` uses composite FK `(calving_event_id, mother_animal_id, farm_id)` ->
  `reproductive_events(id, animal_id, farm_id)`.
- `calf_adoptions` enforces partial unique index `uq_calf_adoptions_one_active`,
  composite FKs to `calves`, `ngo_memberships`, and `media_files`, and
  male-only listing in the service layer (Approved Decision 2).
- All foreign keys use `ON DELETE RESTRICT`.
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
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class NgoOrganization(Base):
    """Verified Gaushala / NGO registry entry."""

    __tablename__ = "ngo_organizations"
    __table_args__ = (
        CheckConstraint(
            "verification_status IN ('pending', 'verified', 'suspended', 'rejected')",
            name="verification_status",
        ),
        CheckConstraint(
            "verification_status <> 'verified' OR (verified_by_user_id IS NOT NULL AND verified_at IS NOT NULL)",
            name="verified_fields_required",
        ),
        CheckConstraint(
            "verification_status <> 'rejected' OR verification_note IS NOT NULL",
            name="rejected_requires_note",
        ),
        Index(
            "uq_ngo_organizations_reg_no",
            "registration_no",
            unique=True,
            postgresql_where=text("registration_no IS NOT NULL"),
        ),
        Index(
            "ix_ngo_organizations_status_active",
            "verification_status",
            "is_active",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    registration_no: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    region: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    contact_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'pending'"),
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
    verification_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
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


class NgoMembership(Base):
    """Scoped user-to-NGO membership (no global NGO role column on `users`)."""

    __tablename__ = "ngo_memberships"
    __table_args__ = (
        CheckConstraint(
            "membership_role IN ('ngo_admin', 'ngo_staff')",
            name="membership_role",
        ),
        CheckConstraint(
            "status IN ('active', 'suspended', 'revoked')",
            name="status",
        ),
        UniqueConstraint(
            "user_id",
            "ngo_organization_id",
            name="uq_ngo_memberships_user_ngo",
        ),
        Index("ix_ngo_memberships_org_status", "ngo_organization_id", "status"),
        Index("ix_ngo_memberships_user_status", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ngo_organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ngo_organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    membership_role: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
    granted_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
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


class Calf(Base):
    """Newborn calf record linked to mother animal, farm, and optional calving event."""

    __tablename__ = "calves"
    __table_args__ = (
        CheckConstraint(
            "sex IN ('male', 'female', 'unknown')",
            name="sex",
        ),
        CheckConstraint(
            "registration_status IN ('registered', 'listed_for_adoption', 'adopted', 'retained', 'deceased', 'not_verified')",
            name="registration_status",
        ),
        CheckConstraint(
            "calf_animal_id IS NULL OR calf_animal_id <> mother_animal_id",
            name="calf_not_mother",
        ),
        CheckConstraint(
            "version >= 1",
            name="version_positive",
        ),
        UniqueConstraint("id", "farm_id", name="uq_calves_id_farm_id"),
        ForeignKeyConstraint(
            ["calving_event_id", "mother_animal_id", "farm_id"],
            [
                "reproductive_events.id",
                "reproductive_events.animal_id",
                "reproductive_events.farm_id",
            ],
            name="fk_calves_calving_mother_farm",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_calves_calf_animal_id",
            "calf_animal_id",
            unique=True,
            postgresql_where=text("calf_animal_id IS NOT NULL"),
        ),
        Index(
            "uq_calves_calving_event_id",
            "calving_event_id",
            unique=True,
            postgresql_where=text("calving_event_id IS NOT NULL"),
        ),
        Index("ix_calves_farm_sex_status", "farm_id", "sex", "registration_status"),
        Index("ix_calves_mother_animal_id", "mother_animal_id"),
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
    mother_animal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("animals.id", ondelete="RESTRICT"),
        nullable=False,
    )
    calving_event_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    calf_animal_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("animals.id", ondelete="RESTRICT"),
        nullable=True,
    )
    sex: Mapped[str] = mapped_column(String(16), nullable=False)
    born_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    registration_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'registered'"),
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


class CalfAdoption(Base):
    """Male-calf adoption workflow: listing -> verified NGO claim -> handover -> survival check."""

    __tablename__ = "calf_adoptions"
    __table_args__ = (
        CheckConstraint(
            "listing_status IN ('listed', 'claimed', 'handover_completed', 'survival_confirmed', 'withdrawn', 'cancelled')",
            name="listing_status",
        ),
        CheckConstraint(
            "survival_check_status IN ('pending', 'confirmed_alive', 'not_verified', 'concern_flagged')",
            name="survival_check_status",
        ),
        CheckConstraint(
            "(claiming_ngo_id IS NULL) = (claiming_ngo_user_id IS NULL)",
            name="claiming_ngo_pair",
        ),
        CheckConstraint(
            "listing_status NOT IN ('claimed', 'handover_completed', 'survival_confirmed') OR (claiming_ngo_id IS NOT NULL AND claimed_at IS NOT NULL AND claimed_at >= listed_at)",
            name="claimed_fields_required",
        ),
        CheckConstraint(
            "listing_status NOT IN ('handover_completed', 'survival_confirmed') OR (handover_at IS NOT NULL AND handover_at >= claimed_at)",
            name="handover_fields_required",
        ),
        CheckConstraint(
            "listing_status <> 'survival_confirmed' OR (survival_check_status = 'confirmed_alive' AND survival_checked_at IS NOT NULL AND survival_checked_at >= handover_at)",
            name="survival_fields_required",
        ),
        CheckConstraint(
            "version >= 1",
            name="version_positive",
        ),
        ForeignKeyConstraint(
            ["calf_id", "farm_id"],
            ["calves.id", "calves.farm_id"],
            name="fk_calf_adoptions_calf_farm",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["claiming_ngo_user_id", "claiming_ngo_id"],
            ["ngo_memberships.user_id", "ngo_memberships.ngo_organization_id"],
            name="fk_calf_adoptions_claiming_ngo_member",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["handover_file_id", "farm_id"],
            ["media_files.id", "media_files.farm_id"],
            name="fk_calf_adoptions_handover_file_farm",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["survival_check_file_id", "farm_id"],
            ["media_files.id", "media_files.farm_id"],
            name="fk_calf_adoptions_survival_file_farm",
            ondelete="RESTRICT",
        ),
        Index(
            "uq_calf_adoptions_one_active",
            "calf_id",
            unique=True,
            postgresql_where=text(
                "listing_status IN ('listed', 'claimed', 'handover_completed', 'survival_confirmed')"
            ),
        ),
        Index(
            "ix_calf_adoptions_status_listed",
            "listing_status",
            text("listed_at DESC"),
        ),
        Index(
            "ix_calf_adoptions_ngo_status",
            "claiming_ngo_id",
            "listing_status",
        ),
        Index("ix_calf_adoptions_farm_id", "farm_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    calf_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    listing_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'listed'"),
    )
    claiming_ngo_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("ngo_organizations.id", ondelete="RESTRICT"),
        nullable=True,
    )
    claiming_ngo_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    listed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    claimed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    handover_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    transport_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    handover_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    survival_check_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'pending'"),
    )
    survival_checked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    survival_check_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    survival_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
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
