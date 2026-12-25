"""Step 3 lightweight DB-backed reminder jobs table.

Revision ID: 0005_step3_reminder_jobs
Revises: 0004_step3_media_and_recovery
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0005_step3_reminder_jobs"
down_revision: str | Sequence[str] | None = "0004_step3_media_and_recovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `reminder_jobs` with composite FKs and partial pending index."""
    op.create_table(
        "reminder_jobs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("recovery_case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("followup_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipient_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reminder_type", sa.String(length=32), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=200), nullable=False),
        sa.Column(
            "status",
            sa.String(length=24),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "reminder_type IN ('upcoming_due', 'due_today', 'overdue_followup')",
            name=op.f("ck_reminder_jobs_reminder_type"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'dispatched', 'acknowledged', 'cancelled', 'failed')",
            name=op.f("ck_reminder_jobs_status"),
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name=op.f("ck_reminder_jobs_attempt_count_non_negative"),
        ),
        sa.CheckConstraint(
            "status <> 'dispatched' OR dispatched_at IS NOT NULL",
            name=op.f("ck_reminder_jobs_dispatched_requires_timestamp"),
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_reminder_jobs_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["followup_id", "recovery_case_id", "farm_id"],
            ["followups.id", "followups.recovery_case_id", "followups.farm_id"],
            name="fk_reminder_jobs_followup_case_farm",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_user_id"],
            ["users.id"],
            name=op.f("fk_reminder_jobs_recipient_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recovery_case_id", "farm_id"],
            ["recovery_cases.id", "recovery_cases.farm_id"],
            name="fk_reminder_jobs_case_farm_recovery",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reminder_jobs")),
        sa.UniqueConstraint(
            "idempotency_key",
            name=op.f("uq_reminder_jobs_idempotency_key"),
        ),
    )
    op.create_index(
        "ix_reminder_jobs_pending_scheduled",
        "reminder_jobs",
        ["status", "scheduled_for"],
        unique=False,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "ix_reminder_jobs_farm_status",
        "reminder_jobs",
        ["farm_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_reminder_jobs_recovery_case_id",
        "reminder_jobs",
        ["recovery_case_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop `reminder_jobs` and its indexes cleanly."""
    op.drop_index("ix_reminder_jobs_recovery_case_id", table_name="reminder_jobs")
    op.drop_index("ix_reminder_jobs_farm_status", table_name="reminder_jobs")
    op.drop_index("ix_reminder_jobs_pending_scheduled", table_name="reminder_jobs")
    op.drop_table("reminder_jobs")
