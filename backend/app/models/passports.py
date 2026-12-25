"""Inspector field checks, Digital Welfare Passports, and independent consent models (Step 4 / 0008).

Design invariants:
- `field_checks` is append-only (no `updated_at`) and strictly `inspector`-authored.
- `welfare_passports` stores JSON snapshot metadata only (`pdf_file_id` nullable;
  no PDF generation or Supabase Storage calls per Decision 3).
- `passport_consents` is completely decoupled from `animal_transfers` and must
  be checked for `status == 'active'`, `revoked_at IS NULL`, and non-expiry on
  every shared passport read.
"""

from datetime import datetime
from typing import Any, Optional
import uuid

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class FieldCheck(Base):
    """Append-only inspector audit / spot-check report."""

    __tablename__ = "field_checks"
    __table_args__ = (
        CheckConstraint(
            "check_type IN ('routine_audit', 'flagged_case_review', 'drug_spot_check', 'calf_adoption_check')",
            name="check_type",
        ),
        CheckConstraint(
            "outcome_status IN ('verified', 'needs_followup', 'not_verified', 'escalated')",
            name="outcome_status",
        ),
        ForeignKeyConstraint(
            ["linked_case_id", "farm_id"],
            ["recovery_cases.id", "recovery_cases.farm_id"],
            name="fk_field_checks_case_farm_recovery",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["linked_declaration_id", "farm_id"],
            ["drug_declarations.id", "drug_declarations.farm_id"],
            name="fk_field_checks_declaration_farm_drugs",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["evidence_file_id", "farm_id"],
            ["media_files.id", "media_files.farm_id"],
            name="fk_field_checks_evidence_farm_media",
            ondelete="RESTRICT",
        ),
        Index("ix_field_checks_farm_checked_at", "farm_id", text("checked_at DESC")),
        Index("ix_field_checks_inspector_user_id", "inspector_user_id"),
        Index("ix_field_checks_linked_case_id", "linked_case_id"),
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
    inspector_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    check_type: Mapped[str] = mapped_column(String(32), nullable=False)
    linked_case_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    linked_animal_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("animals.id", ondelete="RESTRICT"),
        nullable=True,
    )
    linked_declaration_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    findings: Mapped[str] = mapped_column(Text, nullable=False)
    outcome_status: Mapped[str] = mapped_column(String(24), nullable=False)
    evidence_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )


class WelfarePassport(Base):
    """Immutable JSON snapshot metadata for an animal's Digital Welfare Passport."""

    __tablename__ = "welfare_passports"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'superseded', 'revoked')",
            name="status",
        ),
        CheckConstraint(
            "expires_at IS NULL OR expires_at > generated_at",
            name="expires_after_generated",
        ),
        UniqueConstraint(
            "id",
            "animal_id",
            "farm_id",
            name="uq_welfare_passports_id_animal_farm",
        ),
        ForeignKeyConstraint(
            ["pdf_file_id", "farm_id"],
            ["media_files.id", "media_files.farm_id"],
            name="fk_welfare_passports_pdf_farm_media",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_welfare_passports_animal_generated",
            "animal_id",
            text("generated_at DESC"),
        ),
        Index("ix_welfare_passports_farm_id", "farm_id"),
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
    passport_code: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    pdf_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    snapshot_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    rule_version_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("welfare_rule_versions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
    generated_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class PassportConsent(Base):
    """Independent, explicit, expiring, revocable sharing consent for a passport."""

    __tablename__ = "passport_consents"
    __table_args__ = (
        CheckConstraint(
            "recipient_user_id IS NOT NULL OR recipient_farm_id IS NOT NULL OR recipient_label IS NOT NULL",
            name="recipient_required",
        ),
        CheckConstraint(
            "status IN ('active', 'revoked', 'expired')",
            name="status",
        ),
        CheckConstraint(
            "expires_at IS NULL OR expires_at > granted_at",
            name="expires_after_granted",
        ),
        CheckConstraint(
            "status <> 'revoked' OR (revoked_at IS NOT NULL AND revoked_by_user_id IS NOT NULL)",
            name="revoked_fields_required",
        ),
        ForeignKeyConstraint(
            ["passport_id", "animal_id", "farm_id"],
            [
                "welfare_passports.id",
                "welfare_passports.animal_id",
                "welfare_passports.farm_id",
            ],
            name="fk_passport_consents_passport_animal_farm",
            ondelete="RESTRICT",
        ),
        Index("ix_passport_consents_passport_status", "passport_id", "status"),
        Index("ix_passport_consents_animal_status", "animal_id", "status"),
        Index("ix_passport_consents_recipient_farm_status", "recipient_farm_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    passport_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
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
    granted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    recipient_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    recipient_farm_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=True,
    )
    recipient_label: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    shared_scope: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    revoked_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    revocation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
