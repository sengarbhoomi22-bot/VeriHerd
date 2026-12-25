"""Step 3 private media metadata, recovery cases, and follow-ups.

Revision ID: 0004_step3_media_and_recovery
Revises: 0003_step2_repro_and_transfers
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004_step3_media_and_recovery"
down_revision: str | Sequence[str] | None = "0003_step2_repro_and_transfers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `media_files`, `recovery_cases`, and `followups` in FK-safe order."""
    # 1. media_files (metadata-only private records per Decision 3)
    op.create_table(
        "media_files",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("uploaded_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("storage_bucket", sa.String(length=120), nullable=False),
        sa.Column("object_key", sa.String(length=512), nullable=False),
        sa.Column("purpose", sa.String(length=40), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_checksum", sa.String(length=64), nullable=True),
        sa.Column(
            "visibility",
            sa.String(length=16),
            server_default=sa.text("'private'"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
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
            "purpose IN ('prescription', 'followup_evidence', 'field_check_evidence', 'calf_handover_photo', 'calf_survival_photo', 'passport_pdf')",
            name=op.f("ck_media_files_purpose"),
        ),
        sa.CheckConstraint(
            "size_bytes > 0",
            name=op.f("ck_media_files_size_bytes_positive"),
        ),
        sa.CheckConstraint(
            "visibility = 'private'",
            name=op.f("ck_media_files_visibility_private"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'quarantined', 'deleted')",
            name=op.f("ck_media_files_status"),
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_media_files_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"],
            ["users.id"],
            name=op.f("fk_media_files_uploaded_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_files")),
        sa.UniqueConstraint("object_key", name=op.f("uq_media_files_object_key")),
        sa.UniqueConstraint(
            "id",
            "farm_id",
            name="uq_media_files_id_farm_id",
        ),
    )
    op.create_index(
        "ix_media_files_farm_purpose",
        "media_files",
        ["farm_id", "purpose"],
        unique=False,
    )
    op.create_index(
        "ix_media_files_farm_status",
        "media_files",
        ["farm_id", "status"],
        unique=False,
    )

    # 2. recovery_cases (linked_event_id NOT NULL per Decision 2)
    op.create_table(
        "recovery_cases",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("animal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("linked_event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "opened_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=24),
            server_default=sa.text("'planned'"),
            nullable=False,
        ),
        sa.Column("assigned_vet_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_by_vet_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("closure_note", sa.Text(), nullable=True),
        sa.Column(
            "version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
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
            "status IN ('planned', 'completed', 'overdue', 'not_verified')",
            name=op.f("ck_recovery_cases_status"),
        ),
        sa.CheckConstraint(
            "status <> 'planned' OR due_date IS NOT NULL",
            name=op.f("ck_recovery_cases_planned_requires_due_date"),
        ),
        sa.CheckConstraint(
            "status <> 'completed' OR (closed_at IS NOT NULL AND closed_by_vet_id IS NOT NULL)",
            name=op.f("ck_recovery_cases_completed_fields_required"),
        ),
        sa.CheckConstraint(
            "closed_at IS NULL OR closed_at >= opened_at",
            name=op.f("ck_recovery_cases_closed_after_opened"),
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_recovery_cases_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["animal_id"],
            ["animals.id"],
            name=op.f("fk_recovery_cases_animal_id_animals"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["assigned_vet_id"],
            ["users.id"],
            name=op.f("fk_recovery_cases_assigned_vet_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["closed_by_vet_id"],
            ["users.id"],
            name=op.f("fk_recovery_cases_closed_by_vet_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_recovery_cases_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["linked_event_id", "animal_id", "farm_id"],
            [
                "reproductive_events.id",
                "reproductive_events.animal_id",
                "reproductive_events.farm_id",
            ],
            name="fk_recovery_cases_event_animal_farm",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recovery_cases")),
        sa.UniqueConstraint(
            "id",
            "farm_id",
            name="uq_recovery_cases_id_farm_id",
        ),
        sa.UniqueConstraint(
            "id",
            "animal_id",
            "farm_id",
            name="uq_recovery_cases_id_animal_farm",
        ),
    )
    op.create_index(
        "ix_recovery_cases_farm_status_due",
        "recovery_cases",
        ["farm_id", "status", "due_date"],
        unique=False,
    )
    op.create_index(
        "ix_recovery_cases_animal_opened",
        "recovery_cases",
        ["animal_id", sa.text("opened_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_recovery_cases_assigned_vet_status",
        "recovery_cases",
        ["assigned_vet_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_recovery_cases_linked_event_id",
        "recovery_cases",
        ["linked_event_id"],
        unique=False,
    )

    # 3. followups (includes 'cancelled' per Decision 1)
    op.create_table(
        "followups",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("recovery_case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status",
            sa.String(length=24),
            server_default=sa.text("'planned'"),
            nullable=False,
        ),
        sa.Column("performed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("verified_by_vet_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("evidence_file_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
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
            "status IN ('planned', 'completed', 'overdue', 'not_verified', 'cancelled')",
            name=op.f("ck_followups_status"),
        ),
        sa.CheckConstraint(
            "status <> 'completed' OR (completed_at IS NOT NULL AND performed_by_user_id IS NOT NULL)",
            name=op.f("ck_followups_completed_fields_required"),
        ),
        sa.CheckConstraint(
            "verified_by_vet_id IS NULL OR verified_at IS NOT NULL",
            name=op.f("ck_followups_verifier_requires_timestamp"),
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_followups_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["evidence_file_id", "farm_id"],
            ["media_files.id", "media_files.farm_id"],
            name="fk_followups_evidence_farm_media",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_followups_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["performed_by_user_id"],
            ["users.id"],
            name=op.f("fk_followups_performed_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recovery_case_id", "farm_id"],
            ["recovery_cases.id", "recovery_cases.farm_id"],
            name="fk_followups_case_farm_recovery",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by_vet_id"],
            ["users.id"],
            name=op.f("fk_followups_verified_by_vet_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_followups")),
        sa.UniqueConstraint(
            "id",
            "recovery_case_id",
            "farm_id",
            name="uq_followups_id_case_farm",
        ),
    )
    op.create_index(
        "ix_followups_case_due_at",
        "followups",
        ["recovery_case_id", "due_at"],
        unique=False,
    )
    op.create_index(
        "ix_followups_farm_status_due_at",
        "followups",
        ["farm_id", "status", "due_at"],
        unique=False,
    )


def downgrade() -> None:
    """Drop `followups`, `recovery_cases`, and `media_files` in reverse FK order."""
    op.drop_index("ix_followups_farm_status_due_at", table_name="followups")
    op.drop_index("ix_followups_case_due_at", table_name="followups")
    op.drop_table("followups")

    op.drop_index("ix_recovery_cases_linked_event_id", table_name="recovery_cases")
    op.drop_index("ix_recovery_cases_assigned_vet_status", table_name="recovery_cases")
    op.drop_index("ix_recovery_cases_animal_opened", table_name="recovery_cases")
    op.drop_index("ix_recovery_cases_farm_status_due", table_name="recovery_cases")
    op.drop_table("recovery_cases")

    op.drop_index("ix_media_files_farm_status", table_name="media_files")
    op.drop_index("ix_media_files_farm_purpose", table_name="media_files")
    op.drop_table("media_files")
