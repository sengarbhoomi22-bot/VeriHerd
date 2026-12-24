"""Pydantic v2 schemas for Phase 2 Smart Shed detection, tracking, behaviour, and jobs."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel, ConfigDict, Field

JobStatus = Literal["pending", "processing", "completed", "failed"]

BehaviorLabel = Literal[
    "STANDING",
    "LYING",
    "WALKING",
    "FEEDING",
    "DRINKING",
    "INACTIVE",
    "UNKNOWN",
]

ClassificationMethod = Literal["heuristic", "model"]
EvidenceQuality = Literal["insufficient", "low", "moderate", "high"]
ZoneType = Literal["feeding", "water"]


class SmartShedVideoMetadata(BaseModel):
    """Structured metadata persisted for a validated Smart Shed video upload."""

    model_config = ConfigDict(extra="forbid")

    video_id: str = Field(..., description="Server-generated UUID identifier.")
    farm_id: uuid.UUID | None = Field(
        default=None,
        description="Owning VeriHerd farm UUID for tenant isolation (null only on legacy unscoped uploads).",
    )
    original_filename: str = Field(
        ...,
        description="Sanitized display basename of the uploaded file (never used as a disk path).",
    )
    stored_filename: str = Field(
        ...,
        description="Server-assigned filename inside the local uploads directory.",
    )
    file_size_bytes: int = Field(..., ge=1, description="Uploaded video size in bytes.")
    duration_seconds: float = Field(
        ..., gt=0.0, description="Validated video duration in seconds (frame_count / fps)."
    )
    fps: float = Field(..., gt=0.0, description="Validated frames per second.")
    total_frame_count: int = Field(
        ..., ge=1, description="Validated total frame count reported by OpenCV."
    )
    width: int = Field(..., ge=1, description="Frame width in pixels.")
    height: int = Field(..., ge=1, description="Frame height in pixels.")
    uploaded_at: datetime = Field(..., description="Upload timestamp in UTC (ISO-8601).")


class VideoInspectionResult(BaseModel):
    """Validated technical properties extracted from a video via OpenCV."""

    model_config = ConfigDict(extra="forbid")

    duration_seconds: float = Field(..., gt=0.0)
    fps: float = Field(..., gt=0.0)
    total_frame_count: int = Field(..., ge=1)
    width: int = Field(..., ge=1)
    height: int = Field(..., ge=1)


class BoundingBox(BaseModel):
    """Pixel-coordinate bounding box `[x1, y1, x2, y2]`."""

    model_config = ConfigDict(extra="forbid")

    x1: float = Field(..., ge=0.0)
    y1: float = Field(..., ge=0.0)
    x2: float = Field(..., ge=0.0)
    y2: float = Field(..., ge=0.0)


class NormalizedZone(BaseModel):
    """Normalized rectangular zone (`0.0..1.0`) for resolution-independent analysis."""

    model_config = ConfigDict(extra="forbid")

    zone_id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=120)
    zone_type: ZoneType
    camera_id: str | None = Field(default=None, max_length=64)
    x1: float = Field(..., ge=0.0, le=1.0)
    y1: float = Field(..., ge=0.0, le=1.0)
    x2: float = Field(..., ge=0.0, le=1.0)
    y2: float = Field(..., ge=0.0, le=1.0)


class AnimalDetection(BaseModel):
    """Single detected (and optionally tracked) animal instance in one frame."""

    model_config = ConfigDict(extra="forbid")

    class_id: int = Field(..., ge=0, description="Model class ID (e.g., COCO 19 = cow).")
    class_name: str = Field(..., description="Model class label (never an invented breed).")
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox: BoundingBox
    frame_number: int = Field(..., ge=0, description="0-based frame index in source video.")
    timestamp_seconds: float = Field(..., ge=0.0)
    track_id: int | None = Field(
        default=None,
        description="Temporary video-specific ByteTrack ID (NOT a permanent animal identity).",
    )
    display_label: str = Field(
        ..., description="Clean overlay label such as 'Cow #1' or 'Cow'."
    )


class FrameTrackingResult(BaseModel):
    """Per-frame detection and temporary tracking output."""

    model_config = ConfigDict(extra="forbid")

    frame_number: int = Field(..., ge=0)
    timestamp_seconds: float = Field(..., ge=0.0)
    animal_count: int = Field(..., ge=0)
    detections: list[AnimalDetection] = Field(default_factory=list)


class MotionFeatures(BaseModel):
    """Normalized per-observation motion, geometry, and zone-interaction features."""

    model_config = ConfigDict(extra="forbid")

    track_id: int = Field(..., ge=0)
    frame_number: int = Field(..., ge=0)
    timestamp_seconds: float = Field(..., ge=0.0)
    observation_count: int = Field(..., ge=1)
    center_x_norm: float = Field(..., ge=0.0, le=1.0)
    center_y_norm: float = Field(..., ge=0.0, le=1.0)
    width_norm: float = Field(..., ge=0.0, le=1.0)
    height_norm: float = Field(..., ge=0.0, le=1.0)
    aspect_ratio: float = Field(..., gt=0.0)
    area_norm: float = Field(..., ge=0.0, le=1.0)
    step_displacement_norm: float = Field(default=0.0, ge=0.0)
    speed_norm_per_sec: float | None = Field(default=None, ge=0.0)
    window_displacement_norm: float = Field(default=0.0, ge=0.0)
    window_speed_norm_per_sec: float | None = Field(default=None, ge=0.0)
    direction_degrees: float | None = Field(default=None, ge=0.0, lt=360.0)
    relative_area_change_rate: float | None = None
    bottom_y_norm: float = Field(default=0.0, ge=0.0, le=1.0)
    edge_clipped: bool = False
    aspect_ratio_change_rate: float | None = None
    continuous_visibility_seconds: float = Field(default=0.0, ge=0.0)
    time_since_prev_obs_seconds: float | None = Field(default=None, ge=0.0)
    feeding_zone_id: str | None = None
    feeding_zone_overlap: float = Field(default=0.0, ge=0.0, le=1.0)
    water_zone_id: str | None = None
    water_zone_overlap: float = Field(default=0.0, ge=0.0, le=1.0)


class BehaviorObservation(BaseModel):
    """Single behaviour prediction linked to a temporary track ID and timestamp."""

    model_config = ConfigDict(extra="forbid")

    track_id: int = Field(..., ge=0)
    frame_number: int = Field(..., ge=0)
    timestamp_seconds: float = Field(..., ge=0.0)
    behavior: BehaviorLabel
    raw_behavior: BehaviorLabel
    confidence: float = Field(..., ge=0.0, le=1.0)
    raw_confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Unmodified classifier confidence for `raw_behavior` before temporal holding.",
    )
    evidence_quality: EvidenceQuality
    raw_evidence_quality: EvidenceQuality | None = Field(
        default=None,
        description="Unmodified evidence quality for `raw_behavior` before temporal holding.",
    )
    smoothed_held: bool = Field(
        default=False,
        description="True when temporal smoothing held the prior segment label against a disagreeing raw prediction.",
    )
    classification_method: ClassificationMethod
    evidence_source: str = Field(
        ..., description="Explicit source descriptor, e.g., 'geometry_motion_zone_heuristic'."
    )
    supporting_features: dict[str, float | str | bool | None] = Field(default_factory=dict)
    notes: str | None = None


class BehaviorSegment(BaseModel):
    """Contiguous time interval of one temporally smoothed behaviour."""

    model_config = ConfigDict(extra="forbid")

    track_id: int = Field(..., ge=0)
    behavior: BehaviorLabel
    start_time_seconds: float = Field(..., ge=0.0)
    end_time_seconds: float = Field(..., ge=0.0)
    duration_seconds: float = Field(..., ge=0.0)
    observation_count: int = Field(..., ge=1)
    average_confidence: float = Field(..., ge=0.0, le=1.0)
    evidence_quality: EvidenceQuality
    classification_method: ClassificationMethod


class BehaviorTransition(BaseModel):
    """Recorded transition from one temporally confirmed behaviour to another."""

    model_config = ConfigDict(extra="forbid")

    track_id: int = Field(..., ge=0)
    from_behavior: BehaviorLabel
    to_behavior: BehaviorLabel
    timestamp_seconds: float = Field(..., ge=0.0)
    frame_number: int = Field(..., ge=0)


class AnimalBehaviorTimeline(BaseModel):
    """Complete behaviour timeline and duration breakdown for one temporary track ID."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    video_id: str
    farm_id: uuid.UUID | None = Field(
        default=None,
        description="Owning VeriHerd farm UUID for tenant isolation (null only on legacy unscoped jobs).",
    )
    track_id: int = Field(..., ge=0)
    first_seen_seconds: float = Field(..., ge=0.0)
    last_seen_seconds: float = Field(..., ge=0.0)
    total_observed_duration_seconds: float = Field(..., ge=0.0)
    duration_by_behavior_seconds: dict[BehaviorLabel, float]
    average_confidence_by_behavior: dict[BehaviorLabel, float | None]
    transition_count: int = Field(..., ge=0)
    observation_count: int = Field(..., ge=0)
    classification_methods_used: list[ClassificationMethod] = Field(default_factory=list)
    segments: list[BehaviorSegment] = Field(default_factory=list)
    transitions: list[BehaviorTransition] = Field(default_factory=list)
    note: str = (
        "Temporary tracking ID only — not a permanent animal identity. "
        "Behaviour labels are monitoring indicators, not veterinary diagnoses."
    )


class VideoBehaviorAnalytics(BaseModel):
    """Video-level aggregate behaviour analytics across all temporary track IDs."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    video_id: str
    farm_id: uuid.UUID | None = Field(
        default=None,
        description="Owning VeriHerd farm UUID for tenant isolation (null only on legacy unscoped jobs).",
    )
    video_duration_seconds: float = Field(..., gt=0.0)
    total_temporary_tracking_ids: int = Field(..., ge=0)
    total_observed_animal_time_seconds: float = Field(
        ...,
        ge=0.0,
        description=(
            "Sum of observed durations across all temporary animal tracks. Distinct "
            "from wall-clock video duration because multiple animals can appear simultaneously."
        ),
    )
    behavior_distribution_seconds: dict[BehaviorLabel, float]
    behavior_distribution_percent: dict[BehaviorLabel, float]
    total_transitions: int = Field(..., ge=0)
    unknown_observation_percentage: float = Field(..., ge=0.0, le=100.0)
    total_behavior_observations: int = Field(..., ge=0)
    classification_methods_used: list[ClassificationMethod] = Field(default_factory=list)
    processing_duration_seconds: float = Field(..., ge=0.0)
    limitations: list[str] = Field(default_factory=list)


class SmartShedBehaviorsResponse(BaseModel):
    """Paginated per-observation behaviour records for a completed job."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    video_id: str
    farm_id: uuid.UUID | None = Field(
        default=None,
        description="Owning VeriHerd farm UUID for tenant isolation (null only on legacy unscoped jobs).",
    )
    total_observations: int = Field(..., ge=0)
    returned_observations: int = Field(..., ge=0)
    track_id_filter: int | None = None
    observations: list[BehaviorObservation] = Field(default_factory=list)


class ProcessVideoRequest(BaseModel):
    """Optional runtime overrides when queueing a video processing job."""

    model_config = ConfigDict(extra="forbid")

    frame_stride: int | None = Field(default=None, ge=1, le=60)
    confidence_threshold: float | None = Field(default=None, gt=0.0, le=1.0)
    iou_threshold: float | None = Field(default=None, gt=0.0, le=1.0)
    image_size: int | None = Field(default=None, ge=160, le=1920)
    behavior_enabled: bool | None = None
    show_behavior_overlay: bool | None = None


class ProcessingSummary(BaseModel):
    """Final structured summary produced after a video-processing job finishes."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    video_id: str
    farm_id: uuid.UUID | None = Field(
        default=None,
        description="Owning VeriHerd farm UUID for tenant isolation (null only on legacy unscoped jobs).",
    )
    output_video_id: str
    output_video_path: str = Field(
        ...,
        description="Safe storage-relative path to the annotated MP4 output (never absolute).",
    )
    status: JobStatus
    video_duration_seconds: float = Field(..., gt=0.0)
    original_fps: float = Field(..., gt=0.0)
    output_fps: float = Field(..., gt=0.0)
    resolution: str = Field(..., description="Formatted widthxheight resolution.")
    width: int = Field(..., ge=1)
    height: int = Field(..., ge=1)
    frame_stride: int = Field(..., ge=1)
    total_frames_processed: int = Field(..., ge=0)
    total_detections: int = Field(
        ...,
        ge=0,
        description="Sum of detections across all processed frames (not individual animal count).",
    )
    unique_tracking_ids: int = Field(
        ...,
        ge=0,
        description=(
            "Count of distinct temporary ByteTrack IDs seen. Estimate only — may "
            "exceed true animal count due to occlusion or ID switches."
        ),
    )
    average_confidence: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Mean confidence across all detections, or null when zero detections occur.",
    )
    behavior_enabled: bool = False
    behavior_observations_count: int = 0
    behavior_transitions_count: int = 0
    unknown_behavior_percentage: float | None = None
    behavior_classification_methods: list[ClassificationMethod] = Field(default_factory=list)
    processing_time_seconds: float = Field(..., ge=0.0)
    model_name: str
    device_used: str
    video_codec: str = Field(default="mp4v")
    pipeline_version: str = Field(default="0.3.0")
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class SmartShedJobResponse(BaseModel):
    """API and persisted state representation for a Smart Shed processing job."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    video_id: str
    farm_id: uuid.UUID | None = Field(
        default=None,
        description="Owning VeriHerd farm UUID for tenant isolation (null only on legacy unscoped jobs).",
    )
    status: JobStatus
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None
    output_available: bool = False
    behavior_available: bool = False
    summary: ProcessingSummary | None = None
    storage_note: str = (
        "Prototype local JSON job storage. Jobs execute sequentially in an "
        "in-process background thread and pending jobs are not durable across restarts."
    )


class SmartShedDetectionsResponse(BaseModel):
    """Structured per-frame detections and temporary tracking IDs for a completed job."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    video_id: str
    farm_id: uuid.UUID | None = Field(
        default=None,
        description="Owning VeriHerd farm UUID for tenant isolation (null only on legacy unscoped jobs).",
    )
    total_frames: int = Field(..., ge=0)
    returned_frames: int = Field(..., ge=0)
    frames: list[FrameTrackingResult] = Field(default_factory=list)
