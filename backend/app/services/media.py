"""Metadata-only private media registration and lookup service (Decision 3).

No external storage calls, no uploads/downloads, no signed URLs, and no
public URLs are generated in Step 3.
"""

from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.identity import Farm, FarmMembership, User
from app.models.media import MediaFile
from app.repositories import media as media_repo
from app.schemas.recovery import MediaFileCreate
from app.services.animals import require_active_farm_member
from app.services.audit import record_audit_event
from app.services.exceptions import NotFoundError

_DEFAULT_METADATA_BUCKET = "veriherd-private-metadata"


def _media_snapshot(media: MediaFile) -> dict[str, Any]:
    return {
        "id": str(media.id),
        "farm_id": str(media.farm_id),
        "uploaded_by_user_id": str(media.uploaded_by_user_id),
        "storage_bucket": media.storage_bucket,
        "object_key": media.object_key,
        "purpose": media.purpose,
        "mime_type": media.mime_type,
        "size_bytes": media.size_bytes,
        "visibility": media.visibility,
        "status": media.status,
    }


def register_media_metadata(
    db: Session,
    *,
    actor: User,
    farm: Farm,
    actor_membership: FarmMembership,
    payload: MediaFileCreate,
    request_id: str,
) -> MediaFile:
    """Register private farm-scoped media metadata with a server-generated object key."""
    settings = get_settings()
    bucket = settings.SUPABASE_STORAGE_BUCKET.strip() or _DEFAULT_METADATA_BUCKET
    object_key = f"farms/{farm.id}/{payload.purpose}/{uuid.uuid4().hex}"

    media = MediaFile(
        farm_id=farm.id,
        uploaded_by_user_id=actor.id,
        storage_bucket=bucket,
        object_key=object_key,
        purpose=payload.purpose,
        original_filename=payload.original_filename,
        mime_type=payload.mime_type,
        size_bytes=payload.size_bytes,
        sha256_checksum=payload.sha256_checksum,
        visibility="private",
        status="active",
    )
    try:
        db.add(media)
        db.flush()
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=actor_membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="media_file",
            entity_id=media.id,
            action="register_metadata",
            old_value=None,
            new_value=_media_snapshot(media),
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(media)
    return media


def get_media_for_actor(
    db: Session,
    *,
    actor: User,
    media_id: uuid.UUID,
) -> MediaFile:
    """Return private media metadata strictly scoped to active member of `media.farm_id`."""
    media = media_repo.get_media_file_by_id(db, media_id)
    if media is None:
        raise NotFoundError("Media file not found.")
    try:
        require_active_farm_member(db, actor, media.farm_id)
    except NotFoundError as exc:
        raise NotFoundError("Media file not found.") from exc
    return media
