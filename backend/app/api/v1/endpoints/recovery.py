"""Recovery cases, follow-ups, DB-backed reminders, and private media metadata routes."""

from datetime import date
from typing import NoReturn
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.dependencies import (
    FarmAccess,
    get_current_user,
    get_db,
    get_request_id,
    require_farm_membership,
)
from app.models.identity import User
from app.repositories import recovery as recovery_repo
from app.schemas.recovery import (
    FollowupCancelRequest,
    FollowupCompleteRequest,
    FollowupCreate,
    FollowupListResponse,
    FollowupResponse,
    FollowupVerificationRequest,
    MediaFileCreate,
    MediaFileResponse,
    MediaSignedUrlResponse,
    OverdueSyncResponse,
    RecoveryCaseCloseRequest,
    RecoveryCaseCreate,
    RecoveryCaseListResponse,
    RecoveryCaseResponse,
    RecoveryCaseStatus,
    RecoveryCaseUpdate,
    ReminderJobListResponse,
    ReminderJobResponse,
    ReminderStatus,
)
from app.services import idempotency as idempotency_svc
from app.services import media as media_service
from app.services import recovery as recovery_service
from app.services.exceptions import ServiceError

router = APIRouter(tags=["Recovery, Follow-ups & Reminders"])


def _raise_http(exc: ServiceError) -> NoReturn:
    raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


# ---------------------------------------------------------------------------
# Recovery cases
# ---------------------------------------------------------------------------


@router.post(
    "/reproductive-events/{event_id}/recovery-cases",
    response_model=RecoveryCaseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Open a recovery case for a reproductive event",
)
def open_recovery_case(
    event_id: uuid.UUID,
    payload: RecoveryCaseCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> RecoveryCaseResponse:
    """Open a recovery case tied to `event_id` (Decision 2)."""
    try:
        case = recovery_service.open_recovery_case(
            db,
            actor=current_user,
            event_id=event_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return RecoveryCaseResponse.model_validate(case)


@router.get(
    "/farms/{farm_id}/recovery-cases",
    response_model=RecoveryCaseListResponse,
    summary="List recovery cases for a farm",
)
def list_farm_recovery_cases(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    case_status: RecoveryCaseStatus | None = Query(default=None, alias="status"),
    due_date: date | None = Query(default=None),
    animal_id: uuid.UUID | None = Query(default=None),
    access: FarmAccess = Depends(require_farm_membership()),
    db: Session = Depends(get_db),
) -> RecoveryCaseListResponse:
    """Return paginated recovery cases strictly scoped to `farm_id`."""
    items, total = recovery_repo.list_farm_recovery_cases(
        db,
        access.farm.id,
        limit=limit,
        offset=offset,
        status=case_status,
        due_date=due_date,
        animal_id=animal_id,
    )
    return RecoveryCaseListResponse(
        items=[RecoveryCaseResponse.model_validate(c) for c in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/recovery-cases/{case_id}",
    response_model=RecoveryCaseResponse,
    summary="Retrieve a recovery case",
)
def get_recovery_case(
    case_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RecoveryCaseResponse:
    """Return a recovery case scoped strictly to `case.farm_id` (Option A)."""
    try:
        case, _, _ = recovery_service.get_recovery_case_for_actor(
            db, actor=current_user, case_id=case_id
        )
    except ServiceError as exc:
        _raise_http(exc)
    return RecoveryCaseResponse.model_validate(case)


@router.patch(
    "/recovery-cases/{case_id}",
    response_model=RecoveryCaseResponse,
    summary="Update routine recovery case metadata",
)
def update_recovery_case(
    case_id: uuid.UUID,
    payload: RecoveryCaseUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> RecoveryCaseResponse:
    """Update due date, assigned vet, or non-completed status."""
    try:
        case = recovery_service.update_recovery_case(
            db,
            actor=current_user,
            case_id=case_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return RecoveryCaseResponse.model_validate(case)


@router.post(
    "/recovery-cases/{case_id}/close",
    response_model=RecoveryCaseResponse,
    summary="Close a recovery case (vet only)",
)
def close_recovery_case(
    case_id: uuid.UUID,
    payload: RecoveryCaseCloseRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> RecoveryCaseResponse:
    """Close a recovery case as active farm `veterinarian` only."""
    try:
        case = recovery_service.close_recovery_case(
            db,
            actor=current_user,
            case_id=case_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return RecoveryCaseResponse.model_validate(case)


# ---------------------------------------------------------------------------
# Follow-ups (includes explicit 'cancelled' transition per Decision 1)
# ---------------------------------------------------------------------------


@router.post(
    "/recovery-cases/{case_id}/followups",
    response_model=FollowupResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Schedule a follow-up for a recovery case",
)
def schedule_followup(
    case_id: uuid.UUID,
    payload: FollowupCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> FollowupResponse | JSONResponse:
    """Schedule a follow-up check (and optional DB-backed reminder)."""
    try:
        idem_request = (
            idempotency_svc.build_idempotency_request(
                key=idempotency_key,
                method=request.method,
                path=request.url.path,
                query_items=request.query_params.multi_items(),
                payload=payload,
                endpoint_scope=(
                    "POST /api/v1/recovery-cases/{case_id}/followups"
                ),
            )
            if idempotency_key is not None
            else None
        )
        followup = recovery_service.schedule_followup(
            db,
            actor=current_user,
            case_id=case_id,
            payload=payload,
            request_id=request_id,
            idempotency=idem_request,
        )
    except idempotency_svc.IdempotentReplay as replay:
        return JSONResponse(status_code=replay.status_code, content=replay.body)
    except ServiceError as exc:
        _raise_http(exc)
    return FollowupResponse.model_validate(followup)


@router.get(
    "/recovery-cases/{case_id}/followups",
    response_model=FollowupListResponse,
    summary="List follow-ups for a recovery case",
)
def list_followups(
    case_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowupListResponse:
    """List follow-ups strictly scoped to an accessible recovery case."""
    try:
        case, _, _ = recovery_service.get_recovery_case_for_actor(
            db, actor=current_user, case_id=case_id
        )
    except ServiceError as exc:
        _raise_http(exc)
    items, total = recovery_repo.list_followups_for_case_and_farm(
        db, case.id, case.farm_id, limit=limit, offset=offset
    )
    return FollowupListResponse(
        items=[FollowupResponse.model_validate(f) for f in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/followups/{followup_id}/complete",
    response_model=FollowupResponse,
    summary="Complete a follow-up observation",
)
def complete_followup(
    followup_id: uuid.UUID,
    payload: FollowupCompleteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> FollowupResponse:
    """Mark a follow-up completed (never automatically closes the recovery case)."""
    try:
        followup = recovery_service.complete_followup(
            db,
            actor=current_user,
            followup_id=followup_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return FollowupResponse.model_validate(followup)


@router.post(
    "/followups/{followup_id}/cancel",
    response_model=FollowupResponse,
    summary="Cancel a scheduled or overdue follow-up",
)
def cancel_followup(
    followup_id: uuid.UUID,
    payload: FollowupCancelRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> FollowupResponse:
    """Explicit auditable cancellation (Decision 1; not completion or verification)."""
    try:
        followup = recovery_service.cancel_followup(
            db,
            actor=current_user,
            followup_id=followup_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return FollowupResponse.model_validate(followup)


@router.patch(
    "/followups/{followup_id}/verification",
    response_model=FollowupResponse,
    summary="Verify a completed follow-up (vet only)",
)
def verify_followup(
    followup_id: uuid.UUID,
    payload: FollowupVerificationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> FollowupResponse:
    """Verify a completed follow-up as active farm `veterinarian` only."""
    try:
        followup = recovery_service.verify_followup(
            db,
            actor=current_user,
            followup_id=followup_id,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return FollowupResponse.model_validate(followup)


# ---------------------------------------------------------------------------
# Reminders (DB-backed per Decision 5)
# ---------------------------------------------------------------------------


@router.get(
    "/farms/{farm_id}/reminders",
    response_model=ReminderJobListResponse,
    summary="List reminder jobs for a farm",
)
def list_farm_reminders(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    reminder_status: ReminderStatus | None = Query(default=None, alias="status"),
    access: FarmAccess = Depends(require_farm_membership()),
    db: Session = Depends(get_db),
) -> ReminderJobListResponse:
    """List DB-backed reminder records for an authorized farm."""
    items, total = recovery_repo.list_farm_reminders(
        db,
        access.farm.id,
        limit=limit,
        offset=offset,
        status=reminder_status,
    )
    return ReminderJobListResponse(
        items=[ReminderJobResponse.model_validate(r) for r in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/farms/{farm_id}/reminders/sync-overdue",
    response_model=OverdueSyncResponse,
    summary="Idempotently detect overdue follow-ups and queue reminders",
)
def sync_overdue_reminders(
    access: FarmAccess = Depends(
        require_farm_membership(allowed_roles={"owner", "farmer", "veterinarian"})
    ),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> OverdueSyncResponse:
    """Detect overdue planned follow-ups/cases without declaring clinical recovery."""
    try:
        return recovery_service.sync_overdue_for_farm(
            db,
            actor=access.user,
            farm=access.farm,
            actor_membership=access.membership,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)


@router.post(
    "/reminders/{reminder_id}/acknowledge",
    response_model=ReminderJobResponse,
    summary="Acknowledge a reminder job",
)
def acknowledge_reminder(
    reminder_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> ReminderJobResponse:
    """Acknowledge a reminder (never marks a follow-up completed)."""
    try:
        reminder = recovery_service.acknowledge_reminder(
            db,
            actor=current_user,
            reminder_id=reminder_id,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return ReminderJobResponse.model_validate(reminder)


# ---------------------------------------------------------------------------
# Private media metadata (metadata-only per Decision 3)
# ---------------------------------------------------------------------------


@router.post(
    "/farms/{farm_id}/media",
    response_model=MediaFileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register private media metadata (no upload/signed URL)",
)
def register_media_metadata(
    payload: MediaFileCreate,
    access: FarmAccess = Depends(
        require_farm_membership(allowed_roles={"owner", "farmer", "veterinarian"})
    ),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> MediaFileResponse:
    """Register validated private media metadata with a server-generated object key."""
    try:
        media = media_service.register_media_metadata(
            db,
            actor=access.user,
            farm=access.farm,
            actor_membership=access.membership,
            payload=payload,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return MediaFileResponse.model_validate(media)


@router.get(
    "/media/{media_id}",
    response_model=MediaFileResponse,
    summary="Retrieve private media metadata",
)
def get_media_metadata(
    media_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MediaFileResponse:
    """Return private media metadata strictly scoped to active member of `media.farm_id`."""
    try:
        media = media_service.get_media_for_actor(
            db, actor=current_user, media_id=media_id
        )
    except ServiceError as exc:
        _raise_http(exc)
    return MediaFileResponse.model_validate(media)


@router.post(
    "/media/{media_id}/upload-url",
    response_model=MediaSignedUrlResponse,
    summary="Issue a short-lived signed upload URL for private media",
)
def create_media_upload_url(
    media_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> MediaSignedUrlResponse:
    """Issue a server-signed Supabase Storage PUT URL for farm write roles."""
    try:
        return media_service.issue_media_upload_url(
            db,
            actor=current_user,
            media_id=media_id,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)


@router.get(
    "/media/{media_id}/download-url",
    response_model=MediaSignedUrlResponse,
    summary="Issue a short-lived signed download URL for private media",
)
def get_media_download_url(
    media_id: uuid.UUID,
    expires_in: int = Query(default=300, ge=60, le=900),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> MediaSignedUrlResponse:
    """Issue a short-lived signed GET URL strictly for active farm members."""
    try:
        return media_service.issue_media_download_url(
            db,
            actor=current_user,
            media_id=media_id,
            expires_in_seconds=expires_in,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)


@router.delete(
    "/media/{media_id}",
    response_model=MediaFileResponse,
    summary="Soft-delete private media and remove its storage object",
)
def delete_media(
    media_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    request_id: str = Depends(get_request_id),
) -> MediaFileResponse:
    """Remove private media object from Supabase Storage and mark record deleted."""
    try:
        media = media_service.delete_media_file(
            db,
            actor=current_user,
            media_id=media_id,
            request_id=request_id,
        )
    except ServiceError as exc:
        _raise_http(exc)
    return MediaFileResponse.model_validate(media)
