"""Grounded AI lifetime health summary ORM model (Step 5 / Migration 0011).

Approved Decision 1:
- Uses deterministic, Option-A-scoped database retrieval only.
- Zero external LLM providers, API keys, paid services, or AI SDKs.
- `source_event_ids` stores exact cited Event IDs.
- `disclaimer_label` explicitly marks outputs as record summaries, not veterinary advice.
"""

from datetime import datetime
from typing import Any, Optional
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AiSummary(Base):
    """Persisted grounded summary retrieved strictly from saved farm-scoped records."""

    __tablename__ = "ai_summaries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('completed', 'insufficient_evidence', 'rejected_ungrounded', 'failed')",
            name="status",
        ),
        CheckConstraint(
            "status <> 'insufficient_evidence' OR is_insufficient_evidence = true",
            name="insufficient_flag_required",
        ),
        Index("ix_ai_summaries_animal_created", "animal_id", text("created_at DESC")),
        Index("ix_ai_summaries_farm_created", "farm_id", text("created_at DESC")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    animal_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("animals.id", ondelete="RESTRICT"),
        nullable=False,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    retrieval_method: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        server_default=text("'scoped_db_retrieval'"),
    )
    retrieval_scope: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    source_event_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    is_insufficient_evidence: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    model_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    disclaimer_label: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
