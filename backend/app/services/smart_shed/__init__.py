"""Phase 2 Smart Shed package: storage, validation, detection, tracking, behaviour, and jobs."""

from app.services.smart_shed.annotator import (
    AnnotatedVideoWriter,
    annotate_frame,
    get_track_color,
    maybe_transcode_h264,
)
from app.services.smart_shed.behavior_classifier import (
    BehaviorPrediction,
    HeuristicBehaviorClassifier,
    OptionalModelBehaviorClassifier,
    VisualBehaviorClassifier,
)
from app.services.smart_shed.behavior_features import MotionFeatureExtractor
from app.services.smart_shed.behavior_timeline import (
    ALL_BEHAVIORS,
    build_behavior_timelines_and_analytics,
)
from app.services.smart_shed.behavior_tracker import TemporalBehaviorTracker
from app.services.smart_shed.behavior_zones import (
    compute_zone_overlap,
    find_best_zone_match,
    parse_zones_json,
    validate_zones,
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
    InvalidZoneConfigError,
    JobNotFoundError,
    ModelLoadError,
    OutputNotReadyError,
    SmartShedError,
    StorageError,
    TrackNotFoundError,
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
from app.services.smart_shed.welfare_assessment import (
    aggregate_welfare_analytics,
    assess_animal_welfare,
    assess_job_welfare,
    build_welfare_config_from_settings,
)
from app.services.smart_shed.welfare_confidence import evaluate_welfare_evidence
from app.services.smart_shed.welfare_explanations import build_assessment_explanation
from app.services.smart_shed.welfare_features import aggregate_welfare_features

__all__ = [
    "ALL_BEHAVIORS",
    "AnimalDetectionEngine",
    "AnnotatedVideoWriter",
    "BehaviorPrediction",
    "COCO_COW_CLASS_ID",
    "CorruptedVideoError",
    "ExtractedFrame",
    "HeuristicBehaviorClassifier",
    "InvalidJobIdError",
    "InvalidVideoIdError",
    "InvalidVideoMetadataError",
    "InvalidZoneConfigError",
    "JobNotFoundError",
    "LocalVideoStorage",
    "ModelLoadError",
    "MotionFeatureExtractor",
    "OptionalModelBehaviorClassifier",
    "OutputNotReadyError",
    "SmartShedError",
    "SmartShedJobManager",
    "StorageError",
    "TemporalBehaviorTracker",
    "TrackNotFoundError",
    "UltralyticsYoloByteTrackEngine",
    "UnsupportedVideoFormatError",
    "UploadTooLargeError",
    "VideoDurationExceededError",
    "VideoFrameReader",
    "VideoNotFoundError",
    "VideoProcessingError",
    "VisualBehaviorClassifier",
    "aggregate_welfare_analytics",
    "annotate_frame",
    "assess_animal_welfare",
    "assess_job_welfare",
    "build_assessment_explanation",
    "build_behavior_timelines_and_analytics",
    "build_welfare_config_from_settings",
    "compute_zone_overlap",
    "evaluate_welfare_evidence",
    "find_best_zone_match",
    "format_display_label",
    "generate_video_id",
    "get_track_color",
    "ingest_uploaded_video",
    "inspect_video",
    "iter_video_frames",
    "maybe_transcode_h264",
    "parse_ultralytics_result",
    "parse_zones_json",
    "resolve_device",
    "run_video_processing_pipeline",
    "sanitize_original_filename",
    "validate_video_extension",
    "validate_video_id",
    "validate_zones",
]
