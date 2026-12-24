"""Pydantic v2 schemas for Phase 2 Smart Shed video storage, detection, tracking, and jobs."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

JobStatus = Literal["pending", "processing", "completed", "failed"]


class SmartShedVideoMetadata(BaseModel):
    """Structured metadata persisted for a validated Smart Shed video upload.

    All fields are sourced directly from the server-side upload record or
    verified OpenCV inspection. Values are never fabricated when OpenCV cannot
    reliably determine them.
    """

    model_config = ConfigDict(extra="forbid")

    video_id: str = Field(..., description="Server-generated UUID identifier.")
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


class ProcessVideoRequest(BaseModel):
    """Optional runtime overrides when queueing a video processing job."""

    model_config = ConfigDict(extra="forbid")

    frame_stride: int | None = Field(default=None, ge=1, le=60)
    confidence_threshold: float | None = Field(default=None, gt=0.0, le=1.0)
    iou_threshold: float | None = Field(default=None, gt=0.0, le=1.0)
    image_size: int | None = Field(default=None, ge=160, le=1920)


class ProcessingSummary(BaseModel):
    """Final structured summary produced after a video-processing job finishes."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    video_id: str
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
    processing_time_seconds: float = Field(..., ge=0.0)
    model_name: str
    device_used: str
    video_codec: str = Field(default="mp4v")
    pipeline_version: str = Field(default="0.2.0")
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class SmartShedJobResponse(BaseModel):
    """API and persisted state representation for a Smart Shed processing job."""

    model_config = ConfigDict(extra="forbid")

    job_id: str
    video_id: str
    status: JobStatus
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None
    output_available: bool = False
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
    total_frames: int = Field(..., ge=0)
    returned_frames: int = Field(..., ge=0)
    frames: list[FrameTrackingResult] = Field(default_factory=list)
