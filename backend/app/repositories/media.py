"""Repository helpers for `media_files` metadata records."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.media import MediaFile


def get_media_file_by_id(db: Session, media_id: uuid.UUID) -> MediaFile | None:
    """Return a media metadata record by UUID, or None."""
    return db.execute(
        select(MediaFile).where(MediaFile.id == media_id)
    ).scalar_one_or_none()


def get_active_media_file_for_farm(
    db: Session,
    media_id: uuid.UUID,
    farm_id: uuid.UUID,
) -> MediaFile | None:
    """Return an active private media metadata record bound to `farm_id`, or None."""
    return db.execute(
        select(MediaFile).where(
            MediaFile.id == media_id,
            MediaFile.farm_id == farm_id,
            MediaFile.status == "active",
        )
    ).scalar_one_or_none()
