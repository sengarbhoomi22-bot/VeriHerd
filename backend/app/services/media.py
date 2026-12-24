"""Private farm-scoped media metadata and Supabase Storage signed-URL service.

Security invariants:
- `SUPABASE_SERVICE_ROLE_KEY` is used strictly server-side and never returned or logged.
- Signed URLs are short-lived (60-900s) and never persisted in audit logs or DB rows.
- Every operation verifies active farm membership (`404` on non-member) and role (`403` on write).
- Object keys are always server-generated (`farms/{farm_id}/{purpose}/{uuid}`).
"""

from datetime import datetime, timezone
import logging
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.identity import Farm, FarmMembership, User
from app.models.media import MediaFile
from app.repositories import media as media_repo
from app.schemas.recovery import MediaFileCreate, MediaSignedUrlResponse
from app.services.animals import require_active_farm_member
from app.services.audit import record_audit_event
from app.services.exceptions import ConflictError, NotFoundError, ServiceError

logger = logging.getLogger(__name__)

_DEFAULT_METADATA_BUCKET = "veriherd-private-metadata"
_MEDIA_WRITE_ROLES: frozenset[str] = frozenset({"owner", "farmer", "veterinarian"})
DEFAULT_SIGNED_URL_TTL_SECONDS = 300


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


def get_supabase_storage_client(settings: Settings | None = None) -> Any:
    """Build a server-side Supabase Storage client using the service-role key."""
    cfg = settings or get_settings()
    url = cfg.SUPABASE_URL.strip()
    key = cfg.SUPABASE_SERVICE_ROLE_KEY.strip()
    if not url or not key:
        raise ServiceError(
            "Private media storage service is not configured.",
            status_code=503,
        )
    try:
        from supabase import create_client
    except ImportError as exc:
        raise ServiceError(
            "Supabase storage client dependency is unavailable.",
            status_code=503,
        ) from exc
    return create_client(url, key)


def _extract_signed_url(result: Any) -> tuple[str, str | None]:
    if not isinstance(result, dict):
        raise ServiceError("Invalid response from media storage provider.", status_code=502)
    signed_url = (
        result.get("signed_url")
        or result.get("signedUrl")
        or result.get("signedURL")
    )
    if not isinstance(signed_url, str) or not signed_url.strip():
        raise ServiceError("Media storage provider did not return a signed URL.", status_code=502)
    token = result.get("token")
    return signed_url, token if isinstance(token, str) and token else None


def _is_not_found_storage_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "not found" in msg or "404" in msg or "no such" in msg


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
    if media is None or media.status == "deleted":
        raise NotFoundError("Media file not found.")
    try:
        require_active_farm_member(db, actor, media.farm_id)
    except NotFoundError as exc:
        raise NotFoundError("Media file not found.") from exc
    return media


def issue_media_upload_url(
    db: Session,
    *,
    actor: User,
    media_id: uuid.UUID,
    request_id: str,
    storage_client: Any | None = None,
) -> MediaSignedUrlResponse:
    """Issue a short-lived signed PUT URL for an active farm-scoped media record."""
    media = media_repo.get_media_file_by_id(db, media_id)
    if media is None or media.status == "deleted":
        raise NotFoundError("Media file not found.")

    farm, membership = require_active_farm_member(
        db, actor, media.farm_id, allowed_roles=_MEDIA_WRITE_ROLES
    )
    if media.status == "quarantined":
        raise ConflictError("Quarantined media files cannot be uploaded.")

    client = storage_client if storage_client is not None else get_supabase_storage_client()
    try:
        raw = client.storage.from_(media.storage_bucket).create_signed_upload_url(
            media.object_key
        )
    except ServiceError:
        raise
    except Exception as exc:
        logger.warning("Failed to create signed upload URL for media %s.", media.id)
        raise ServiceError(
            "Unable to issue media upload URL from storage provider.",
            status_code=502,
        ) from exc

    signed_url, token = _extract_signed_url(raw)
    try:
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="media_file",
            entity_id=media.id,
            action="issue_upload_url",
            old_value=None,
            new_value={"media_id": str(media.id), "object_key": media.object_key},
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return MediaSignedUrlResponse(
        media_id=media.id,
        storage_bucket=media.storage_bucket,
        object_key=media.object_key,
        http_method="PUT",
        signed_url=signed_url,
        token=token,
        expires_in_seconds=DEFAULT_SIGNED_URL_TTL_SECONDS,
    )


def issue_media_download_url(
    db: Session,
    *,
    actor: User,
    media_id: uuid.UUID,
    expires_in_seconds: int = DEFAULT_SIGNED_URL_TTL_SECONDS,
    request_id: str,
    storage_client: Any | None = None,
) -> MediaSignedUrlResponse:
    """Issue a short-lived signed GET URL for an active farm member."""
    media = media_repo.get_media_file_by_id(db, media_id)
    if media is None or media.status == "deleted":
        raise NotFoundError("Media file not found.")

    farm, membership = require_active_farm_member(db, actor, media.farm_id)
    if media.status == "quarantined":
        raise ConflictError("Quarantined media files cannot be downloaded.")

    client = storage_client if storage_client is not None else get_supabase_storage_client()
    try:
        raw = client.storage.from_(media.storage_bucket).create_signed_url(
            media.object_key, expires_in_seconds
        )
    except ServiceError:
        raise
    except Exception as exc:
        if _is_not_found_storage_error(exc):
            raise NotFoundError("Media object was not found in storage.") from exc
        logger.warning("Failed to create signed download URL for media %s.", media.id)
        raise ServiceError(
            "Unable to issue media download URL from storage provider.",
            status_code=502,
        ) from exc

    signed_url, _ = _extract_signed_url(raw)
    try:
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="media_file",
            entity_id=media.id,
            action="issue_download_url",
            old_value=None,
            new_value={
                "media_id": str(media.id),
                "expires_in_seconds": expires_in_seconds,
            },
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return MediaSignedUrlResponse(
        media_id=media.id,
        storage_bucket=media.storage_bucket,
        object_key=media.object_key,
        http_method="GET",
        signed_url=signed_url,
        token=None,
        expires_in_seconds=expires_in_seconds,
    )


def delete_media_file(
    db: Session,
    *,
    actor: User,
    media_id: uuid.UUID,
    request_id: str,
    storage_client: Any | None = None,
) -> MediaFile:
    """Soft-delete a private media record and remove its object from Supabase Storage."""
    media = media_repo.get_media_file_by_id(db, media_id)
    if media is None or media.status == "deleted":
        raise NotFoundError("Media file not found.")

    farm, membership = require_active_farm_member(
        db, actor, media.farm_id, allowed_roles=_MEDIA_WRITE_ROLES
    )

    client = storage_client if storage_client is not None else get_supabase_storage_client()
    try:
        client.storage.from_(media.storage_bucket).remove([media.object_key])
    except ServiceError:
        raise
    except Exception as exc:
        if not _is_not_found_storage_error(exc):
            logger.warning("Failed to remove storage object for media %s.", media.id)
            raise ServiceError(
                "Unable to delete media object from storage provider.",
                status_code=502,
            ) from exc

    old_snapshot = _media_snapshot(media)
    media.status = "deleted"
    media.updated_at = datetime.now(timezone.utc)
    try:
        record_audit_event(
            db,
            actor_user_id=actor.id,
            actor_role_snapshot=membership.membership_role,
            farm_id=farm.id,
            cooperative_id=farm.cooperative_id,
            entity_type="media_file",
            entity_id=media.id,
            action="delete_media",
            old_value=old_snapshot,
            new_value=_media_snapshot(media),
            request_id=request_id,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(media)
    return media
