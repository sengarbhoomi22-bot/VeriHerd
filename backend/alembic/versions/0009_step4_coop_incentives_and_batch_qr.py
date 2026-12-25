"""Step 4 cooperative bonus incentives and aggregate milk batch QR traceability.

Revision ID: 0009_step4_coop_incentives_and_batch_qr
Revises: 0008_step4_passports_and_inspector
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0009_step4_coop_incentives_and_batch_qr"
down_revision: str | Sequence[str] | None = "0008_step4_passports_and_inspector"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create bonus run, bonus line, milk batch, and batch share tables."""
    # 1. cooperative_bonus_runs (maker-checker CHECK enforced)
    op.create_table(
        "cooperative_bonus_runs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("cooperative_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("rule_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "bonus_rule_config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("run_number", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=24),
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column(
            "currency",
            sa.String(length=3),
            server_default=sa.text("'INR'"),
            nullable=False,
        ),
        sa.Column(
            "total_amount",
            sa.Numeric(precision=14, scale=2),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "calculated_by_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "calculated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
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
            "period_end >= period_start",
            name=op.f("ck_cooperative_bonus_runs_period_ordered"),
        ),
        sa.CheckConstraint(
            "run_number >= 1",
            name=op.f("ck_cooperative_bonus_runs_run_number_positive"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'calculated', 'pending_approval', 'approved', 'rejected', 'paid')",
            name=op.f("ck_cooperative_bonus_runs_status"),
        ),
        sa.CheckConstraint(
            "total_amount >= 0",
            name=op.f("ck_cooperative_bonus_runs_total_amount_non_negative"),
        ),
        sa.CheckConstraint(
            "status NOT IN ('approved', 'paid') OR (approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL)",
            name=op.f("ck_cooperative_bonus_runs_approved_fields_required"),
        ),
        sa.CheckConstraint(
            "approved_by_user_id IS NULL OR approved_by_user_id <> calculated_by_user_id",
            name=op.f("ck_cooperative_bonus_runs_maker_checker_distinct"),
        ),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name=op.f("fk_cooperative_bonus_runs_approved_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["calculated_by_user_id"],
            ["users.id"],
            name=op.f("fk_cooperative_bonus_runs_calculated_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["cooperative_id"],
            ["cooperatives.id"],
            name=op.f("fk_cooperative_bonus_runs_cooperative_id_cooperatives"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["rule_version_id"],
            ["welfare_rule_versions.id"],
            name=op.f("fk_cooperative_bonus_runs_rule_version_id_welfare_rule_versions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cooperative_bonus_runs")),
        sa.UniqueConstraint(
            "id",
            "cooperative_id",
            name="uq_cooperative_bonus_runs_id_coop",
        ),
        sa.UniqueConstraint(
            "cooperative_id",
            "period_start",
            "period_end",
            "run_number",
            name="uq_cooperative_bonus_runs_period_num",
        ),
    )

    # 2. farm_bonus_lines
    op.create_table(
        "farm_bonus_lines",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("bonus_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cooperative_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("welfare_tier_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("litres", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("eligible_tier", sa.String(length=24), nullable=False),
        sa.Column("rate_per_litre", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("verification_state", sa.String(length=24), nullable=False),
        sa.Column(
            "calculation_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "litres >= 0",
            name=op.f("ck_farm_bonus_lines_litres_non_negative"),
        ),
        sa.CheckConstraint(
            "eligible_tier IN ('gold', 'silver', 'bronze', 'needs_support', 'not_verified')",
            name=op.f("ck_farm_bonus_lines_eligible_tier"),
        ),
        sa.CheckConstraint(
            "rate_per_litre >= 0",
            name=op.f("ck_farm_bonus_lines_rate_non_negative"),
        ),
        sa.CheckConstraint(
            "amount >= 0",
            name=op.f("ck_farm_bonus_lines_amount_non_negative"),
        ),
        sa.CheckConstraint(
            "verification_state IN ('verified', 'not_verified', 'ineligible', 'adjusted')",
            name=op.f("ck_farm_bonus_lines_verification_state"),
        ),
        sa.ForeignKeyConstraint(
            ["bonus_run_id", "cooperative_id"],
            [
                "cooperative_bonus_runs.id",
                "cooperative_bonus_runs.cooperative_id",
            ],
            name="fk_farm_bonus_lines_run_coop",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["cooperative_id"],
            ["cooperatives.id"],
            name=op.f("fk_farm_bonus_lines_cooperative_id_cooperatives"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id", "cooperative_id"],
            ["farms.id", "farms.cooperative_id"],
            name="fk_farm_bonus_lines_farm_coop",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_farm_bonus_lines_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["welfare_tier_id", "farm_id"],
            ["welfare_tiers.id", "welfare_tiers.farm_id"],
            name="fk_farm_bonus_lines_tier_farm",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_farm_bonus_lines")),
        sa.UniqueConstraint(
            "bonus_run_id",
            "farm_id",
            name="uq_farm_bonus_lines_run_farm",
        ),
    )
    op.create_index(
        "ix_farm_bonus_lines_farm_created",
        "farm_bonus_lines",
        ["farm_id", sa.text("created_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_farm_bonus_lines_coop_run",
        "farm_bonus_lines",
        ["cooperative_id", "bonus_run_id"],
        unique=False,
    )

    # 3. milk_batches
    op.create_table(
        "milk_batches",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("cooperative_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_code", sa.String(length=80), nullable=False),
        sa.Column("public_qr_code", sa.String(length=128), nullable=False),
        sa.Column("collection_period_start", sa.Date(), nullable=False),
        sa.Column("collection_period_end", sa.Date(), nullable=False),
        sa.Column("total_volume", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column(
            "volume_unit",
            sa.String(length=16),
            server_default=sa.text("'litres'"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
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
            "collection_period_end >= collection_period_start",
            name=op.f("ck_milk_batches_period_ordered"),
        ),
        sa.CheckConstraint(
            "total_volume > 0",
            name=op.f("ck_milk_batches_total_volume_positive"),
        ),
        sa.CheckConstraint(
            "volume_unit IN ('litres', 'kg')",
            name=op.f("ck_milk_batches_volume_unit"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'withdrawn')",
            name=op.f("ck_milk_batches_status"),
        ),
        sa.CheckConstraint(
            "status <> 'published' OR (published_at IS NOT NULL AND published_by_user_id IS NOT NULL)",
            name=op.f("ck_milk_batches_published_fields_required"),
        ),
        sa.ForeignKeyConstraint(
            ["cooperative_id"],
            ["cooperatives.id"],
            name=op.f("fk_milk_batches_cooperative_id_cooperatives"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["published_by_user_id"],
            ["users.id"],
            name=op.f("fk_milk_batches_published_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_milk_batches")),
        sa.UniqueConstraint(
            "public_qr_code",
            name=op.f("uq_milk_batches_public_qr_code"),
        ),
        sa.UniqueConstraint(
            "id",
            "cooperative_id",
            name="uq_milk_batches_id_coop",
        ),
        sa.UniqueConstraint(
            "cooperative_id",
            "batch_code",
            name="uq_milk_batches_coop_code",
        ),
    )

    # 4. batch_farm_shares
    op.create_table(
        "batch_farm_shares",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cooperative_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("welfare_tier_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("tier_at_collection", sa.String(length=24), nullable=False),
        sa.Column("share_value", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("share_unit", sa.String(length=16), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "tier_at_collection IN ('gold', 'silver', 'bronze', 'needs_support', 'not_verified')",
            name=op.f("ck_batch_farm_shares_tier_at_collection"),
        ),
        sa.CheckConstraint(
            "share_value >= 0",
            name=op.f("ck_batch_farm_shares_share_value_non_negative"),
        ),
        sa.CheckConstraint(
            "share_unit IN ('litres', 'kg', 'percent')",
            name=op.f("ck_batch_farm_shares_share_unit"),
        ),
        sa.ForeignKeyConstraint(
            ["batch_id", "cooperative_id"],
            ["milk_batches.id", "milk_batches.cooperative_id"],
            name="fk_batch_farm_shares_batch_coop",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["cooperative_id"],
            ["cooperatives.id"],
            name=op.f("fk_batch_farm_shares_cooperative_id_cooperatives"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id", "cooperative_id"],
            ["farms.id", "farms.cooperative_id"],
            name="fk_batch_farm_shares_farm_coop",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_batch_farm_shares_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["welfare_tier_id", "farm_id"],
            ["welfare_tiers.id", "welfare_tiers.farm_id"],
            name="fk_batch_farm_shares_tier_farm",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_batch_farm_shares")),
        sa.UniqueConstraint(
            "batch_id",
            "farm_id",
            name="uq_batch_farm_shares_batch_farm",
        ),
    )


def downgrade() -> None:
    """Drop traceability and bonus tables in reverse FK order."""
    op.drop_table("batch_farm_shares")
    op.drop_table("milk_batches")
    op.drop_index("ix_farm_bonus_lines_coop_run", table_name="farm_bonus_lines")
    op.drop_index("ix_farm_bonus_lines_farm_created", table_name="farm_bonus_lines")
    op.drop_table("farm_bonus_lines")
    op.drop_table("cooperative_bonus_runs")
