"""Step 4 inspector field checks, Digital Welfare Passports, and independent consents.

Revision ID: 0008_step4_passports_and_inspector
Revises: 0007_step4_welfare_rules_and_tiers
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0008_step4_passports_and_inspector"
down_revision: str | Sequence[str] | None = "0007_step4_welfare_rules_and_tiers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `field_checks`, `welfare_passports`, and `passport_consents`."""
    # 1. field_checks (append-only, no updated_at)
    op.create_table(
        "field_checks",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("inspector_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("check_type", sa.String(length=32), nullable=False),
        sa.Column("linked_case_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("linked_animal_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "linked_declaration_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("findings", sa.Text(), nullable=False),
        sa.Column("outcome_status", sa.String(length=24), nullable=False),
        sa.Column("evidence_file_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "check_type IN ('routine_audit', 'flagged_case_review', 'drug_spot_check', 'calf_adoption_check')",
            name=op.f("ck_field_checks_check_type"),
        ),
        sa.CheckConstraint(
            "outcome_status IN ('verified', 'needs_followup', 'not_verified', 'escalated')",
            name=op.f("ck_field_checks_outcome_status"),
        ),
        sa.ForeignKeyConstraint(
            ["evidence_file_id", "farm_id"],
            ["media_files.id", "media_files.farm_id"],
            name="fk_field_checks_evidence_farm_media",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_field_checks_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["inspector_user_id"],
            ["users.id"],
            name=op.f("fk_field_checks_inspector_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["linked_animal_id"],
            ["animals.id"],
            name=op.f("fk_field_checks_linked_animal_id_animals"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["linked_case_id", "farm_id"],
            ["recovery_cases.id", "recovery_cases.farm_id"],
            name="fk_field_checks_case_farm_recovery",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["linked_declaration_id", "farm_id"],
            ["drug_declarations.id", "drug_declarations.farm_id"],
            name="fk_field_checks_declaration_farm_drugs",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_field_checks")),
    )
    op.create_index(
        "ix_field_checks_farm_checked_at",
        "field_checks",
        ["farm_id", sa.text("checked_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_field_checks_inspector_user_id",
        "field_checks",
        ["inspector_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_field_checks_linked_case_id",
        "field_checks",
        ["linked_case_id"],
        unique=False,
    )

    # 2. welfare_passports (JSON snapshot metadata only per Decision 3)
    op.create_table(
        "welfare_passports",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("animal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("passport_code", sa.String(length=128), nullable=False),
        sa.Column("pdf_file_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "snapshot_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("rule_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column(
            "generated_by_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('active', 'superseded', 'revoked')",
            name=op.f("ck_welfare_passports_status"),
        ),
        sa.CheckConstraint(
            "expires_at IS NULL OR expires_at > generated_at",
            name=op.f("ck_welfare_passports_expires_after_generated"),
        ),
        sa.ForeignKeyConstraint(
            ["animal_id"],
            ["animals.id"],
            name=op.f("fk_welfare_passports_animal_id_animals"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_welfare_passports_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["generated_by_user_id"],
            ["users.id"],
            name=op.f("fk_welfare_passports_generated_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["pdf_file_id", "farm_id"],
            ["media_files.id", "media_files.farm_id"],
            name="fk_welfare_passports_pdf_farm_media",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["rule_version_id"],
            ["welfare_rule_versions.id"],
            name=op.f("fk_welfare_passports_rule_version_id_welfare_rule_versions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_welfare_passports")),
        sa.UniqueConstraint(
            "passport_code",
            name=op.f("uq_welfare_passports_passport_code"),
        ),
        sa.UniqueConstraint(
            "id",
            "animal_id",
            "farm_id",
            name="uq_welfare_passports_id_animal_farm",
        ),
    )
    op.create_index(
        "ix_welfare_passports_animal_generated",
        "welfare_passports",
        ["animal_id", sa.text("generated_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_welfare_passports_farm_id",
        "welfare_passports",
        ["farm_id"],
        unique=False,
    )

    # 3. passport_consents (decoupled from animal_transfers)
    op.create_table(
        "passport_consents",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("passport_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("animal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("granted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipient_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("recipient_farm_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("recipient_label", sa.String(length=200), nullable=True),
        sa.Column(
            "shared_scope",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("revocation_reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "recipient_user_id IS NOT NULL OR recipient_farm_id IS NOT NULL OR recipient_label IS NOT NULL",
            name=op.f("ck_passport_consents_recipient_required"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'revoked', 'expired')",
            name=op.f("ck_passport_consents_status"),
        ),
        sa.CheckConstraint(
            "expires_at IS NULL OR expires_at > granted_at",
            name=op.f("ck_passport_consents_expires_after_granted"),
        ),
        sa.CheckConstraint(
            "status <> 'revoked' OR (revoked_at IS NOT NULL AND revoked_by_user_id IS NOT NULL)",
            name=op.f("ck_passport_consents_revoked_fields_required"),
        ),
        sa.ForeignKeyConstraint(
            ["animal_id"],
            ["animals.id"],
            name=op.f("fk_passport_consents_animal_id_animals"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_passport_consents_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
            name=op.f("fk_passport_consents_granted_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["passport_id", "animal_id", "farm_id"],
            [
                "welfare_passports.id",
                "welfare_passports.animal_id",
                "welfare_passports.farm_id",
            ],
            name="fk_passport_consents_passport_animal_farm",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_farm_id"],
            ["farms.id"],
            name=op.f("fk_passport_consents_recipient_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_user_id"],
            ["users.id"],
            name=op.f("fk_passport_consents_recipient_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by_user_id"],
            ["users.id"],
            name=op.f("fk_passport_consents_revoked_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_passport_consents")),
    )
    op.create_index(
        "ix_passport_consents_passport_status",
        "passport_consents",
        ["passport_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_passport_consents_animal_status",
        "passport_consents",
        ["animal_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_passport_consents_recipient_farm_status",
        "passport_consents",
        ["recipient_farm_id", "status"],
        unique=False,
    )


def downgrade() -> None:
    """Drop `passport_consents`, `welfare_passports`, and `field_checks`."""
    op.drop_index(
        "ix_passport_consents_recipient_farm_status",
        table_name="passport_consents",
    )
    op.drop_index("ix_passport_consents_animal_status", table_name="passport_consents")
    op.drop_index(
        "ix_passport_consents_passport_status",
        table_name="passport_consents",
    )
    op.drop_table("passport_consents")

    op.drop_index("ix_welfare_passports_farm_id", table_name="welfare_passports")
    op.drop_index(
        "ix_welfare_passports_animal_generated",
        table_name="welfare_passports",
    )
    op.drop_table("welfare_passports")

    op.drop_index("ix_field_checks_linked_case_id", table_name="field_checks")
    op.drop_index("ix_field_checks_inspector_user_id", table_name="field_checks")
    op.drop_index("ix_field_checks_farm_checked_at", table_name="field_checks")
    op.drop_table("field_checks")
