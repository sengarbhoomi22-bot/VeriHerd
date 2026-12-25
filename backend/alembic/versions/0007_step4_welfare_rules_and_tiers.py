"""Step 4 configurable welfare rule versions and immutable farm welfare tiers.

Revision ID: 0007_step4_welfare_rules_and_tiers
Revises: 0006_step3_interventions_and_drugs
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0007_step4_welfare_rules_and_tiers"
down_revision: str | Sequence[str] | None = "0006_step3_interventions_and_drugs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `welfare_rule_versions` and `welfare_tiers`."""
    # 1. welfare_rule_versions
    op.create_table(
        "welfare_rule_versions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("version_code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column(
            "active_principles",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "deferred_principles",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "rule_config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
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
            "status IN ('draft', 'approved', 'retired')",
            name=op.f("ck_welfare_rule_versions_status"),
        ),
        sa.CheckConstraint(
            "status <> 'approved' OR (approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL)",
            name=op.f("ck_welfare_rule_versions_approved_fields_required"),
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_from IS NULL OR effective_to >= effective_from",
            name=op.f("ck_welfare_rule_versions_effective_dates_ordered"),
        ),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name=op.f("fk_welfare_rule_versions_approved_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_welfare_rule_versions")),
        sa.UniqueConstraint(
            "version_code",
            name=op.f("uq_welfare_rule_versions_version_code"),
        ),
    )

    # 2. welfare_tiers
    op.create_table(
        "welfare_tiers",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rule_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("tier", sa.String(length=24), nullable=False),
        sa.Column(
            "principle_scores",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "indicator_inputs",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("confidence_score", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column(
            "confidence_breakdown",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "reasons",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "critical_floor_breached",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "calculated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "calculated_by_user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column("verified_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "period_end >= period_start",
            name=op.f("ck_welfare_tiers_period_ordered"),
        ),
        sa.CheckConstraint(
            "tier IN ('gold', 'silver', 'bronze', 'needs_support', 'not_verified')",
            name=op.f("ck_welfare_tiers_tier"),
        ),
        sa.CheckConstraint(
            "confidence_score IS NULL OR (confidence_score >= 0 AND confidence_score <= 1)",
            name=op.f("ck_welfare_tiers_confidence_score_range"),
        ),
        sa.CheckConstraint(
            "verified_by_user_id IS NULL OR verified_at IS NOT NULL",
            name=op.f("ck_welfare_tiers_verifier_requires_timestamp"),
        ),
        sa.CheckConstraint(
            "critical_floor_breached = false OR tier IN ('bronze', 'needs_support')",
            name=op.f("ck_welfare_tiers_critical_floor_tier"),
        ),
        sa.ForeignKeyConstraint(
            ["calculated_by_user_id"],
            ["users.id"],
            name=op.f("fk_welfare_tiers_calculated_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_welfare_tiers_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["rule_version_id"],
            ["welfare_rule_versions.id"],
            name=op.f("fk_welfare_tiers_rule_version_id_welfare_rule_versions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by_user_id"],
            ["users.id"],
            name=op.f("fk_welfare_tiers_verified_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_welfare_tiers")),
        sa.UniqueConstraint(
            "id",
            "farm_id",
            name="uq_welfare_tiers_id_farm_id",
        ),
        sa.UniqueConstraint(
            "farm_id",
            "period_start",
            "period_end",
            "rule_version_id",
            name="uq_welfare_tiers_farm_period_rule",
        ),
    )
    op.create_index(
        "ix_welfare_tiers_farm_period_end",
        "welfare_tiers",
        ["farm_id", sa.text("period_end DESC")],
        unique=False,
    )
    op.create_index(
        "ix_welfare_tiers_tier_period_end",
        "welfare_tiers",
        ["tier", sa.text("period_end DESC")],
        unique=False,
    )


def downgrade() -> None:
    """Drop `welfare_tiers` and `welfare_rule_versions` in reverse order."""
    op.drop_index("ix_welfare_tiers_tier_period_end", table_name="welfare_tiers")
    op.drop_index("ix_welfare_tiers_farm_period_end", table_name="welfare_tiers")
    op.drop_table("welfare_tiers")
    op.drop_table("welfare_rule_versions")
