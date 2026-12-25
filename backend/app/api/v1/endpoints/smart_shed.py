"""Smart Shed Phase 2 API endpoints for recorded-video animal detection and tracking.

Mounted under `/api/v1/smart-shed` following the repository's versioned API
convention. Uses prototype local filesystem storage and FastAPI `BackgroundTasks`
with serialized tracker execution (no Redis/Celery or DB schema changes).
"""

from __future__ import annotations

from collections.abc import Collection
from functools import lru_cache
import uuid

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.dependencies import (
    get_current_user,
    get_db,
    is_demo_user,
    is_farm_in_demo_scope,
)
from app.models.identity import User
from app.repositories import identity as identity_repo
from app.schemas.smart_shed import (
    AnimalBehaviorTimeline,
    ProcessVideoRequest,
    SmartShedBehaviorsResponse,
    SmartShedDetectionsResponse,
    SmartShedJobResponse,
    SmartShedVideoMetadata,
    VideoBehaviorAnalytics,
)
from app.schemas.smart_shed_welfare import (
    AnimalWelfareAssessment,
    JobWelfareAssessmentResponse,
    WelfareAnalyticsResponse,
)
from app.services.animals import require_active_farm_member
from app.services.exceptions import ServiceError
from app.services.smart_shed import (
    CorruptedVideoError,
    InvalidJobIdError,
    InvalidVideoIdError,
    InvalidVideoMetadataError,
    InvalidZoneConfigError,
    JobNotFoundError,
    LocalVideoStorage,
    OutputNotReadyError,
    SmartShedJobManager,
    StorageError,
    TrackNotFoundError,
    UltralyticsYoloByteTrackEngine,
    UnsupportedVideoFormatError,
    UploadTooLargeError,
    VideoDurationExceededError,
    VideoNotFoundError,
    ingest_uploaded_video,
)

router = APIRouter(prefix="/smart-shed", tags=["Smart Shed"])


@lru_cache
def _default_job_manager() -> SmartShedJobManager:
    """Create and cache a singleton job manager + lazy YOLO/ByteTrack engine."""
    settings = get_settings()
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)
    engine = UltralyticsYoloByteTrackEngine(
        weights_path=settings.SMART_SHED_MODEL_WEIGHTS,
        confidence_threshold=settings.SMART_SHED_CONFIDENCE_THRESHOLD,
        iou_threshold=settings.SMART_SHED_IOU_THRESHOLD,
        image_size=settings.SMART_SHED_IMAGE_SIZE,
        device=settings.SMART_SHED_DEVICE,
        target_classes=settings.SMART_SHED_TARGET_CLASSES,
        tracker_config=settings.SMART_SHED_TRACKER_CONFIG,
    )
    manager = SmartShedJobManager(storage=storage, engine=engine, settings=settings)
    manager.recover_interrupted_jobs()
    return manager


def get_job_manager() -> SmartShedJobManager:
    """FastAPI dependency returning the Smart Shed job manager (overrideable in tests)."""
    return _default_job_manager()


_SMART_SHED_WRITE_ROLES: frozenset[str] = frozenset({"owner", "farmer", "veterinarian"})


def _require_enabled(settings: Settings) -> None:
    """Reject processing requests cleanly when SMART_SHED_ENABLED is false."""
    if not settings.SMART_SHED_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Smart Shed video pipeline is disabled. Set SMART_SHED_ENABLED=true "
                "in backend/.env to enable uploads and processing."
            ),
        )


def _require_smart_shed_farm_access(
    db: Session,
    actor: User,
    farm_id: uuid.UUID,
    *,
    allowed_roles: Collection[str] | None = None,
) -> None:
    """Enforce active farm membership and optional role, matching Phase 1 404/403."""
    try:
        require_active_farm_member(db, actor, farm_id, allowed_roles=allowed_roles)
    except ServiceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc


def _require_resource_farm_access(
    db: Session,
    actor: User,
    farm_id: uuid.UUID | None,
    *,
    allowed_roles: Collection[str] | None = None,
    resource_label: str = "Resource",
) -> uuid.UUID:
    """Require that a Smart Shed artifact is bound to a farm the actor can access."""
    if farm_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{resource_label} not found.",
        )
    _require_smart_shed_farm_access(db, actor, farm_id, allowed_roles=allowed_roles)
    return farm_id


@router.post(
    "/videos/upload",
    response_model=SmartShedVideoMetadata,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and validate a recorded shed video",
)
def upload_video(
    farm_id: uuid.UUID = Query(..., description="Owning farm UUID for tenant-scoped video upload."),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: SmartShedJobManager = Depends(get_job_manager),
) -> SmartShedVideoMetadata:
    """Validate extension, stream-save, inspect via OpenCV, and persist farm-scoped metadata."""
    try:
        _require_smart_shed_farm_access(
            db,
            current_user,
            farm_id,
            allowed_roles=_SMART_SHED_WRITE_ROLES,
        )
        _require_enabled(manager.settings)
        return ingest_uploaded_video(
            file.file,
            original_filename=file.filename,
            farm_id=farm_id,
            storage=manager.storage,
            settings=manager.settings,
        )
    except UnsupportedVideoFormatError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=str(exc),
        ) from exc
    except UploadTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except (VideoDurationExceededError, CorruptedVideoError, InvalidVideoMetadataError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to store uploaded video safely.",
        ) from exc
    finally:
        file.file.close()


@router.get(
    "/videos/{video_id}",
    response_model=SmartShedVideoMetadata,
    summary="Retrieve validated metadata for an uploaded video",
)
def get_video_metadata(
    video_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: SmartShedJobManager = Depends(get_job_manager),
) -> SmartShedVideoMetadata:
    """Return metadata for a previously uploaded farm-scoped video (no absolute paths)."""
    try:
        metadata = manager.get_video_metadata(video_id)
    except InvalidVideoIdError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except VideoNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to read video metadata.",
        ) from exc

    _require_resource_farm_access(db, current_user, metadata.farm_id, resource_label="Video")
    return metadata


@router.post(
    "/videos/{video_id}/process",
    response_model=SmartShedJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue animal detection and tracking for an uploaded video",
)
def start_video_processing(
    video_id: str,
    background_tasks: BackgroundTasks,
    options: ProcessVideoRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: SmartShedJobManager = Depends(get_job_manager),
) -> SmartShedJobResponse:
    """Create a pending farm-scoped job and execute YOLO + ByteTrack in a background thread."""
    try:
        metadata = manager.get_video_metadata(video_id)
    except InvalidVideoIdError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except VideoNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to read video metadata.",
        ) from exc

    farm_id = _require_resource_farm_access(
        db,
        current_user,
        metadata.farm_id,
        allowed_roles=_SMART_SHED_WRITE_ROLES,
        resource_label="Video",
    )
    _require_enabled(manager.settings)
    try:
        job = manager.create_job(video_id, farm_id=farm_id)
    except InvalidVideoIdError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except VideoNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to initialize processing job.",
        ) from exc

    background_tasks.add_task(manager.run_job, job.job_id, options)
    return job


@router.get(
    "/jobs/{job_id}",
    response_model=SmartShedJobResponse,
    summary="Retrieve processing job status and summary",
)
def get_job_status(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: SmartShedJobManager = Depends(get_job_manager),
) -> SmartShedJobResponse:
    """Return job lifecycle state (`pending`, `processing`, `completed`, `failed`) and summary."""
    try:
        job = manager.get_job(job_id)
    except InvalidJobIdError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load job status.",
        ) from exc

    _require_resource_farm_access(db, current_user, job.farm_id, resource_label="Processing job")
    return job


@router.get(
    "/jobs/{job_id}/detections",
    response_model=SmartShedDetectionsResponse,
    summary="Retrieve paginated per-frame detections and temporary tracking IDs",
)
def get_job_detections(
    job_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: SmartShedJobManager = Depends(get_job_manager),
) -> SmartShedDetectionsResponse:
    """Return structured per-frame detections for a completed farm-scoped job."""
    try:
        job = manager.get_job(job_id)
        _require_resource_farm_access(db, current_user, job.farm_id, resource_label="Processing job")
        return manager.get_detections(job_id, offset=offset, limit=limit)
    except InvalidJobIdError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except OutputNotReadyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load detections.",
        ) from exc


@router.get(
    "/jobs/{job_id}/output",
    summary="Download or stream the annotated MP4 output video",
)
def get_job_output_video(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: SmartShedJobManager = Depends(get_job_manager),
) -> FileResponse:
    """Return the annotated MP4 once the farm-scoped processing job completes."""
    try:
        job = manager.get_job(job_id)
        _require_resource_farm_access(db, current_user, job.farm_id, resource_label="Processing job")
        output_path = manager.get_output_video_path(job_id)
    except InvalidJobIdError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except OutputNotReadyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load job output.",
        ) from exc

    return FileResponse(
        path=str(output_path),
        media_type="video/mp4",
        filename=f"vatasara-smart-shed-{job_id}.mp4",
    )


@router.get(
    "/jobs/{job_id}/behaviors",
    response_model=SmartShedBehaviorsResponse,
    summary="Retrieve paginated behaviour observations for a completed job",
)
def get_job_behaviors(
    job_id: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    track_id: int | None = Query(default=None, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: SmartShedJobManager = Depends(get_job_manager),
) -> SmartShedBehaviorsResponse:
    """Return structured per-observation behaviour labels, confidence, and evidence."""
    try:
        job = manager.get_job(job_id)
        _require_resource_farm_access(db, current_user, job.farm_id, resource_label="Processing job")
        return manager.get_behaviors(job_id, offset=offset, limit=limit, track_id=track_id)
    except InvalidJobIdError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except OutputNotReadyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load behaviour observations.",
        ) from exc


@router.get(
    "/jobs/{job_id}/animals/{track_id}/timeline",
    response_model=AnimalBehaviorTimeline,
    summary="Retrieve behaviour timeline for one temporary tracking ID",
)
def get_animal_behavior_timeline(
    job_id: str,
    track_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: SmartShedJobManager = Depends(get_job_manager),
) -> AnimalBehaviorTimeline:
    """Return ordered behaviour segments, transitions, and duration breakdown for one track."""
    try:
        job = manager.get_job(job_id)
        _require_resource_farm_access(db, current_user, job.farm_id, resource_label="Processing job")
        return manager.get_animal_timeline(job_id, track_id)
    except InvalidJobIdError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (JobNotFoundError, TrackNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except OutputNotReadyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load animal behaviour timeline.",
        ) from exc


@router.get(
    "/jobs/{job_id}/analytics",
    response_model=VideoBehaviorAnalytics,
    summary="Retrieve video-level behaviour analytics summary",
)
def get_job_behavior_analytics(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: SmartShedJobManager = Depends(get_job_manager),
) -> VideoBehaviorAnalytics:
    """Return aggregate behaviour distributions, animal-time, and transition counts."""
    try:
        job = manager.get_job(job_id)
        _require_resource_farm_access(db, current_user, job.farm_id, resource_label="Processing job")
        return manager.get_analytics(job_id)
    except InvalidJobIdError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except OutputNotReadyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except (InvalidZoneConfigError, StorageError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load behaviour analytics.",
        ) from exc


def _validate_window_bounds(
    window_start: float | None,
    window_end: float | None,
) -> None:
    if (
        window_start is not None
        and window_end is not None
        and window_end < window_start
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="window_end must be greater than or equal to window_start.",
        )


@router.get(
    "/animals/{track_id}/welfare",
    response_model=AnimalWelfareAssessment,
    summary="Retrieve explainable welfare assessment for one temporary track ID",
)
def get_animal_welfare_assessment(
    track_id: int,
    job_id: str = Query(..., description="Completed processing job UUID owning this temporary track ID."),
    window_start: float | None = Query(default=None, ge=0.0),
    window_end: float | None = Query(default=None, ge=0.0),
    min_duration_seconds: float | None = Query(default=None, ge=1.0),
    enable_scoring: bool | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: SmartShedJobManager = Depends(get_job_manager),
) -> AnimalWelfareAssessment:
    """Assess welfare indicators for one temporary animal track within a defined window."""
    _validate_window_bounds(window_start, window_end)
    try:
        job = manager.get_job(job_id)
        _require_resource_farm_access(db, current_user, job.farm_id, resource_label="Processing job")
        return manager.get_animal_welfare(
            job_id,
            track_id,
            window_start_seconds=window_start,
            window_end_seconds=window_end,
            min_duration_seconds=min_duration_seconds,
            enable_scoring=enable_scoring,
        )
    except InvalidJobIdError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except (JobNotFoundError, TrackNotFoundError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except OutputNotReadyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to compute animal welfare assessment.",
        ) from exc


@router.get(
    "/jobs/{job_id}/welfare",
    response_model=JobWelfareAssessmentResponse,
    summary="Retrieve explainable welfare assessments for all tracks in a job",
)
def get_job_welfare_assessments(
    job_id: str,
    window_start: float | None = Query(default=None, ge=0.0),
    window_end: float | None = Query(default=None, ge=0.0),
    min_duration_seconds: float | None = Query(default=None, ge=1.0),
    enable_scoring: bool | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: SmartShedJobManager = Depends(get_job_manager),
) -> JobWelfareAssessmentResponse:
    """Assess all temporary animal tracking IDs recorded in a completed job."""
    _validate_window_bounds(window_start, window_end)
    try:
        job = manager.get_job(job_id)
        _require_resource_farm_access(db, current_user, job.farm_id, resource_label="Processing job")
        return manager.get_job_welfare(
            job_id,
            window_start_seconds=window_start,
            window_end_seconds=window_end,
            min_duration_seconds=min_duration_seconds,
            enable_scoring=enable_scoring,
        )
    except InvalidJobIdError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except OutputNotReadyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to compute job welfare assessments.",
        ) from exc


@router.get(
    "/analytics/welfare",
    response_model=WelfareAnalyticsResponse,
    summary="Retrieve aggregate welfare assessment analytics across authorized farm jobs",
)
def get_welfare_analytics_endpoint(
    farm_id: uuid.UUID | None = Query(default=None, description="Optional farm UUID filter."),
    job_id: str | None = Query(default=None, description="Optional job UUID filter."),
    min_duration_seconds: float | None = Query(default=None, ge=1.0),
    enable_scoring: bool | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    manager: SmartShedJobManager = Depends(get_job_manager),
) -> WelfareAnalyticsResponse:
    """Aggregate status counts and evidence quality strictly scoped to authorized farms."""
    if farm_id is not None:
        _require_smart_shed_farm_access(db, current_user, farm_id)

    accessible_farm_ids: list[uuid.UUID] | None = None
    try:
        if job_id is not None:
            job = manager.get_job(job_id)
            resolved_farm_id = _require_resource_farm_access(
                db, current_user, job.farm_id, resource_label="Processing job"
            )
            if farm_id is not None and resolved_farm_id != farm_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Processing job not found.",
                )
        elif farm_id is None:
            memberships = identity_repo.list_active_farm_memberships_for_user(
                db, current_user.id
            )
            demo = is_demo_user(current_user)
            accessible_farm_ids = [
                farm.id
                for _, farm in memberships
                if not demo or is_farm_in_demo_scope(current_user, farm.id)
            ]

        return manager.get_welfare_analytics(
            job_id=job_id,
            farm_id=farm_id,
            accessible_farm_ids=accessible_farm_ids,
            min_duration_seconds=min_duration_seconds,
            enable_scoring=enable_scoring,
        )
    except InvalidJobIdError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except OutputNotReadyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to aggregate welfare analytics.",
        ) from exc
