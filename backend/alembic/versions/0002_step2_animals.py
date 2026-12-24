"""Step 2 animals table with lifetime UUID identity and death-verification fields.

Revision ID: 0002_step2_animals
Revises: 0001_m1_identity_and_tenants
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_step2_animals"
down_revision: str | Sequence[str] | None = "0001_m1_identity_and_tenants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the `animals` table per approved Rev 2.1 schema (no colour column)."""
    op.create_table(
        "animals",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("current_farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pashu_aadhaar_tag", sa.String(length=64), nullable=True),
        sa.Column("display_name", sa.String(length=120), nullable=True),
        sa.Column("species", sa.String(length=20), nullable=False),
        sa.Column("breed", sa.String(length=100), nullable=True),
        sa.Column("sex", sa.String(length=16), nullable=False),
        sa.Column("dob", sa.Date(), nullable=True),
        sa.Column(
            "dob_is_estimated",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("mother_animal_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "status",
            sa.String(length=24),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column("deceased_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "death_reported_by_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "death_verification_status",
            sa.String(length=28),
            server_default=sa.text("'not_applicable'"),
            nullable=False,
        ),
        sa.Column(
            "death_verified_by_vet_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("death_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("death_verification_note", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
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
            "species IN ('cow', 'buffalo')",
            name=op.f("ck_animals_species"),
        ),
        sa.CheckConstraint(
            "sex IN ('female', 'male', 'unknown')",
            name=op.f("ck_animals_sex"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'transferred', 'sold', 'deceased', 'inactive')",
            name=op.f("ck_animals_status"),
        ),
        sa.CheckConstraint(
            "death_verification_status IN ('not_applicable', 'pending_vet_verification', 'verified', 'flagged')",
            name=op.f("ck_animals_death_verification_status"),
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_animals_version_positive"),
        ),
        sa.CheckConstraint(
            "mother_animal_id IS NULL OR mother_animal_id <> id",
            name=op.f("ck_animals_mother_not_self"),
        ),
        sa.CheckConstraint(
            "status <> 'deceased' OR (deceased_at IS NOT NULL AND death_reported_by_user_id IS NOT NULL AND death_verification_status <> 'not_applicable')",
            name=op.f("ck_animals_deceased_fields_required"),
        ),
        sa.CheckConstraint(
            "status = 'deceased' OR (deceased_at IS NULL AND death_reported_by_user_id IS NULL AND death_verification_status = 'not_applicable' AND death_verified_by_vet_id IS NULL AND death_verified_at IS NULL)",
            name=op.f("ck_animals_non_deceased_fields_null"),
        ),
        sa.CheckConstraint(
            "death_verification_status <> 'verified' OR (death_verified_by_vet_id IS NOT NULL AND death_verified_at IS NOT NULL)",
            name=op.f("ck_animals_death_verified_fields_required"),
        ),
        sa.CheckConstraint(
            "death_verified_by_vet_id IS NULL OR death_verified_at IS NOT NULL",
            name=op.f("ck_animals_death_verifier_requires_timestamp"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_animals_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["current_farm_id"],
            ["farms.id"],
            name=op.f("fk_animals_current_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["death_reported_by_user_id"],
            ["users.id"],
            name=op.f("fk_animals_death_reported_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["death_verified_by_vet_id"],
            ["users.id"],
            name=op.f("fk_animals_death_verified_by_vet_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["mother_animal_id"],
            ["animals.id"],
            name=op.f("fk_animals_mother_animal_id_animals"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_animals")),
    )
    op.create_index(
        "uq_animals_pashu_aadhaar",
        "animals",
        ["pashu_aadhaar_tag"],
        unique=True,
        postgresql_where=sa.text("pashu_aadhaar_tag IS NOT NULL"),
    )
    op.create_index(
        "ix_animals_current_farm_status",
        "animals",
        ["current_farm_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_animals_mother_animal_id",
        "animals",
        ["mother_animal_id"],
        unique=False,
    )
    op.create_index(
        "ix_animals_death_pending_verification",
        "animals",
        ["death_verification_status"],
        unique=False,
        postgresql_where=sa.text("death_verification_status = 'pending_vet_verification'"),
    )


def downgrade() -> None:
    """Drop the `animals` table and its indexes cleanly."""
    op.drop_index("ix_animals_death_pending_verification", table_name="animals")
    op.drop_index("ix_animals_mother_animal_id", table_name="animals")
    op.drop_index("ix_animals_current_farm_status", table_name="animals")
    op.drop_index("uq_animals_pashu_aadhaar", table_name="animals")
    op.drop_table("animals")
