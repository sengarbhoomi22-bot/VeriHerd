"""Foundation identity, tenant, and scoped membership ORM models (Migration 0001).

Authorization model:
- `users.platform_role` carries only platform-level governance privilege
  (`standard` or `platform_admin`).
- All domain/tenant permissions derive strictly from active scoped membership
  records (`farm_memberships`, `cooperative_memberships`, and `ngo_memberships`
  when M6 is introduced).
"""

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class User(Base):
    """Application user profile linked to an external Supabase Auth subject."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "platform_role IN ('standard', 'platform_admin')",
            name="platform_role",
        ),
        CheckConstraint(
            "language_pref IN ('en', 'hi', 'mr')",
            name="language_pref",
        ),
        Index(
            "uq_users_phone_not_null",
            "phone",
            unique=True,
            postgresql_where=text("phone IS NOT NULL"),
        ),
        Index(
            "uq_users_email_lower_not_null",
            func.lower(text("email")),
            unique=True,
            postgresql_where=text("email IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    auth_subject: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    platform_role: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'standard'"),
    )
    language_pref: Mapped[str] = mapped_column(
        String(8),
        nullable=False,
        server_default=text("'en'"),
    )
    practitioner_license_no: Mapped[Optional[str]] = mapped_column(
        String(100),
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

    farm_memberships: Mapped[list["FarmMembership"]] = relationship(
        back_populates="user",
        foreign_keys="FarmMembership.user_id",
    )
    cooperative_memberships: Mapped[list["CooperativeMembership"]] = relationship(
        back_populates="user",
        foreign_keys="CooperativeMembership.user_id",
    )


class Cooperative(Base):
    """Dairy cooperative organization grouping member farms and batch records."""

    __tablename__ = "cooperatives"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    region: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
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

    farms: Mapped[list["Farm"]] = relationship(back_populates="cooperative")
    memberships: Mapped[list["CooperativeMembership"]] = relationship(
        back_populates="cooperative",
    )


class Farm(Base):
    """Primary farm tenant boundary for animal and welfare records."""

    __tablename__ = "farms"
    __table_args__ = (
        CheckConstraint(
            "housing_type IN ('tied', 'loose', 'mixed', 'unknown')",
            name="housing_type",
        ),
        UniqueConstraint(
            "id",
            "cooperative_id",
            name="uq_farms_id_cooperative_id",
        ),
        Index("ix_farms_cooperative_id", "cooperative_id"),
        Index("ix_farms_is_active", "is_active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    cooperative_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cooperatives.id", ondelete="RESTRICT"),
        nullable=True,
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    region: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    address_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    housing_type: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'unknown'"),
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

    cooperative: Mapped[Optional["Cooperative"]] = relationship(back_populates="farms")
    memberships: Mapped[list["FarmMembership"]] = relationship(back_populates="farm")


class FarmMembership(Base):
    """Scoped user-to-farm role assignment governing farm-level access."""

    __tablename__ = "farm_memberships"
    __table_args__ = (
        CheckConstraint(
            "membership_role IN ('owner', 'farmer', 'veterinarian', 'inspector', 'viewer')",
            name="membership_role",
        ),
        CheckConstraint(
            "status IN ('active', 'invited', 'suspended', 'revoked')",
            name="status",
        ),
        UniqueConstraint(
            "user_id",
            "farm_id",
            name="uq_farm_memberships_user_id_farm_id",
        ),
        Index(
            "ix_farm_memberships_farm_role_status",
            "farm_id",
            "membership_role",
            "status",
        ),
        Index("ix_farm_memberships_user_status", "user_id", "status"),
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
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    membership_role: Mapped[str] = mapped_column(String(32), nullable=False)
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

    user: Mapped["User"] = relationship(
        back_populates="farm_memberships",
        foreign_keys=[user_id],
    )
    farm: Mapped["Farm"] = relationship(back_populates="memberships")
    granted_by: Mapped[Optional["User"]] = relationship(foreign_keys=[granted_by_user_id])


class CooperativeMembership(Base):
    """Scoped user-to-cooperative role assignment for cooperative operations."""

    __tablename__ = "cooperative_memberships"
    __table_args__ = (
        CheckConstraint(
            "membership_role IN ('coop_admin', 'coop_analyst', 'coop_viewer')",
            name="membership_role",
        ),
        CheckConstraint(
            "status IN ('active', 'suspended', 'revoked')",
            name="status",
        ),
        UniqueConstraint(
            "user_id",
            "cooperative_id",
            name="uq_cooperative_memberships_user_coop",
        ),
        Index("ix_coop_memberships_coop_status", "cooperative_id", "status"),
        Index("ix_coop_memberships_user_status", "user_id", "status"),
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
    cooperative_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cooperatives.id", ondelete="RESTRICT"),
        nullable=False,
    )
    membership_role: Mapped[str] = mapped_column(String(32), nullable=False)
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

    user: Mapped["User"] = relationship(
        back_populates="cooperative_memberships",
        foreign_keys=[user_id],
    )
    cooperative: Mapped["Cooperative"] = relationship(back_populates="memberships")
    granted_by: Mapped[Optional["User"]] = relationship(foreign_keys=[granted_by_user_id])
