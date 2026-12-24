"""Step 5 CalfCare adoption and verified Gaushala/NGO governance tables.

Revision ID: 0010_step5_calfcare_and_ngo
Revises: 0009_step4_coop_incentives_and_batch_qr
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0010_step5_calfcare_and_ngo"
down_revision: str | Sequence[str] | None = "0009_step4_coop_incentives_and_batch_qr"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `ngo_organizations`, `ngo_memberships`, `calves`, and `calf_adoptions`."""
    # 1. ngo_organizations
    op.create_table(
        "ngo_organizations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("registration_no", sa.String(length=100), nullable=True),
        sa.Column("region", sa.String(length=120), nullable=True),
        sa.Column("contact_name", sa.String(length=120), nullable=True),
        sa.Column("contact_phone", sa.String(length=30), nullable=True),
        sa.Column(
            "verification_status",
            sa.String(length=24),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("verified_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_note", sa.Text(), nullable=True),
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
            "verification_status IN ('pending', 'verified', 'suspended', 'rejected')",
            name=op.f("ck_ngo_organizations_verification_status"),
        ),
        sa.CheckConstraint(
            "verification_status <> 'verified' OR (verified_by_user_id IS NOT NULL AND verified_at IS NOT NULL)",
            name=op.f("ck_ngo_organizations_verified_fields_required"),
        ),
        sa.CheckConstraint(
            "verification_status <> 'rejected' OR verification_note IS NOT NULL",
            name=op.f("ck_ngo_organizations_rejected_requires_note"),
        ),
        sa.ForeignKeyConstraint(
            ["verified_by_user_id"],
            ["users.id"],
            name=op.f("fk_ngo_organizations_verified_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ngo_organizations")),
    )
    op.create_index(
        "uq_ngo_organizations_reg_no",
        "ngo_organizations",
        ["registration_no"],
        unique=True,
        postgresql_where=sa.text("registration_no IS NOT NULL"),
    )
    op.create_index(
        "ix_ngo_organizations_status_active",
        "ngo_organizations",
        ["verification_status", "is_active"],
        unique=False,
    )

    # 2. ngo_memberships
    op.create_table(
        "ngo_memberships",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ngo_organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_role", sa.String(length=24), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column("granted_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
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
            "membership_role IN ('ngo_admin', 'ngo_staff')",
            name=op.f("ck_ngo_memberships_membership_role"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'revoked')",
            name=op.f("ck_ngo_memberships_status"),
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
            name=op.f("fk_ngo_memberships_granted_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["ngo_organization_id"],
            ["ngo_organizations.id"],
            name=op.f("fk_ngo_memberships_ngo_organization_id_ngo_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_ngo_memberships_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ngo_memberships")),
        sa.UniqueConstraint(
            "user_id",
            "ngo_organization_id",
            name="uq_ngo_memberships_user_ngo",
        ),
    )
    op.create_index(
        "ix_ngo_memberships_org_status",
        "ngo_memberships",
        ["ngo_organization_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_ngo_memberships_user_status",
        "ngo_memberships",
        ["user_id", "status"],
        unique=False,
    )

    # 3. calves
    op.create_table(
        "calves",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("mother_animal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("calving_event_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("calf_animal_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("sex", sa.String(length=16), nullable=False),
        sa.Column("born_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "registration_status",
            sa.String(length=32),
            server_default=sa.text("'registered'"),
            nullable=False,
        ),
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
            "sex IN ('male', 'female', 'unknown')",
            name=op.f("ck_calves_sex"),
        ),
        sa.CheckConstraint(
            "registration_status IN ('registered', 'listed_for_adoption', 'adopted', 'retained', 'deceased', 'not_verified')",
            name=op.f("ck_calves_registration_status"),
        ),
        sa.CheckConstraint(
            "calf_animal_id IS NULL OR calf_animal_id <> mother_animal_id",
            name=op.f("ck_calves_calf_not_mother"),
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_calves_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["calf_animal_id"],
            ["animals.id"],
            name=op.f("fk_calves_calf_animal_id_animals"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["calving_event_id", "mother_animal_id", "farm_id"],
            [
                "reproductive_events.id",
                "reproductive_events.animal_id",
                "reproductive_events.farm_id",
            ],
            name="fk_calves_calving_mother_farm",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_calves_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_calves_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["mother_animal_id"],
            ["animals.id"],
            name=op.f("fk_calves_mother_animal_id_animals"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calves")),
        sa.UniqueConstraint("id", "farm_id", name="uq_calves_id_farm_id"),
    )
    op.create_index(
        "uq_calves_calf_animal_id",
        "calves",
        ["calf_animal_id"],
        unique=True,
        postgresql_where=sa.text("calf_animal_id IS NOT NULL"),
    )
    op.create_index(
        "uq_calves_calving_event_id",
        "calves",
        ["calving_event_id"],
        unique=True,
        postgresql_where=sa.text("calving_event_id IS NOT NULL"),
    )
    op.create_index(
        "ix_calves_farm_sex_status",
        "calves",
        ["farm_id", "sex", "registration_status"],
        unique=False,
    )
    op.create_index(
        "ix_calves_mother_animal_id",
        "calves",
        ["mother_animal_id"],
        unique=False,
    )

    # 4. calf_adoptions
    op.create_table(
        "calf_adoptions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("calf_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "listing_status",
            sa.String(length=32),
            server_default=sa.text("'listed'"),
            nullable=False,
        ),
        sa.Column("claiming_ngo_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("claiming_ngo_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "listed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("handover_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("transport_notes", sa.Text(), nullable=True),
        sa.Column("handover_file_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "survival_check_status",
            sa.String(length=24),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("survival_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("survival_check_file_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("survival_notes", sa.Text(), nullable=True),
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
            "listing_status IN ('listed', 'claimed', 'handover_completed', 'survival_confirmed', 'withdrawn', 'cancelled')",
            name=op.f("ck_calf_adoptions_listing_status"),
        ),
        sa.CheckConstraint(
            "survival_check_status IN ('pending', 'confirmed_alive', 'not_verified', 'concern_flagged')",
            name=op.f("ck_calf_adoptions_survival_check_status"),
        ),
        sa.CheckConstraint(
            "(claiming_ngo_id IS NULL) = (claiming_ngo_user_id IS NULL)",
            name=op.f("ck_calf_adoptions_claiming_ngo_pair"),
        ),
        sa.CheckConstraint(
            "listing_status NOT IN ('claimed', 'handover_completed', 'survival_confirmed') OR (claiming_ngo_id IS NOT NULL AND claimed_at IS NOT NULL AND claimed_at >= listed_at)",
            name=op.f("ck_calf_adoptions_claimed_fields_required"),
        ),
        sa.CheckConstraint(
            "listing_status NOT IN ('handover_completed', 'survival_confirmed') OR (handover_at IS NOT NULL AND handover_at >= claimed_at)",
            name=op.f("ck_calf_adoptions_handover_fields_required"),
        ),
        sa.CheckConstraint(
            "listing_status <> 'survival_confirmed' OR (survival_check_status = 'confirmed_alive' AND survival_checked_at IS NOT NULL AND survival_checked_at >= handover_at)",
            name=op.f("ck_calf_adoptions_survival_fields_required"),
        ),
        sa.CheckConstraint(
            "version >= 1",
            name=op.f("ck_calf_adoptions_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["calf_id", "farm_id"],
            ["calves.id", "calves.farm_id"],
            name="fk_calf_adoptions_calf_farm",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["claiming_ngo_id"],
            ["ngo_organizations.id"],
            name=op.f("fk_calf_adoptions_claiming_ngo_id_ngo_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["claiming_ngo_user_id", "claiming_ngo_id"],
            ["ngo_memberships.user_id", "ngo_memberships.ngo_organization_id"],
            name="fk_calf_adoptions_claiming_ngo_member",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["claiming_ngo_user_id"],
            ["users.id"],
            name=op.f("fk_calf_adoptions_claiming_ngo_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_calf_adoptions_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["handover_file_id", "farm_id"],
            ["media_files.id", "media_files.farm_id"],
            name="fk_calf_adoptions_handover_file_farm",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["survival_check_file_id", "farm_id"],
            ["media_files.id", "media_files.farm_id"],
            name="fk_calf_adoptions_survival_file_farm",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_calf_adoptions")),
    )
    op.create_index(
        "uq_calf_adoptions_one_active",
        "calf_adoptions",
        ["calf_id"],
        unique=True,
        postgresql_where=sa.text(
            "listing_status IN ('listed', 'claimed', 'handover_completed', 'survival_confirmed')"
        ),
    )
    op.create_index(
        "ix_calf_adoptions_status_listed",
        "calf_adoptions",
        ["listing_status", sa.text("listed_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_calf_adoptions_ngo_status",
        "calf_adoptions",
        ["claiming_ngo_id", "listing_status"],
        unique=False,
    )
    op.create_index(
        "ix_calf_adoptions_farm_id",
        "calf_adoptions",
        ["farm_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop `calf_adoptions`, `calves`, `ngo_memberships`, and `ngo_organizations`."""
    op.drop_index("ix_calf_adoptions_farm_id", table_name="calf_adoptions")
    op.drop_index("ix_calf_adoptions_ngo_status", table_name="calf_adoptions")
    op.drop_index("ix_calf_adoptions_status_listed", table_name="calf_adoptions")
    op.drop_index("uq_calf_adoptions_one_active", table_name="calf_adoptions")
    op.drop_table("calf_adoptions")

    op.drop_index("ix_calves_mother_animal_id", table_name="calves")
    op.drop_index("ix_calves_farm_sex_status", table_name="calves")
    op.drop_index("uq_calves_calving_event_id", table_name="calves")
    op.drop_index("uq_calves_calf_animal_id", table_name="calves")
    op.drop_table("calves")

    op.drop_index("ix_ngo_memberships_user_status", table_name="ngo_memberships")
    op.drop_index("ix_ngo_memberships_org_status", table_name="ngo_memberships")
    op.drop_table("ngo_memberships")

    op.drop_index("ix_ngo_organizations_status_active", table_name="ngo_organizations")
    op.drop_index("uq_ngo_organizations_reg_no", table_name="ngo_organizations")
    op.drop_table("ngo_organizations")
