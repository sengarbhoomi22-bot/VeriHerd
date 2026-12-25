"""End-to-end Smart Shed video detection, tracking, behaviour, and annotation pipeline."""

from __future__ import annotations

import json
import logging
from pathlib import Path
import time
from typing import Any

from app.core.config import Settings
from app.schemas.smart_shed import (
    BehaviorObservation,
    FrameTrackingResult,
    ProcessingSummary,
    SmartShedBehaviorsResponse,
    SmartShedDetectionsResponse,
    SmartShedVideoMetadata,
)
from app.services.smart_shed.annotator import (
    AnnotatedVideoWriter,
    annotate_frame,
    maybe_transcode_h264,
)
from app.services.smart_shed.behavior_classifier import (
    HeuristicBehaviorClassifier,
    OptionalModelBehaviorClassifier,
    VisualBehaviorClassifier,
)
from app.services.smart_shed.behavior_features import MotionFeatureExtractor
from app.services.smart_shed.behavior_timeline import build_behavior_timelines_and_analytics
from app.services.smart_shed.behavior_tracker import TemporalBehaviorTracker
from app.services.smart_shed.behavior_zones import parse_zones_json
from app.services.smart_shed.detector import AnimalDetectionEngine, COCO_COW_CLASS_ID
from app.services.smart_shed.exceptions import CorruptedVideoError, VideoProcessingError
from app.services.smart_shed.storage import LocalVideoStorage
from app.services.smart_shed.video_io import VideoFrameReader

logger = logging.getLogger(__name__)

_STANDARD_LIMITATIONS: list[str] = [
    "Temporary ByteTrack IDs are video-specific estimates, not permanent animal identities.",
    "Unique tracking ID count may exceed the true number of animals due to occlusion or ID switches.",
    "Total detections sum bounding boxes across all processed frames and do not equal animal count.",
    "Pipeline outputs detection, tracking, and monitoring indicators only — no breed ID, disease diagnosis, reproductive prediction, or welfare scoring.",
]


def _extract_crop(
    frame: Any,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    *,
    padding_ratio: float = 0.10,
) -> Any | None:
    """Safely slice a padded animal bounding-box crop without modifying the source frame."""
    try:
        h, w = frame.shape[:2]
        pad_x = max(0.0, (x2 - x1) * padding_ratio)
        pad_y = max(0.0, (y2 - y1) * padding_ratio)
        ix1 = max(0, min(w - 1, int(round(x1 - pad_x))))
        iy1 = max(0, min(h - 1, int(round(y1 - pad_y))))
        ix2 = max(ix1 + 1, min(w, int(round(x2 + pad_x))))
        iy2 = max(iy1 + 1, min(h, int(round(y2 + pad_y))))
        crop = frame[iy1:iy2, ix1:ix2]
        return crop if getattr(crop, "size", 0) > 0 else None
    except Exception:
        return None


def _build_default_classifier(
    settings: Settings,
    *,
    device: str,
) -> VisualBehaviorClassifier:
    """Construct heuristic baseline wrapped with optional trained classifier adapter."""
    heuristic = HeuristicBehaviorClassifier(
        confidence_threshold=settings.SMART_SHED_BEHAVIOR_CONFIDENCE_THRESHOLD,
        movement_threshold=settings.SMART_SHED_BEHAVIOR_MOVEMENT_THRESHOLD,
        inactive_seconds=settings.SMART_SHED_BEHAVIOR_INACTIVE_SECONDS,
    )
    if settings.SMART_SHED_BEHAVIOR_MODEL_PATH.strip():
        return OptionalModelBehaviorClassifier(
            model_path=settings.SMART_SHED_BEHAVIOR_MODEL_PATH,
            fallback=heuristic,
            confidence_threshold=settings.SMART_SHED_BEHAVIOR_CONFIDENCE_THRESHOLD,
            model_confidence_threshold=settings.SMART_SHED_BEHAVIOR_MODEL_CONFIDENCE_THRESHOLD,
            device=device,
            imgsz=settings.SMART_SHED_BEHAVIOR_MODEL_IMGSZ,
            abstain_on_edge_clipped=settings.SMART_SHED_BEHAVIOR_ABSTAIN_EDGE_CLIPPED,
        )
    return heuristic


def run_video_processing_pipeline(
    *,
    job_id: str,
    metadata: SmartShedVideoMetadata,
    storage: LocalVideoStorage,
    engine: AnimalDetectionEngine,
    settings: Settings,
    frame_stride: int | None = None,
    confidence_threshold: float | None = None,
    iou_threshold: float | None = None,
    image_size: int | None = None,
    behavior_enabled: bool | None = None,
    show_behavior_overlay: bool | None = None,
    behavior_classifier: VisualBehaviorClassifier | None = None,
) -> tuple[ProcessingSummary, SmartShedDetectionsResponse]:
    """Process one validated video sequentially, saving annotated MP4 and JSON outputs.

    Guarantees:
    - Streams frames one at a time via `VideoFrameReader` (no full-video buffering).
    - Resets ByteTrack and temporal behaviour state before and after every job.
    - Releases OpenCV capture and writer resources even on exceptions.
    - Keeps behaviour recognition independently disableable from detection/tracking.
    """
    stride = frame_stride if frame_stride is not None else settings.SMART_SHED_FRAME_STRIDE
    beh_enabled = (
        behavior_enabled
        if behavior_enabled is not None
        else settings.SMART_SHED_BEHAVIOR_ENABLED
    )
    beh_overlay = (
        show_behavior_overlay
        if show_behavior_overlay is not None
        else settings.SMART_SHED_BEHAVIOR_OVERLAY_ENABLED
    )

    source_path: Path = storage.resolve_upload_path(metadata)
    if not source_path.is_file():
        raise CorruptedVideoError(
            f"Source video file is missing for video_id={metadata.video_id}."
        )

    output_dir = storage.build_output_dir(job_id)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_video_path = output_dir / "annotated.mp4"
    detections_json_path = output_dir / "detections.json"
    behaviors_json_path = output_dir / "behaviors.json"
    timelines_json_path = output_dir / "timelines.json"
    analytics_json_path = output_dir / "analytics.json"

    output_fps = max(1.0, metadata.fps / stride) if stride > 1 else metadata.fps
    start_time = time.perf_counter()

    # Initialize fresh per-job behaviour components (never shared across jobs).
    feature_extractor: MotionFeatureExtractor | None = None
    behavior_tracker: TemporalBehaviorTracker | None = None
    classifier: VisualBehaviorClassifier | None = None
    if beh_enabled:
        feeding_zones = parse_zones_json(
            settings.SMART_SHED_FEEDING_ZONES, expected_type="feeding"
        )
        water_zones = parse_zones_json(
            settings.SMART_SHED_WATER_ZONES, expected_type="water"
        )
        # Time-normalize both feature extraction (~1.0s) and temporal smoothing (~0.5s)
        # so 25-30 FPS clips do not lose genuine behaviour runs to 2-frame (0.08s) dips.
        time_window_frames = max(
            settings.SMART_SHED_BEHAVIOR_SMOOTHING_WINDOW,
            min(60, int(round(output_fps * 1.0))),
        )
        smoothing_window_frames = max(
            settings.SMART_SHED_BEHAVIOR_SMOOTHING_WINDOW,
            min(30, int(round(output_fps * 0.5))),
        )
        feature_extractor = MotionFeatureExtractor(
            window_size=max(2, time_window_frames),
            max_gap_seconds=settings.SMART_SHED_BEHAVIOR_MAX_GAP_SECONDS,
            feeding_zones=feeding_zones,
            water_zones=water_zones,
        )
        behavior_tracker = TemporalBehaviorTracker(
            smoothing_window=smoothing_window_frames,
            min_duration_seconds=settings.SMART_SHED_BEHAVIOR_MIN_DURATION_SECONDS,
            max_gap_seconds=settings.SMART_SHED_BEHAVIOR_MAX_GAP_SECONDS,
        )
        classifier = behavior_classifier or _build_default_classifier(
            settings, device=engine.device
        )

    total_frames_processed = 0
    total_detections = 0
    confidence_sum = 0.0
    unique_track_ids: set[int] = set()
    untracked_detections = 0
    frame_results: list[FrameTrackingResult] = []
    warnings: list[str] = []

    # Ensure no tracking or temporal behaviour state leaks in from prior jobs.
    engine.reset_tracker()
    if feature_extractor is not None:
        feature_extractor.reset()
    if behavior_tracker is not None:
        behavior_tracker.reset()

    try:
        with (
            VideoFrameReader(source_path, frame_stride=stride) as reader,
            AnnotatedVideoWriter(
                output_video_path,
                fps=output_fps,
                width=metadata.width,
                height=metadata.height,
            ) as writer,
        ):
            for item in reader.iter_frames():
                detections = engine.track_frame(
                    item.frame,
                    frame_number=item.frame_index,
                    timestamp_seconds=item.timestamp_seconds,
                    confidence_threshold=confidence_threshold,
                    iou_threshold=iou_threshold,
                    image_size=image_size,
                )

                frame_behaviors: dict[int, BehaviorObservation] | None = None
                if (
                    beh_enabled
                    and feature_extractor is not None
                    and behavior_tracker is not None
                    and classifier is not None
                ):
                    frame_behaviors = {}
                    for det in detections:
                        if det.track_id is None:
                            continue
                        features = feature_extractor.extract(
                            det,
                            frame_width=metadata.width,
                            frame_height=metadata.height,
                        )
                        # Extract padded crop whenever a model classifier is configured
                        # (including before lazy load completes on frame 1).
                        wants_crop = bool(
                            getattr(
                                classifier,
                                "requires_crop",
                                classifier.method == "model",
                            )
                        )
                        crop = (
                            _extract_crop(
                                item.frame,
                                det.bbox.x1,
                                det.bbox.y1,
                                det.bbox.x2,
                                det.bbox.y2,
                                padding_ratio=settings.SMART_SHED_BEHAVIOR_CROP_PADDING,
                            )
                            if wants_crop
                            else None
                        )
                        prediction = classifier.classify(
                            crop,
                            features,
                            detection_confidence=det.confidence,
                        )
                        obs = behavior_tracker.update(
                            track_id=det.track_id,
                            frame_number=item.frame_index,
                            timestamp_seconds=item.timestamp_seconds,
                            prediction=prediction,
                        )
                        frame_behaviors[det.track_id] = obs

                annotated = annotate_frame(
                    item.frame,
                    detections,
                    frame_number=item.frame_index,
                    timestamp_seconds=item.timestamp_seconds,
                    behavior_by_track=frame_behaviors if beh_overlay else None,
                )
                writer.write(annotated)

                total_frames_processed += 1
                total_detections += len(detections)
                for det in detections:
                    confidence_sum += det.confidence
                    if det.track_id is not None:
                        unique_track_ids.add(det.track_id)
                    else:
                        untracked_detections += 1

                frame_results.append(
                    FrameTrackingResult(
                        frame_number=item.frame_index,
                        timestamp_seconds=item.timestamp_seconds,
                        animal_count=len(detections),
                        detections=detections,
                    )
                )
    except Exception:
        storage.cleanup_file(output_video_path)
        raise
    finally:
        engine.reset_tracker()
        if feature_extractor is not None:
            feature_extractor.reset()

    if total_frames_processed == 0:
        storage.cleanup_file(output_video_path)
        raise VideoProcessingError(
            f"No frames were processed for video_id={metadata.video_id}."
        )

    final_output_path, codec_used, codec_warning = maybe_transcode_h264(output_video_path)
    if codec_warning:
        warnings.append(codec_warning)

    if total_detections == 0:
        warnings.append(
            "Zero target animals were detected in the processed frames."
        )
    if untracked_detections > 0:
        warnings.append(
            f"{untracked_detections} detection(s) did not receive a ByteTrack ID."
        )

    limitations = list(_STANDARD_LIMITATIONS)
    if COCO_COW_CLASS_ID in settings.SMART_SHED_TARGET_CLASSES:
        limitations.insert(
            0,
            "Standard COCO pretrained models detect class 'cow' (19) only and do not "
            "include a dedicated buffalo class or Indian cattle breed classes.",
        )

    elapsed = round(time.perf_counter() - start_time, 3)
    avg_conf = (
        round(confidence_sum / total_detections, 4) if total_detections > 0 else None
    )

    beh_obs_count = 0
    beh_trans_count = 0
    unknown_beh_pct: float | None = None
    beh_methods: list[Any] = []

    if beh_enabled and behavior_tracker is not None:
        segments_by_track, transitions_by_track, all_obs = behavior_tracker.finalize()
        behavior_tracker.reset()
        timelines, analytics = build_behavior_timelines_and_analytics(
            job_id=job_id,
            video_id=metadata.video_id,
            video_duration_seconds=metadata.duration_seconds,
            processing_duration_seconds=elapsed,
            segments_by_track=segments_by_track,
            transitions_by_track=transitions_by_track,
            observations=all_obs,
            limitations=limitations,
        )
        behaviors_payload = SmartShedBehaviorsResponse(
            job_id=job_id,
            video_id=metadata.video_id,
            total_observations=len(all_obs),
            returned_observations=len(all_obs),
            observations=all_obs,
        )
        storage.write_json_atomic(
            behaviors_json_path, behaviors_payload.model_dump_json(indent=2)
        )
        storage.write_json_atomic(
            timelines_json_path,
            json.dumps(
                {str(t.track_id): t.model_dump(mode="json") for t in timelines},
                indent=2,
            ),
        )
        storage.write_json_atomic(
            analytics_json_path, analytics.model_dump_json(indent=2)
        )
        beh_obs_count = analytics.total_behavior_observations
        beh_trans_count = analytics.total_transitions
        unknown_beh_pct = analytics.unknown_observation_percentage
        beh_methods = analytics.classification_methods_used

    detections_payload = SmartShedDetectionsResponse(
        job_id=job_id,
        video_id=metadata.video_id,
        total_frames=total_frames_processed,
        returned_frames=len(frame_results),
        frames=frame_results,
    )
    storage.write_json_atomic(
        detections_json_path, detections_payload.model_dump_json(indent=2)
    )

    summary = ProcessingSummary(
        job_id=job_id,
        video_id=metadata.video_id,
        output_video_id=f"{job_id}-annotated",
        output_video_path=storage.to_relative_path(final_output_path),
        status="completed",
        video_duration_seconds=metadata.duration_seconds,
        original_fps=metadata.fps,
        output_fps=round(output_fps, 4),
        resolution=f"{metadata.width}x{metadata.height}",
        width=metadata.width,
        height=metadata.height,
        frame_stride=stride,
        total_frames_processed=total_frames_processed,
        total_detections=total_detections,
        unique_tracking_ids=len(unique_track_ids),
        average_confidence=avg_conf,
        behavior_enabled=beh_enabled,
        behavior_observations_count=beh_obs_count,
        behavior_transitions_count=beh_trans_count,
        unknown_behavior_percentage=unknown_beh_pct,
        behavior_classification_methods=beh_methods,
        processing_time_seconds=elapsed,
        model_name=engine.model_name,
        device_used=engine.device,
        video_codec=codec_used,
        pipeline_version=settings.SMART_SHED_PIPELINE_VERSION,
        warnings=warnings,
        limitations=limitations,
    )

    return summary, detections_payload
