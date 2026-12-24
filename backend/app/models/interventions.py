"""Intervention log and drug declaration ORM models (Step 3 / Migration 0006).

Design invariants:
- `intervention_logs` enforces composite FKs to `reproductive_events`,
  `recovery_cases`, and `media_files` within the same `farm_id` (and `animal_id`
  where applicable).
- `drug_declarations` enforces composite FK to `intervention_logs(id, farm_id)`
  and requires `intervention_id IS NOT NULL` for `'intervention_drug_record'`.
- Farmer declarations always start `'not_verified'`; only an active farm
  `veterinarian` may verify or flag them.
"""

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import (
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


class InterventionLog(Base):
    """Traceable procedure or clinical intervention recorded on an animal."""

    __tablename__ = "intervention_logs"
    __table_args__ = (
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
            name="uq_intervention_logs_id_farm_id",
        ),
        ForeignKeyConstraint(
            ["reproductive_event_id", "animal_id", "farm_id"],
            [
                "reproductive_events.id",
                "reproductive_events.animal_id",
                "reproductive_events.farm_id",
            ],
            name="fk_intervention_logs_event_animal_farm",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["recovery_case_id", "animal_id", "farm_id"],
            [
                "recovery_cases.id",
                "recovery_cases.animal_id",
                "recovery_cases.farm_id",
            ],
            name="fk_intervention_logs_case_animal_farm",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["prescription_file_id", "farm_id"],
            ["media_files.id", "media_files.farm_id"],
            name="fk_intervention_logs_prescription_farm_media",
            ondelete="RESTRICT",
        ),
        Index("ix_intervention_logs_animal_occurred", "animal_id", text("occurred_at DESC")),
        Index("ix_intervention_logs_farm_occurred", "farm_id", text("occurred_at DESC")),
        Index("ix_intervention_logs_practitioner_user_id", "practitioner_user_id"),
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
    reproductive_event_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    recovery_case_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    intervention_type: Mapped[str] = mapped_column(String(80), nullable=False)
    clinical_reason: Mapped[str] = mapped_column(Text, nullable=False)
    practitioner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    practitioner_reg_no: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    pre_condition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    outcome: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    prescription_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    recorded_by_user_id: Mapped[uuid.UUID] = mapped_column(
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


class DrugDeclaration(Base):
    """Declared medication or farm-level drug pledge kept distinct from vet verification."""

    __tablename__ = "drug_declarations"
    __table_args__ = (
        CheckConstraint(
            "declaration_type IN ('intervention_drug_record', 'zero_oxytocin_pledge', 'withdrawal_notice', 'other')",
            name="declaration_type",
        ),
        CheckConstraint(
            "withdrawal_days IS NULL OR withdrawal_days >= 0",
            name="withdrawal_days_non_negative",
        ),
        CheckConstraint(
            "declaration_type <> 'intervention_drug_record' OR intervention_id IS NOT NULL",
            name="intervention_required_for_drug_record",
        ),
        CheckConstraint(
            "verification_status IN ('not_verified', 'verified', 'flagged')",
            name="verification_status",
        ),
        CheckConstraint(
            "verification_status <> 'verified' OR (verified_by_user_id IS NOT NULL AND verified_at IS NOT NULL)",
            name="verified_fields_required",
        ),
        CheckConstraint(
            "verified_by_user_id IS NULL OR verified_at IS NOT NULL",
            name="verifier_requires_timestamp",
        ),
        UniqueConstraint(
            "id",
            "farm_id",
            name="uq_drug_declarations_id_farm_id",
        ),
        ForeignKeyConstraint(
            ["intervention_id", "farm_id"],
            ["intervention_logs.id", "intervention_logs.farm_id"],
            name="fk_drug_declarations_intervention_farm",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_drug_declarations_farm_type_declared",
            "farm_id",
            "declaration_type",
            text("declared_at DESC"),
        ),
        Index("ix_drug_declarations_intervention_id", "intervention_id"),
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
    intervention_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    declaration_type: Mapped[str] = mapped_column(String(40), nullable=False)
    drug_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    dose_text: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    route_text: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    withdrawal_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    statement_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    declared_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    declared_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    verification_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'not_verified'"),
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
