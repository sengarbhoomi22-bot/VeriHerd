"""Step 2 complication categories, reproductive events, complications, and transfers.

Revision ID: 0003_step2_repro_and_transfers
Revises: 0002_step2_animals
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003_step2_repro_and_transfers"
down_revision: str | Sequence[str] | None = "0002_step2_animals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the 4 Step 2 reproductive & transfer tables in FK-safe order."""
    # 1. complication_categories
    op.create_table(
        "complication_categories",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=160), nullable=False),
        sa.Column("group_name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "is_vet_approved",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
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
            "is_vet_approved = false OR (approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL)",
            name=op.f("ck_complication_categories_approved_fields_required"),
        ),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name=op.f("fk_complication_categories_approved_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_complication_categories")),
        sa.UniqueConstraint("code", name=op.f("uq_complication_categories_code")),
    )

    # 2. reproductive_events
    op.create_table(
        "reproductive_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("animal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "vet_verification_status",
            sa.String(length=24),
            server_default=sa.text("'not_verified'"),
            nullable=False,
        ),
        sa.Column("verified_by_vet_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_note", sa.Text(), nullable=True),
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
            "event_type IN ('service_ai', 'pregnancy_check', 'calving', 'complication')",
            name=op.f("ck_reproductive_events_event_type"),
        ),
        sa.CheckConstraint(
            "vet_verification_status IN ('not_verified', 'verified', 'flagged')",
            name=op.f("ck_reproductive_events_vet_verification_status"),
        ),
        sa.CheckConstraint(
            "vet_verification_status <> 'verified' OR (verified_by_vet_id IS NOT NULL AND verified_at IS NOT NULL)",
            name=op.f("ck_reproductive_events_verified_fields_required"),
        ),
        sa.CheckConstraint(
            "verified_by_vet_id IS NULL OR verified_at IS NOT NULL",
            name=op.f("ck_reproductive_events_verifier_requires_timestamp"),
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_reproductive_events_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["animal_id"],
            ["animals.id"],
            name=op.f("fk_reproductive_events_animal_id_animals"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_reproductive_events_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_reproductive_events_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by_vet_id"],
            ["users.id"],
            name=op.f("fk_reproductive_events_verified_by_vet_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reproductive_events")),
        sa.UniqueConstraint(
            "id",
            "farm_id",
            name="uq_reproductive_events_id_farm_id",
        ),
        sa.UniqueConstraint(
            "id",
            "animal_id",
            "farm_id",
            name="uq_reproductive_events_id_animal_farm",
        ),
    )
    op.create_index(
        "ix_reproductive_events_animal_occurred",
        "reproductive_events",
        ["animal_id", sa.text("occurred_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_reproductive_events_farm_type_occurred",
        "reproductive_events",
        ["farm_id", "event_type", sa.text("occurred_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_reproductive_events_verification_status",
        "reproductive_events",
        ["vet_verification_status"],
        unique=False,
    )

    # 3. complications
    op.create_table(
        "complications",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "reproductive_event_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "severity",
            sa.String(length=20),
            server_default=sa.text("'unknown'"),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "vet_approved_category",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("verified_by_vet_id", postgresql.UUID(as_uuid=True), nullable=True),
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
            "severity IN ('mild', 'moderate', 'severe', 'unknown')",
            name=op.f("ck_complications_severity"),
        ),
        sa.CheckConstraint(
            "vet_approved_category = false OR (verified_by_vet_id IS NOT NULL AND verified_at IS NOT NULL)",
            name=op.f("ck_complications_approved_fields_required"),
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["complication_categories.id"],
            name=op.f("fk_complications_category_id_complication_categories"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_complications_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reproductive_event_id", "farm_id"],
            ["reproductive_events.id", "reproductive_events.farm_id"],
            name="fk_complications_event_farm_repro",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by_vet_id"],
            ["users.id"],
            name=op.f("fk_complications_verified_by_vet_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_complications")),
    )
    op.create_index(
        "ix_complications_event_id",
        "complications",
        ["reproductive_event_id"],
        unique=False,
    )
    op.create_index(
        "ix_complications_farm_category",
        "complications",
        ["farm_id", "category_id"],
        unique=False,
    )

    # 4. animal_transfers (decoupled from passport_consents; one pending per animal)
    op.create_table(
        "animal_transfers",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("animal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("from_farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("to_farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column(
            "initiated_by_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("transferred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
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
            "status IN ('pending', 'completed', 'cancelled', 'rejected')",
            name=op.f("ck_animal_transfers_status"),
        ),
        sa.CheckConstraint(
            "from_farm_id <> to_farm_id",
            name=op.f("ck_animal_transfers_distinct_farms"),
        ),
        sa.CheckConstraint(
            "status <> 'completed' OR (approved_by_user_id IS NOT NULL AND transferred_at IS NOT NULL)",
            name=op.f("ck_animal_transfers_completed_fields_required"),
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_animal_transfers_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["animal_id"],
            ["animals.id"],
            name=op.f("fk_animal_transfers_animal_id_animals"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name=op.f("fk_animal_transfers_approved_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["from_farm_id"],
            ["farms.id"],
            name=op.f("fk_animal_transfers_from_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["initiated_by_user_id"],
            ["users.id"],
            name=op.f("fk_animal_transfers_initiated_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["to_farm_id"],
            ["farms.id"],
            name=op.f("fk_animal_transfers_to_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_animal_transfers")),
    )
    op.create_index(
        "uq_animal_transfers_one_pending",
        "animal_transfers",
        ["animal_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "ix_animal_transfers_animal_created",
        "animal_transfers",
        ["animal_id", sa.text("created_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_animal_transfers_from_farm_status",
        "animal_transfers",
        ["from_farm_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_animal_transfers_to_farm_status",
        "animal_transfers",
        ["to_farm_id", "status"],
        unique=False,
    )


def downgrade() -> None:
    """Drop the 4 Step 2 reproductive & transfer tables in reverse FK-safe order."""
    op.drop_index("ix_animal_transfers_to_farm_status", table_name="animal_transfers")
    op.drop_index("ix_animal_transfers_from_farm_status", table_name="animal_transfers")
    op.drop_index("ix_animal_transfers_animal_created", table_name="animal_transfers")
    op.drop_index("uq_animal_transfers_one_pending", table_name="animal_transfers")
    op.drop_table("animal_transfers")

    op.drop_index("ix_complications_farm_category", table_name="complications")
    op.drop_index("ix_complications_event_id", table_name="complications")
    op.drop_table("complications")

    op.drop_index(
        "ix_reproductive_events_verification_status",
        table_name="reproductive_events",
    )
    op.drop_index(
        "ix_reproductive_events_farm_type_occurred",
        table_name="reproductive_events",
    )
    op.drop_index(
        "ix_reproductive_events_animal_occurred",
        table_name="reproductive_events",
    )
    op.drop_table("reproductive_events")

    op.drop_table("complication_categories")
