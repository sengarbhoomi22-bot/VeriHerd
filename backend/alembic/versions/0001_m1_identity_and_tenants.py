"""M1 identity, tenants, scoped memberships, and append-only audit spine.

Revision ID: 0001_m1_identity_and_tenants
Revises: None
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_m1_identity_and_tenants"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the 6 foundational M1/M2 tables in FK-safe topological order."""
    # 1. users (root)
    op.create_table(
        "users",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("auth_subject", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column(
            "platform_role",
            sa.String(length=24),
            server_default=sa.text("'standard'"),
            nullable=False,
        ),
        sa.Column(
            "language_pref",
            sa.String(length=8),
            server_default=sa.text("'en'"),
            nullable=False,
        ),
        sa.Column("practitioner_license_no", sa.String(length=100), nullable=True),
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
            "platform_role IN ('standard', 'platform_admin')",
            name=op.f("ck_users_platform_role"),
        ),
        sa.CheckConstraint(
            "language_pref IN ('en', 'hi', 'mr')",
            name=op.f("ck_users_language_pref"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("auth_subject", name=op.f("uq_users_auth_subject")),
    )
    op.create_index(
        "uq_users_phone_not_null",
        "users",
        ["phone"],
        unique=True,
        postgresql_where=sa.text("phone IS NOT NULL"),
    )
    op.create_index(
        "uq_users_email_lower_not_null",
        "users",
        [sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("email IS NOT NULL"),
    )

    # 2. cooperatives (root)
    op.create_table(
        "cooperatives",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("region", sa.String(length=120), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cooperatives")),
        sa.UniqueConstraint("code", name=op.f("uq_cooperatives_code")),
    )

    # 3. farms
    op.create_table(
        "farms",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("cooperative_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("region", sa.String(length=120), nullable=True),
        sa.Column("address_text", sa.Text(), nullable=True),
        sa.Column(
            "housing_type",
            sa.String(length=24),
            server_default=sa.text("'unknown'"),
            nullable=False,
        ),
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
            "housing_type IN ('tied', 'loose', 'mixed', 'unknown')",
            name=op.f("ck_farms_housing_type"),
        ),
        sa.ForeignKeyConstraint(
            ["cooperative_id"],
            ["cooperatives.id"],
            name=op.f("fk_farms_cooperative_id_cooperatives"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_farms")),
        sa.UniqueConstraint(
            "id",
            "cooperative_id",
            name="uq_farms_id_cooperative_id",
        ),
    )
    op.create_index("ix_farms_cooperative_id", "farms", ["cooperative_id"], unique=False)
    op.create_index("ix_farms_is_active", "farms", ["is_active"], unique=False)

    # 4. farm_memberships
    op.create_table(
        "farm_memberships",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_role", sa.String(length=32), nullable=False),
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
            "membership_role IN ('owner', 'farmer', 'veterinarian', 'inspector', 'viewer')",
            name=op.f("ck_farm_memberships_membership_role"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'invited', 'suspended', 'revoked')",
            name=op.f("ck_farm_memberships_status"),
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_farm_memberships_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
            name=op.f("fk_farm_memberships_granted_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_farm_memberships_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_farm_memberships")),
        sa.UniqueConstraint(
            "user_id",
            "farm_id",
            name="uq_farm_memberships_user_id_farm_id",
        ),
    )
    op.create_index(
        "ix_farm_memberships_farm_role_status",
        "farm_memberships",
        ["farm_id", "membership_role", "status"],
        unique=False,
    )
    op.create_index(
        "ix_farm_memberships_user_status",
        "farm_memberships",
        ["user_id", "status"],
        unique=False,
    )

    # 5. cooperative_memberships
    op.create_table(
        "cooperative_memberships",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cooperative_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_role", sa.String(length=32), nullable=False),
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
            "membership_role IN ('coop_admin', 'coop_analyst', 'coop_viewer')",
            name=op.f("ck_cooperative_memberships_membership_role"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'revoked')",
            name=op.f("ck_cooperative_memberships_status"),
        ),
        sa.ForeignKeyConstraint(
            ["cooperative_id"],
            ["cooperatives.id"],
            name=op.f("fk_cooperative_memberships_cooperative_id_cooperatives"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
            name=op.f("fk_cooperative_memberships_granted_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_cooperative_memberships_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cooperative_memberships")),
        sa.UniqueConstraint(
            "user_id",
            "cooperative_id",
            name="uq_cooperative_memberships_user_coop",
        ),
    )
    op.create_index(
        "ix_coop_memberships_coop_status",
        "cooperative_memberships",
        ["cooperative_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_coop_memberships_user_status",
        "cooperative_memberships",
        ["user_id", "status"],
        unique=False,
    )

    # 6. audit_logs (append-only; no updated_at)
    op.create_table(
        "audit_logs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_role_snapshot", sa.String(length=32), nullable=True),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cooperative_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=128), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("old_value", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("new_value", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("request_id", sa.String(length=128), nullable=True),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["users.id"],
            name=op.f("fk_audit_logs_actor_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["cooperative_id"],
            ["cooperatives.id"],
            name=op.f("fk_audit_logs_cooperative_id_cooperatives"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_audit_logs_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(
        "ix_audit_logs_entity_occurred",
        "audit_logs",
        ["entity_type", "entity_id", sa.text("occurred_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_audit_logs_farm_occurred",
        "audit_logs",
        ["farm_id", sa.text("occurred_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_audit_logs_coop_occurred",
        "audit_logs",
        ["cooperative_id", sa.text("occurred_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_audit_logs_actor_occurred",
        "audit_logs",
        ["actor_user_id", sa.text("occurred_at DESC")],
        unique=False,
    )
    op.create_index("ix_audit_logs_request_id", "audit_logs", ["request_id"], unique=False)


def downgrade() -> None:
    """Drop the 6 foundational M1/M2 tables in reverse FK-safe order."""
    op.drop_index("ix_audit_logs_request_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_actor_occurred", table_name="audit_logs")
    op.drop_index("ix_audit_logs_coop_occurred", table_name="audit_logs")
    op.drop_index("ix_audit_logs_farm_occurred", table_name="audit_logs")
    op.drop_index("ix_audit_logs_entity_occurred", table_name="audit_logs")
    op.drop_table("audit_logs")

    op.drop_index("ix_coop_memberships_user_status", table_name="cooperative_memberships")
    op.drop_index("ix_coop_memberships_coop_status", table_name="cooperative_memberships")
    op.drop_table("cooperative_memberships")

    op.drop_index("ix_farm_memberships_user_status", table_name="farm_memberships")
    op.drop_index("ix_farm_memberships_farm_role_status", table_name="farm_memberships")
    op.drop_table("farm_memberships")

    op.drop_index("ix_farms_is_active", table_name="farms")
    op.drop_index("ix_farms_cooperative_id", table_name="farms")
    op.drop_table("farms")

    op.drop_table("cooperatives")

    op.drop_index("uq_users_email_lower_not_null", table_name="users")
    op.drop_index("uq_users_phone_not_null", table_name="users")
    op.drop_table("users")
