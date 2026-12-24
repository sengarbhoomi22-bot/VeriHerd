"""Phase 2 Smart Shed package: storage, validation, detection, tracking, and jobs."""

from app.services.smart_shed.annotator import (
    AnnotatedVideoWriter,
    annotate_frame,
    get_track_color,
    maybe_transcode_h264,
)
from app.services.smart_shed.detector import (
    AnimalDetectionEngine,
    COCO_COW_CLASS_ID,
    UltralyticsYoloByteTrackEngine,
    format_display_label,
    parse_ultralytics_result,
    resolve_device,
)
from app.services.smart_shed.exceptions import (
    CorruptedVideoError,
    InvalidJobIdError,
    InvalidVideoIdError,
    InvalidVideoMetadataError,
    JobNotFoundError,
    ModelLoadError,
    OutputNotReadyError,
    SmartShedError,
    StorageError,
    UnsupportedVideoFormatError,
    UploadTooLargeError,
    VideoDurationExceededError,
    VideoNotFoundError,
    VideoProcessingError,
)
from app.services.smart_shed.jobs import SmartShedJobManager
from app.services.smart_shed.pipeline import run_video_processing_pipeline
from app.services.smart_shed.storage import (
    LocalVideoStorage,
    generate_video_id,
    sanitize_original_filename,
    validate_video_id,
)
from app.services.smart_shed.video_io import (
    ExtractedFrame,
    VideoFrameReader,
    ingest_uploaded_video,
    inspect_video,
    iter_video_frames,
    validate_video_extension,
)

__all__ = [
    "AnimalDetectionEngine",
    "AnnotatedVideoWriter",
    "COCO_COW_CLASS_ID",
    "CorruptedVideoError",
    "ExtractedFrame",
    "InvalidJobIdError",
    "InvalidVideoIdError",
    "InvalidVideoMetadataError",
    "JobNotFoundError",
    "LocalVideoStorage",
    "ModelLoadError",
    "OutputNotReadyError",
    "SmartShedError",
    "SmartShedJobManager",
    "StorageError",
    "UltralyticsYoloByteTrackEngine",
    "UnsupportedVideoFormatError",
    "UploadTooLargeError",
    "VideoDurationExceededError",
    "VideoFrameReader",
    "VideoNotFoundError",
    "VideoProcessingError",
    "annotate_frame",
    "format_display_label",
    "generate_video_id",
    "get_track_color",
    "ingest_uploaded_video",
    "inspect_video",
    "iter_video_frames",
    "maybe_transcode_h264",
    "parse_ultralytics_result",
    "resolve_device",
    "run_video_processing_pipeline",
    "sanitize_original_filename",
    "validate_video_extension",
    "validate_video_id",
]
