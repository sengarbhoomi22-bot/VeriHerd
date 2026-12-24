"""End-to-end Smart Shed video detection, tracking, and annotation pipeline."""

from __future__ import annotations

import logging
from pathlib import Path
import time

from app.core.config import Settings
from app.schemas.smart_shed import (
    FrameTrackingResult,
    ProcessingSummary,
    SmartShedDetectionsResponse,
    SmartShedVideoMetadata,
)
from app.services.smart_shed.annotator import (
    AnnotatedVideoWriter,
    annotate_frame,
    maybe_transcode_h264,
)
from app.services.smart_shed.detector import AnimalDetectionEngine, COCO_COW_CLASS_ID
from app.services.smart_shed.exceptions import CorruptedVideoError, VideoProcessingError
from app.services.smart_shed.storage import LocalVideoStorage
from app.services.smart_shed.video_io import VideoFrameReader

logger = logging.getLogger(__name__)

_STANDARD_LIMITATIONS: list[str] = [
    "Temporary ByteTrack IDs are video-specific estimates, not permanent animal identities.",
    "Unique tracking ID count may exceed the true number of animals due to occlusion or ID switches.",
    "Total detections sum bounding boxes across all processed frames and do not equal animal count.",
    "Pipeline outputs detection and tracking only — no breed ID, behaviour recognition, diagnosis, or welfare scoring.",
]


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
) -> tuple[ProcessingSummary, SmartShedDetectionsResponse]:
    """Process one validated video sequentially, saving annotated MP4 and results JSON.

    Guarantees:
    - Streams frames one at a time via `VideoFrameReader` (no full-video buffering).
    - Resets ByteTrack state before and after execution (`finally:`).
    - Releases OpenCV capture and writer resources even on exceptions.
    - Handles zero-detection videos cleanly (`average_confidence=None`).
    """
    stride = frame_stride if frame_stride is not None else settings.SMART_SHED_FRAME_STRIDE
    source_path: Path = storage.resolve_upload_path(metadata)
    if not source_path.is_file():
        raise CorruptedVideoError(
            f"Source video file is missing for video_id={metadata.video_id}."
        )

    output_dir = storage.build_output_dir(job_id)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_video_path = output_dir / "annotated.mp4"
    detections_json_path = output_dir / "detections.json"

    output_fps = max(1.0, metadata.fps / stride) if stride > 1 else metadata.fps
    start_time = time.perf_counter()

    total_frames_processed = 0
    total_detections = 0
    confidence_sum = 0.0
    unique_track_ids: set[int] = set()
    untracked_detections = 0
    frame_results: list[FrameTrackingResult] = []
    warnings: list[str] = []

    # Ensure no tracking state leaks in from a previous job or crashes.
    engine.reset_tracker()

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

                annotated = annotate_frame(
                    item.frame,
                    detections,
                    frame_number=item.frame_index,
                    timestamp_seconds=item.timestamp_seconds,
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
        # Remove incomplete video artifact on failure so callers never read corrupt MP4s.
        storage.cleanup_file(output_video_path)
        raise
    finally:
        engine.reset_tracker()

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
        processing_time_seconds=elapsed,
        model_name=engine.model_name,
        device_used=engine.device,
        video_codec=codec_used,
        pipeline_version=settings.SMART_SHED_PIPELINE_VERSION,
        warnings=warnings,
        limitations=limitations,
    )

    return summary, detections_payload
