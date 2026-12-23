"""Recovery case, follow-up, and reminder job ORM models (Step 3 / Migrations 0004 & 0005).

Design invariants:
- `recovery_cases.linked_event_id` is NOT NULL and enforced via composite FK
  `(linked_event_id, animal_id, farm_id)` -> `reproductive_events(id, animal_id, farm_id)`.
- `farm_id` is an immutable snapshot of the originating farm (Option A isolation).
- `followups.status` includes `'cancelled'` per Approved Decision 1.
- Creator/scheduler identity is captured transactionally in `audit_logs`
  (no extra `created_by_user_id` or `scheduled_by_user_id` columns per Decision 6).
- `reminder_jobs` is a lightweight DB-backed queue (zero external providers).
"""

from datetime import date, datetime
from typing import Optional
import uuid

from sqlalchemy import (
    CheckConstraint,
    Date,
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


class RecoveryCase(Base):
    """Closed-loop recovery case linked to an animal's reproductive event and farm."""

    __tablename__ = "recovery_cases"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planned', 'completed', 'overdue', 'not_verified')",
            name="status",
        ),
        CheckConstraint(
            "status <> 'planned' OR due_date IS NOT NULL",
            name="planned_requires_due_date",
        ),
        CheckConstraint(
            "status <> 'completed' OR (closed_at IS NOT NULL AND closed_by_vet_id IS NOT NULL)",
            name="completed_fields_required",
        ),
        CheckConstraint(
            "closed_at IS NULL OR closed_at >= opened_at",
            name="closed_after_opened",
        ),
        CheckConstraint(
            "version >= 1",
            name="version_positive",
        ),
        UniqueConstraint(
            "id",
            "farm_id",
            name="uq_recovery_cases_id_farm_id",
        ),
        UniqueConstraint(
            "id",
            "animal_id",
            "farm_id",
            name="uq_recovery_cases_id_animal_farm",
        ),
        ForeignKeyConstraint(
            ["linked_event_id", "animal_id", "farm_id"],
            [
                "reproductive_events.id",
                "reproductive_events.animal_id",
                "reproductive_events.farm_id",
            ],
            name="fk_recovery_cases_event_animal_farm",
            ondelete="RESTRICT",
        ),
        Index("ix_recovery_cases_farm_status_due", "farm_id", "status", "due_date"),
        Index("ix_recovery_cases_animal_opened", "animal_id", text("opened_at DESC")),
        Index("ix_recovery_cases_assigned_vet_status", "assigned_vet_id", "status"),
        Index("ix_recovery_cases_linked_event_id", "linked_event_id"),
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
    linked_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'planned'"),
    )
    assigned_vet_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    closed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    closed_by_vet_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    closure_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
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


class Followup(Base):
    """Scheduled/completed/cancelled follow-up check linked to a recovery case."""

    __tablename__ = "followups"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planned', 'completed', 'overdue', 'not_verified', 'cancelled')",
            name="status",
        ),
        CheckConstraint(
            "status <> 'completed' OR (completed_at IS NOT NULL AND performed_by_user_id IS NOT NULL)",
            name="completed_fields_required",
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
            "recovery_case_id",
            "farm_id",
            name="uq_followups_id_case_farm",
        ),
        ForeignKeyConstraint(
            ["recovery_case_id", "farm_id"],
            ["recovery_cases.id", "recovery_cases.farm_id"],
            name="fk_followups_case_farm_recovery",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["evidence_file_id", "farm_id"],
            ["media_files.id", "media_files.farm_id"],
            name="fk_followups_evidence_farm_media",
            ondelete="RESTRICT",
        ),
        Index("ix_followups_case_due_at", "recovery_case_id", "due_at"),
        Index("ix_followups_farm_status_due_at", "farm_id", "status", "due_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    recovery_case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'planned'"),
    )
    performed_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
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
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_file_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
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


class ReminderJob(Base):
    """Lightweight DB-backed due/overdue reminder tracking record."""

    __tablename__ = "reminder_jobs"
    __table_args__ = (
        CheckConstraint(
            "reminder_type IN ('upcoming_due', 'due_today', 'overdue_followup')",
            name="reminder_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'dispatched', 'acknowledged', 'cancelled', 'failed')",
            name="status",
        ),
        CheckConstraint(
            "attempt_count >= 0",
            name="attempt_count_non_negative",
        ),
        CheckConstraint(
            "status <> 'dispatched' OR dispatched_at IS NOT NULL",
            name="dispatched_requires_timestamp",
        ),
        ForeignKeyConstraint(
            ["recovery_case_id", "farm_id"],
            ["recovery_cases.id", "recovery_cases.farm_id"],
            name="fk_reminder_jobs_case_farm_recovery",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["followup_id", "recovery_case_id", "farm_id"],
            ["followups.id", "followups.recovery_case_id", "followups.farm_id"],
            name="fk_reminder_jobs_followup_case_farm",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_reminder_jobs_pending_scheduled",
            "status",
            "scheduled_for",
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_reminder_jobs_farm_status", "farm_id", "status"),
        Index("ix_reminder_jobs_recovery_case_id", "recovery_case_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    recovery_case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
    )
    followup_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    recipient_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    reminder_type: Mapped[str] = mapped_column(String(32), nullable=False)
    scheduled_for: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        unique=True,
    )
    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        server_default=text("'pending'"),
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )
    last_attempt_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    dispatched_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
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
