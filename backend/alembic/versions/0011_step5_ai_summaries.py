"""Step 5 grounded AI lifetime health summaries table.

Revision ID: 0011_step5_ai_summaries
Revises: 0010_step5_calfcare_and_ngo
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0011_step5_ai_summaries"
down_revision: str | Sequence[str] | None = "0010_step5_calfcare_and_ngo"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `ai_summaries` for deterministic scoped DB retrieval summaries."""
    op.create_table(
        "ai_summaries",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("animal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("farm_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("requested_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("summary_text", sa.Text(), nullable=False),
        sa.Column(
            "retrieval_method",
            sa.String(length=40),
            server_default=sa.text("'scoped_db_retrieval'"),
            nullable=False,
        ),
        sa.Column(
            "retrieval_scope",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "source_event_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "is_insufficient_evidence",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("model_name", sa.String(length=120), nullable=True),
        sa.Column("disclaimer_label", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('completed', 'insufficient_evidence', 'rejected_ungrounded', 'failed')",
            name=op.f("ck_ai_summaries_status"),
        ),
        sa.CheckConstraint(
            "status <> 'insufficient_evidence' OR is_insufficient_evidence = true",
            name=op.f("ck_ai_summaries_insufficient_flag_required"),
        ),
        sa.ForeignKeyConstraint(
            ["animal_id"],
            ["animals.id"],
            name=op.f("fk_ai_summaries_animal_id_animals"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["farm_id"],
            ["farms.id"],
            name=op.f("fk_ai_summaries_farm_id_farms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["users.id"],
            name=op.f("fk_ai_summaries_requested_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_summaries")),
    )
    op.create_index(
        "ix_ai_summaries_animal_created",
        "ai_summaries",
        ["animal_id", sa.text("created_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_ai_summaries_farm_created",
        "ai_summaries",
        ["farm_id", sa.text("created_at DESC")],
        unique=False,
    )


def downgrade() -> None:
    """Drop `ai_summaries` and its indexes cleanly."""
    op.drop_index("ix_ai_summaries_farm_created", table_name="ai_summaries")
    op.drop_index("ix_ai_summaries_animal_created", table_name="ai_summaries")
    op.drop_table("ai_summaries")
