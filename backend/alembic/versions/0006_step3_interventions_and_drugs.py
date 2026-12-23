"""Step 3 intervention logs and drug declarations tables.

Revision ID: 0006_step3_interventions_and_drugs
Revises: 0005_step3_reminder_jobs
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0006_step3_interventions_and_drugs"
down_revision: str | Sequence[str] | None = "0005_step3_reminder_jobs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `intervention_logs` and `drug_declarations` in FK-safe order."""
    # 1. intervention_logs
    op.create_table(
        "intervention_logs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("animal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "reproductive_event_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("recovery_case_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("intervention_type", sa.String(length=80), nullable=False),
        sa.Column("clinical_reason", sa.Text(), nullable=False),
        sa.Column("practitioner_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("practitioner_reg_no", sa.String(length=100), nullable=True),
        sa.Column("pre_condition", sa.Text(), nullable=True),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column(
            "prescription_file_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recorded_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "vet_verification_status",
            sa.String(length=24),
            server_default=sa.text("'not_verified'"),
            nullable=False,
        ),
        sa.Column("verified_by_vet_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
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
            "vet_verification_status IN ('not_verified', 'verified', 'flagged')",
            name=op.f("ck_intervention_logs_vet_verification_status"),
        ),
        sa.CheckConstraint(
            "vet_verification_status <> 'verified' OR (verified_by_vet_id IS NOT NULL AND verified_at IS NOT NULL)",
            name=op.f("ck_intervention_logs_verified_fields_required"),
        ),
        sa.CheckConstraint(
            "verified_by_vet_id IS NULL OR verified_at IS NOT NULL",
            name=op.f("ck_intervention_logs_verifier_requires_timestamp"),
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_intervention_logs_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["animal_id"],
            ["animals.id"],
            name=op.f("fk_intervention_logs_animal_id_animals"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_intervention_logs_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["practitioner_user_id"],
            ["users.id"],
            name=op.f("fk_intervention_logs_practitioner_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["prescription_file_id", "farm_id"],
            ["media_files.id", "media_files.farm_id"],
            name="fk_intervention_logs_prescription_farm_media",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recorded_by_user_id"],
            ["users.id"],
            name=op.f("fk_intervention_logs_recorded_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recovery_case_id", "animal_id", "farm_id"],
            [
                "recovery_cases.id",
                "recovery_cases.animal_id",
                "recovery_cases.farm_id",
            ],
            name="fk_intervention_logs_case_animal_farm",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reproductive_event_id", "animal_id", "farm_id"],
            [
                "reproductive_events.id",
                "reproductive_events.animal_id",
                "reproductive_events.farm_id",
            ],
            name="fk_intervention_logs_event_animal_farm",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by_vet_id"],
            ["users.id"],
            name=op.f("fk_intervention_logs_verified_by_vet_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_intervention_logs")),
        sa.UniqueConstraint(
            "id",
            "farm_id",
            name="uq_intervention_logs_id_farm_id",
        ),
    )
    op.create_index(
        "ix_intervention_logs_animal_occurred",
        "intervention_logs",
        ["animal_id", sa.text("occurred_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_intervention_logs_farm_occurred",
        "intervention_logs",
        ["farm_id", sa.text("occurred_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_intervention_logs_practitioner_user_id",
        "intervention_logs",
        ["practitioner_user_id"],
        unique=False,
    )

    # 2. drug_declarations
    op.create_table(
        "drug_declarations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("intervention_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("declaration_type", sa.String(length=40), nullable=False),
        sa.Column("drug_name", sa.String(length=160), nullable=True),
        sa.Column("dose_text", sa.String(length=160), nullable=True),
        sa.Column("route_text", sa.String(length=80), nullable=True),
        sa.Column("withdrawal_days", sa.Integer(), nullable=True),
        sa.Column("statement_text", sa.Text(), nullable=True),
        sa.Column("declared_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "declared_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "verification_status",
            sa.String(length=24),
            server_default=sa.text("'not_verified'"),
            nullable=False,
        ),
        sa.Column("verified_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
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
            "declaration_type IN ('intervention_drug_record', 'zero_oxytocin_pledge', 'withdrawal_notice', 'other')",
            name=op.f("ck_drug_declarations_declaration_type"),
        ),
        sa.CheckConstraint(
            "withdrawal_days IS NULL OR withdrawal_days >= 0",
            name=op.f("ck_drug_declarations_withdrawal_days_non_negative"),
        ),
        sa.CheckConstraint(
            "declaration_type <> 'intervention_drug_record' OR intervention_id IS NOT NULL",
            name=op.f("ck_drug_declarations_intervention_required_for_drug_record"),
        ),
        sa.CheckConstraint(
            "verification_status IN ('not_verified', 'verified', 'flagged')",
            name=op.f("ck_drug_declarations_verification_status"),
        ),
        sa.CheckConstraint(
            "verification_status <> 'verified' OR (verified_by_user_id IS NOT NULL AND verified_at IS NOT NULL)",
            name=op.f("ck_drug_declarations_verified_fields_required"),
        ),
        sa.CheckConstraint(
            "verified_by_user_id IS NULL OR verified_at IS NOT NULL",
            name=op.f("ck_drug_declarations_verifier_requires_timestamp"),
        ),
        sa.ForeignKeyConstraint(
            ["declared_by_user_id"],
            ["users.id"],
            name=op.f("fk_drug_declarations_declared_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_drug_declarations_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["intervention_id", "farm_id"],
            ["intervention_logs.id", "intervention_logs.farm_id"],
            name="fk_drug_declarations_intervention_farm",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by_user_id"],
            ["users.id"],
            name=op.f("fk_drug_declarations_verified_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drug_declarations")),
        sa.UniqueConstraint(
            "id",
            "farm_id",
            name="uq_drug_declarations_id_farm_id",
        ),
    )
    op.create_index(
        "ix_drug_declarations_farm_type_declared",
        "drug_declarations",
        ["farm_id", "declaration_type", sa.text("declared_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_drug_declarations_intervention_id",
        "drug_declarations",
        ["intervention_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop `drug_declarations` and `intervention_logs` in reverse FK order."""
    op.drop_index("ix_drug_declarations_intervention_id", table_name="drug_declarations")
    op.drop_index(
        "ix_drug_declarations_farm_type_declared",
        table_name="drug_declarations",
    )
    op.drop_table("drug_declarations")

    op.drop_index(
        "ix_intervention_logs_practitioner_user_id",
        table_name="intervention_logs",
    )
    op.drop_index(
        "ix_intervention_logs_farm_occurred",
        table_name="intervention_logs",
    )
    op.drop_index(
        "ix_intervention_logs_animal_occurred",
        table_name="intervention_logs",
    )
    op.drop_table("intervention_logs")
