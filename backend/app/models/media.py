"""Private media metadata ORM model (Step 3 / Migration 0004).

Metadata-only scope (Approved Decision 3):
- Stores validated file descriptors and server-generated `object_key` paths.
- Visibility is strictly `'private'` (no public URLs, no uploads, no signed URLs).
- Composite unique target `(id, farm_id)` prevents cross-farm evidence links.
"""

from datetime import datetime
from typing import Optional
import uuid

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class MediaFile(Base):
    """Farm-scoped private media metadata record."""

    __tablename__ = "media_files"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('prescription', 'followup_evidence', 'field_check_evidence', 'calf_handover_photo', 'calf_survival_photo', 'passport_pdf')",
            name="purpose",
        ),
        CheckConstraint(
            "size_bytes > 0",
            name="size_bytes_positive",
        ),
        CheckConstraint(
            "visibility = 'private'",
            name="visibility_private",
        ),
        CheckConstraint(
            "status IN ('active', 'quarantined', 'deleted')",
            name="status",
        ),
        UniqueConstraint(
            "id",
            "farm_id",
            name="uq_media_files_id_farm_id",
        ),
        Index("ix_media_files_farm_purpose", "farm_id", "purpose"),
        Index("ix_media_files_farm_status", "farm_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="RESTRICT"),
        nullable=False,
    )
    uploaded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    storage_bucket: Mapped[str] = mapped_column(String(120), nullable=False)
    object_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    purpose: Mapped[str] = mapped_column(String(40), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_checksum: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    visibility: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        server_default=text("'private'"),
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'active'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=text("now()"),
        onupdate=func.now(),
    )
