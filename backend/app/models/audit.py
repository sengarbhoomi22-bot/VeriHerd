"""Append-only audit log ORM model (Migration 0001).

Audit rows must never be updated or deleted through ordinary API routes.
In production PostgreSQL, revoke UPDATE and DELETE privileges on `audit_logs`
from the FastAPI runtime database role.
"""

from datetime import datetime
from typing import Any, Optional
import uuid

from sqlalchemy import DateTime, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AuditLog(Base):
    """Immutable record of sensitive create/update/verify/approve/export actions."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index(
            "ix_audit_logs_entity_occurred",
            "entity_type",
            "entity_id",
            text("occurred_at DESC"),
        ),
        Index(
            "ix_audit_logs_farm_occurred",
            "farm_id",
            text("occurred_at DESC"),
        ),
        Index(
            "ix_audit_logs_coop_occurred",
            "cooperative_id",
            text("occurred_at DESC"),
        ),
        Index(
            "ix_audit_logs_actor_occurred",
            "actor_user_id",
            text("occurred_at DESC"),
        ),
        Index("ix_audit_logs_request_id", "request_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    actor_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    actor_role_snapshot: Mapped[Optional[str]] = mapped_column(
        String(32),
        nullable=True,
    )
    farm_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=True,
    )
    cooperative_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cooperatives.id", ondelete="RESTRICT"),
        nullable=True,
    )
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    old_value: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    new_value: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    request_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
