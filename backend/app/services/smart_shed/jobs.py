
"""Prototype local job registry and serialized background executor for Smart Shed.

Limitations (prototype stage — no Redis/Celery or PostgreSQL tables yet):
- Job state is stored as atomic JSON files under `<SMART_SHED_STORAGE_DIR>/jobs/`.
- Background jobs run inside FastAPI's in-process threadpool via `BackgroundTasks`.
- A single processing lock serializes YOLO+ByteTrack runs so concurrent jobs can
  never corrupt shared predictor or ByteTrack state.
- Pending jobs in flight are not automatically resumed after a server restart.
"""

from __future__ import annotations

from collections.abc import Collection
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import threading
import uuid

from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.smart_shed import (
    AnimalBehaviorTimeline,
    BehaviorObservation,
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
from app.services.smart_shed.welfare_assessment import (
    aggregate_welfare_analytics,
    assess_animal_welfare,
    assess_job_welfare,
    build_welfare_config_from_settings,
)
from app.services.smart_shed.detector import AnimalDetectionEngine
from app.services.smart_shed.exceptions import (
    CorruptedVideoError,
    InvalidJobIdError,
    InvalidVideoIdError,
    InvalidVideoMetadataError,
    InvalidZoneConfigError,
    JobNotFoundError,
    ModelLoadError,
    OutputNotReadyError,
    StorageError,
    TrackNotFoundError,
    UnsupportedVideoFormatError,
    UploadTooLargeError,
    VideoDurationExceededError,
    VideoNotFoundError,
    VideoProcessingError,
)
from app.services.smart_shed.pipeline import run_video_processing_pipeline
from app.services.smart_shed.storage import (
    LocalVideoStorage,
    generate_video_id,
    validate_video_id,
)

logger = logging.getLogger(__name__)


class SmartShedJobManager:
    """Coordinates job persistence, serialized tracker execution, and artifact lookup."""

    def __init__(
        self,
        *,
        storage: LocalVideoStorage,
        engine: AnimalDetectionEngine,
        settings: Settings,
    ) -> None:
        self.storage = storage
        self.engine = engine
        self.settings = settings
        self._state_lock = threading.Lock()
        self._processing_lock = threading.Lock()

    def _validate_job_id(self, job_id: str) -> str:
        try:
            return validate_video_id(job_id)
        except InvalidVideoIdError as exc:
            raise InvalidJobIdError(f"Invalid job ID format: {job_id!r}") from exc

    def _save_job(self, job: SmartShedJobResponse) -> None:
        job_path = self.storage.build_job_path(job.job_id)
        with self._state_lock:
            self.storage.write_json_atomic(job_path, job.model_dump_json(indent=2))

    def recover_interrupted_jobs(self) -> int:
        """Mark orphaned `pending`/`processing` jobs as `failed` after a restart.

        Smart Shed runs jobs in-process via `BackgroundTasks`, so any job still
        in `pending` or `processing` when a new server process initializes will
        never complete automatically. Calling this at app singleton startup
        prevents clients from polling stuck jobs indefinitely.
        """
        if not self.storage.jobs_dir.is_dir():
            return 0
        recovered = 0
        for job_file in sorted(self.storage.jobs_dir.glob("*.json")):
            try:
                job = SmartShedJobResponse.model_validate_json(
                    job_file.read_text(encoding="utf-8")
                )
            except (OSError, ValidationError):
                continue
            if job.status not in {"pending", "processing"}:
                continue
            failed = job.model_copy(
                update={
                    "status": "failed",
                    "completed_at": datetime.now(timezone.utc),
                    "output_available": False,
                    "error_message": (
                        "Server restarted before processing completed. "
                        "Please re-run processing for this video."
                    ),
                }
            )
            try:
                self._save_job(failed)
                recovered += 1
            except StorageError:
                logger.warning("Failed to recover interrupted Smart Shed job %s.", job.job_id)
        return recovered

    def get_video_metadata(self, video_id: str) -> SmartShedVideoMetadata:
        """Load validated video metadata or raise `VideoNotFoundError`."""
        safe_id = validate_video_id(video_id)
        try:
            return self.storage.load_metadata(safe_id)
        except StorageError as exc:
            if "not found" in str(exc).lower():
                raise VideoNotFoundError(f"Video {safe_id} was not found.") from exc
            raise

    def create_job(
        self,
        video_id: str,
        *,
        farm_id: uuid.UUID | None = None,
    ) -> SmartShedJobResponse:
        """Create and persist a new `pending` job for an existing uploaded video."""
        metadata = self.get_video_metadata(video_id)
        resolved_farm_id = farm_id if farm_id is not None else metadata.farm_id
        job_id = generate_video_id()
        job = SmartShedJobResponse(
            job_id=job_id,
            video_id=metadata.video_id,
            farm_id=resolved_farm_id,
            status="pending",
            created_at=datetime.now(timezone.utc),
            output_available=False,
        )
        self._save_job(job)
        return job

    def run_job(
        self,
        job_id: str,
        options: ProcessVideoRequest | None = None,
    ) -> SmartShedJobResponse:
        """Execute a queued job under the processing lock so tracker state stays isolated."""
        safe_job_id = self._validate_job_id(job_id)

        with self._processing_lock:
            logger.info(
                "Smart Shed job %s: processing lock acquired.",
                safe_job_id,
            )

            job = self.get_job(safe_job_id)
            started_at = datetime.now(timezone.utc)
            job = job.model_copy(
                update={
                    "status": "processing",
                    "started_at": started_at,
                    "error_message": None,
                }
            )
            self._save_job(job)

            logger.info(
                "Smart Shed job %s: status updated to processing.",
                safe_job_id,
            )

            try:
                logger.info(
                    "Smart Shed job %s: loading video metadata.",
                    safe_job_id,
                )

                metadata = self.get_video_metadata(job.video_id)

                logger.info(
                    "Smart Shed job %s: metadata loaded. Duration=%s seconds, file=%s",
                    safe_job_id,
                    metadata.duration_seconds,
                    metadata.file_path,
                )

                logger.info(
                    "Smart Shed job %s: starting video processing pipeline.",
                    safe_job_id,
                )

                summary, _ = run_video_processing_pipeline(
                    job_id=safe_job_id,
                    metadata=metadata,
                    storage=self.storage,
                    engine=self.engine,
                    settings=self.settings,
                    frame_stride=options.frame_stride if options else None,
                    confidence_threshold=(
                        options.confidence_threshold if options else None
                    ),
                    iou_threshold=options.iou_threshold if options else None,
                    image_size=options.image_size if options else None,
                    behavior_enabled=options.behavior_enabled if options else None,
                    show_behavior_overlay=(
                        options.show_behavior_overlay if options else None
                    ),
                )

                logger.info(
                    "Smart Shed job %s: video processing pipeline completed.",
                    safe_job_id,
                )

                completed = job.model_copy(
                    update={
                        "status": "completed",
                        "completed_at": datetime.now(timezone.utc),
                        "output_available": True,
                        "behavior_available": summary.behavior_enabled,
                        "summary": summary,
                        "error_message": None,
                    }
                )
                self._save_job(completed)
                return completed

            except (
                CorruptedVideoError,
                VideoDurationExceededError,
                InvalidVideoMetadataError,
                UnsupportedVideoFormatError,
                UploadTooLargeError,
            ) as exc:
                logger.warning(
                    "Smart Shed job %s rejected due to input error: %s",
                    safe_job_id,
                    exc,
                )
                failed = job.model_copy(
                    update={
                        "status": "failed",
                        "completed_at": datetime.now(timezone.utc),
                        "output_available": False,
                        "error_message": str(exc),
                    }
                )
                self._save_job(failed)
                return failed

            except ModelLoadError as exc:
                logger.exception(
                    "Smart Shed job %s model load failed: %s",
                    safe_job_id,
                    exc,
                )
                failed = job.model_copy(
                    update={
                        "status": "failed",
                        "completed_at": datetime.now(timezone.utc),
                        "output_available": False,
                        "error_message": (
                            "Video detection model is unavailable. "
                            "Check server configuration."
                        ),
                    }
                )
                self._save_job(failed)
                return failed

            except StorageError as exc:
                logger.exception(
                    "Smart Shed job %s storage failed: %s",
                    safe_job_id,
                    exc,
                )
                failed = job.model_copy(
                    update={
                        "status": "failed",
                        "completed_at": datetime.now(timezone.utc),
                        "output_available": False,
                        "error_message": (
                            "Failed to read or store video processing artifacts."
                        ),
                    }
                )
                self._save_job(failed)
                return failed

            except (InvalidZoneConfigError, VideoProcessingError, Exception) as exc:
                logger.exception(
                    "Smart Shed job %s failed: %s",
                    safe_job_id,
                    exc,
                )
                failed = job.model_copy(
                    update={
                        "status": "failed",
                        "completed_at": datetime.now(timezone.utc),
                        "output_available": False,
                        "error_message": (
                            "Video processing failed due to an internal error."
                        ),
                    }
                )
                self._save_job(failed)
                return failed

    def get_job(self, job_id: str) -> SmartShedJobResponse:
        """Retrieve a persisted job record by UUID."""
        safe_job_id = self._validate_job_id(job_id)
        job_path = self.storage.build_job_path(safe_job_id)
        if not job_path.is_file():
            raise JobNotFoundError(f"Processing job {safe_job_id} was not found.")
        try:
            raw = job_path.read_text(encoding="utf-8")
            return SmartShedJobResponse.model_validate_json(raw)
        except (OSError, ValidationError) as exc:
            raise StorageError(
                f"Failed to read job state for {safe_job_id}: {exc}"
            ) from exc

    def get_output_video_path(self, job_id: str) -> Path:
        """Return safe absolute path to a completed job's annotated MP4 for FileResponse."""
        job = self.get_job(job_id)
        if job.status != "completed" or not job.output_available:
            raise OutputNotReadyError(
                f"Annotated output is not ready for job {job.job_id} (status: {job.status})."
            )
        output_path = self.storage.build_output_dir(job.job_id) / "annotated.mp4"
        if not output_path.is_file():
            raise OutputNotReadyError(
                f"Annotated video file is missing for completed job {job.job_id}."
            )
        return output_path

    def get_detections(
        self,
        job_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
    ) -> SmartShedDetectionsResponse:
        """Load paginated per-frame detection and temporary tracking records."""
        job = self.get_job(job_id)
        if job.status != "completed":
            raise OutputNotReadyError(
                f"Detection results are not ready for job {job.job_id}."
            )
        json_path = self.storage.build_output_dir(job.job_id) / "detections.json"
        if not json_path.is_file():
            raise OutputNotReadyError(
                f"Detection results file is missing for job {job.job_id}."
            )
        try:
            parsed = SmartShedDetectionsResponse.model_validate_json(
                json_path.read_text(encoding="utf-8")
            )
        except (OSError, ValidationError) as exc:
            raise StorageError(
                f"Failed to read detections for job {job.job_id}: {exc}"
            ) from exc

        sliced = parsed.frames[offset : offset + limit]
        return SmartShedDetectionsResponse(
            job_id=parsed.job_id,
            video_id=parsed.video_id,
            total_frames=parsed.total_frames,
            returned_frames=len(sliced),
            frames=sliced,
        )

    def get_behaviors(
        self,
        job_id: str,
        *,
        offset: int = 0,
        limit: int = 100,
        track_id: int | None = None,
    ) -> SmartShedBehaviorsResponse:
        """Load paginated behaviour observations, optionally filtered by `track_id`."""
        job = self.get_job(job_id)
        if job.status != "completed" or not job.behavior_available:
            raise OutputNotReadyError(
                f"Behaviour results are not available for job {job.job_id} "
                f"(status: {job.status}, behavior_available: {job.behavior_available})."
            )
        json_path = self.storage.build_output_dir(job.job_id) / "behaviors.json"
        if not json_path.is_file():
            raise OutputNotReadyError(
                f"Behaviour results file is missing for job {job.job_id}."
            )
        try:
            parsed = SmartShedBehaviorsResponse.model_validate_json(
                json_path.read_text(encoding="utf-8")
            )
        except (OSError, ValidationError) as exc:
            raise StorageError(
                f"Failed to read behaviour records for job {job.job_id}: {exc}"
            ) from exc

        filtered = (
            [obs for obs in parsed.observations if obs.track_id == track_id]
            if track_id is not None
            else parsed.observations
        )
        sliced = filtered[offset : offset + limit]
        return SmartShedBehaviorsResponse(
            job_id=parsed.job_id,
            video_id=parsed.video_id,
            total_observations=len(filtered),
            returned_observations=len(sliced),
            track_id_filter=track_id,
            observations=sliced,
        )

    def get_animal_timeline(
        self,
        job_id: str,
        track_id: int,
    ) -> AnimalBehaviorTimeline:
        """Load the complete behaviour timeline for one temporary `track_id`."""
        if track_id < 0:
            raise TrackNotFoundError("Tracking ID must be a non-negative integer.")
        job = self.get_job(job_id)
        if job.status != "completed" or not job.behavior_available:
            raise OutputNotReadyError(
                f"Behaviour timelines are not available for job {job.job_id} "
                f"(status: {job.status})."
            )
        json_path = self.storage.build_output_dir(job.job_id) / "timelines.json"
        if not json_path.is_file():
            raise OutputNotReadyError(
                f"Timelines file is missing for job {job.job_id}."
            )
        try:
            raw_map = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise StorageError(
                f"Failed to read timelines for job {job.job_id}: {exc}"
            ) from exc

        entry = raw_map.get(str(track_id))
        if entry is None:
            raise TrackNotFoundError(
                f"Temporary tracking ID {track_id} was not found in job {job.job_id}."
            )
        try:
            return AnimalBehaviorTimeline.model_validate(entry)
        except ValidationError as exc:
            raise StorageError(
                f"Corrupt timeline record for track {track_id} in job {job.job_id}: {exc}"
            ) from exc

    def get_analytics(self, job_id: str) -> VideoBehaviorAnalytics:
        """Load video-level behaviour analytics for a completed job."""
        job = self.get_job(job_id)
        if job.status != "completed" or not job.behavior_available:
            raise OutputNotReadyError(
                f"Behaviour analytics are not available for job {job_id}."
            )
        json_path = self.storage.build_output_dir(job.job_id) / "analytics.json"
        if not json_path.is_file():
            raise OutputNotReadyError(
                f"Analytics file is missing for job {job.job_id}."
            )
        try:
            return VideoBehaviorAnalytics.model_validate_json(
                json_path.read_text(encoding="utf-8")
            )
        except (OSError, ValidationError) as exc:
            raise StorageError(
                f"Failed to read analytics for job {job.job_id}: {exc}"
            ) from exc

    def _load_all_behavior_observations(
        self, job_id: str
    ) -> tuple[SmartShedJobResponse, list[BehaviorObservation]]:
        job = self.get_job(job_id)
        if job.status != "completed" or not job.behavior_available:
            raise OutputNotReadyError(
                f"Welfare assessment requires completed behaviour observations for job "
                f"{job.job_id} (status: {job.status}, behavior_available: {job.behavior_available})."
            )
        json_path = self.storage.build_output_dir(job.job_id) / "behaviors.json"
        if not json_path.is_file():
            raise OutputNotReadyError(
                f"Behaviour results file is missing for job {job.job_id}."
            )
        try:
            parsed = SmartShedBehaviorsResponse.model_validate_json(
                json_path.read_text(encoding="utf-8")
            )
            return job, parsed.observations
        except (OSError, ValidationError) as exc:
            raise StorageError(
                f"Failed to read behaviour records for job {job.job_id}: {exc}"
            ) from exc

    def get_animal_welfare(
        self,
        job_id: str,
        track_id: int,
        *,
        window_start_seconds: float | None = None,
        window_end_seconds: float | None = None,
        min_duration_seconds: float | None = None,
        enable_scoring: bool | None = None,
    ) -> AnimalWelfareAssessment:
        """Assess welfare indicators for one temporary `track_id` inside a job."""
        if track_id < 0:
            raise TrackNotFoundError("Tracking ID must be a non-negative integer.")
        job, observations = self._load_all_behavior_observations(job_id)
        if not any(o.track_id == track_id for o in observations):
            raise TrackNotFoundError(
                f"Temporary tracking ID {track_id} was not found in job {job.job_id}."
            )
        cfg = build_welfare_config_from_settings(
            self.settings,
            min_duration_seconds=min_duration_seconds,
            enable_scoring=enable_scoring,
        )
        return assess_animal_welfare(
            observations,
            job_id=job.job_id,
            video_id=job.video_id,
            track_id=track_id,
            config=cfg,
            window_start_seconds=window_start_seconds,
            window_end_seconds=window_end_seconds,
        )

    def get_job_welfare(
        self,
        job_id: str,
        *,
        window_start_seconds: float | None = None,
        window_end_seconds: float | None = None,
        min_duration_seconds: float | None = None,
        enable_scoring: bool | None = None,
    ) -> JobWelfareAssessmentResponse:
        """Assess welfare indicators for all temporary tracks inside a completed job."""
        job, observations = self._load_all_behavior_observations(job_id)
        cfg = build_welfare_config_from_settings(
            self.settings,
            min_duration_seconds=min_duration_seconds,
            enable_scoring=enable_scoring,
        )
        return assess_job_welfare(
            observations,
            job_id=job.job_id,
            video_id=job.video_id,
            config=cfg,
            window_start_seconds=window_start_seconds,
            window_end_seconds=window_end_seconds,
        )

    def get_welfare_analytics(
        self,
        *,
        job_id: str | None = None,
        farm_id: uuid.UUID | None = None,
        accessible_farm_ids: Collection[uuid.UUID] | None = None,
        min_duration_seconds: float | None = None,
        enable_scoring: bool | None = None,
    ) -> WelfareAnalyticsResponse:
        """Aggregate welfare assessment outcomes across one job or authorized completed jobs."""
        cfg = build_welfare_config_from_settings(
            self.settings,
            min_duration_seconds=min_duration_seconds,
            enable_scoring=enable_scoring,
        )
        if job_id is not None:
            job_res = self.get_job_welfare(
                job_id,
                min_duration_seconds=min_duration_seconds,
                enable_scoring=enable_scoring,
            )
            return aggregate_welfare_analytics(
                job_res.assessments,
                total_jobs_evaluated=1,
                scope_job_id=job_res.job_id,
                scoring_enabled=cfg.scoring_enabled,
            )

        allowed_farms = (
            frozenset(accessible_farm_ids) if accessible_farm_ids is not None else None
        )
        all_assessments: list[AnimalWelfareAssessment] = []
        jobs_evaluated = 0
        if self.storage.jobs_dir.is_dir():
            for job_file in sorted(self.storage.jobs_dir.glob("*.json")):
                try:
                    job = SmartShedJobResponse.model_validate_json(
                        job_file.read_text(encoding="utf-8")
                    )
                except (OSError, ValidationError):
                    continue
                if job.status != "completed" or not job.behavior_available:
                    continue
                if farm_id is not None and job.farm_id != farm_id:
                    continue
                if allowed_farms is not None and (
                    job.farm_id is None or job.farm_id not in allowed_farms
                ):
                    continue
                try:
                    _, obs = self._load_all_behavior_observations(job.job_id)
                except (OutputNotReadyError, StorageError):
                    continue
                res = assess_job_welfare(
                    obs,
                    job_id=job.job_id,
                    video_id=job.video_id,
                    config=cfg,
                )
                all_assessments.extend(res.assessments)
                jobs_evaluated += 1

        return aggregate_welfare_analytics(
            all_assessments,
            total_jobs_evaluated=jobs_evaluated,
            scope_job_id=None,
            scoring_enabled=cfg.scoring_enabled,
        )
