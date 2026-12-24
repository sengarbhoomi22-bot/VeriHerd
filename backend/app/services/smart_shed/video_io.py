"""OpenCV-based video validation, metadata extraction, and frame iteration.

OpenCV (`cv2`) is imported lazily inside functions so the core FastAPI
application and health-check endpoints continue to import cleanly even when
optional Smart Shed CV dependencies are not installed.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import math
from pathlib import Path
from types import TracebackType
from typing import Any, BinaryIO
import uuid

from app.core.config import Settings, get_settings
from app.schemas.smart_shed import SmartShedVideoMetadata, VideoInspectionResult
from app.services.smart_shed.exceptions import (
    CorruptedVideoError,
    InvalidVideoMetadataError,
    UnsupportedVideoFormatError,
    VideoDurationExceededError,
)
from app.services.smart_shed.storage import (
    LocalVideoStorage,
    sanitize_original_filename,
)

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ExtractedFrame:
    """Single decoded video frame emitted by `iter_video_frames`."""

    frame_index: int
    timestamp_seconds: float
    frame: Any  # OpenCV BGR numpy.ndarray


def _import_cv2() -> Any:
    """Lazily import OpenCV so non-CV backend commands stay lightweight."""
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "OpenCV is not installed. Install optional dependencies with "
            "`pip install -r backend/requirements-smart-shed.txt`."
        ) from exc
    return cv2


def validate_video_extension(
    filename: str | None, allowed_extensions: Sequence[str]
) -> str:
    """Validate that `filename` ends with an allowed video extension.

    Returns:
        Normalized lowercase extension including leading dot (e.g., `.mp4`).

    Raises:
        UnsupportedVideoFormatError: If missing or not in `allowed_extensions`.
    """
    display_name = sanitize_original_filename(filename)
    ext = Path(display_name).suffix.lower()
    normalized_allowed = {
        item.lower().strip() if item.strip().startswith(".") else f".{item.lower().strip()}"
        for item in allowed_extensions
        if item.strip()
    }
    if not ext or ext not in normalized_allowed:
        allowed_display = ", ".join(sorted(normalized_allowed)) or "none"
        raise UnsupportedVideoFormatError(
            f"Unsupported video format for {display_name!r}. "
            f"Allowed extensions: {allowed_display}."
        )
    return ext


def _validate_positive_finite(value: Any, field_name: str) -> float:
    """Validate that an OpenCV numeric property is finite and strictly positive."""
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise InvalidVideoMetadataError(
            f"OpenCV returned a non-numeric {field_name}: {value!r}"
        ) from exc
    if not math.isfinite(numeric) or numeric <= 0.0:
        raise InvalidVideoMetadataError(
            f"Video has invalid {field_name}: {numeric!r}"
        )
    return numeric


def inspect_video(
    video_path: Path,
    *,
    max_duration_seconds: int | None = None,
) -> VideoInspectionResult:
    """Open, validate decodability, and extract reliable metadata via OpenCV.

    Never fabricates FPS, frame count, dimensions, or duration if OpenCV cannot
    determine them reliably. Attempts to decode the first frame to catch
    truncated or header-only corrupted files.
    """
    path = Path(video_path)
    if not path.is_file():
        raise CorruptedVideoError(f"Video file does not exist: {path.name}")
    if path.stat().st_size == 0:
        raise CorruptedVideoError("Video file is empty (0 bytes).")

    cv2 = _import_cv2()
    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            raise CorruptedVideoError(
                f"OpenCV could not open or decode video file {path.name!r}."
            )

        fps = _validate_positive_finite(capture.get(cv2.CAP_PROP_FPS), "FPS")
        raw_frame_count = _validate_positive_finite(
            capture.get(cv2.CAP_PROP_FRAME_COUNT), "frame count"
        )
        total_frame_count = int(round(raw_frame_count))
        if total_frame_count < 1:
            raise InvalidVideoMetadataError(
                f"Video has invalid frame count: {raw_frame_count!r}"
            )

        raw_width = _validate_positive_finite(
            capture.get(cv2.CAP_PROP_FRAME_WIDTH), "width"
        )
        raw_height = _validate_positive_finite(
            capture.get(cv2.CAP_PROP_FRAME_HEIGHT), "height"
        )
        width = int(round(raw_width))
        height = int(round(raw_height))
        if width < 1 or height < 1:
            raise InvalidVideoMetadataError(
                f"Video has invalid dimensions: {width}x{height}"
            )

        # Verify that at least one frame actually decodes.
        ok, first_frame = capture.read()
        if not ok or first_frame is None or getattr(first_frame, "size", 0) == 0:
            raise CorruptedVideoError(
                f"Video file {path.name!r} failed first-frame decoding."
            )

        raw_duration = total_frame_count / fps
        if not math.isfinite(raw_duration) or raw_duration <= 0.0:
            raise InvalidVideoMetadataError(
                f"Could not compute valid duration from frame_count={total_frame_count} "
                f"and fps={fps}."
            )

        if max_duration_seconds is not None and raw_duration > max_duration_seconds:
            raise VideoDurationExceededError(
                f"Video duration ({raw_duration:.2f}s) exceeds maximum allowed "
                f"duration of {max_duration_seconds}s."
            )

        return VideoInspectionResult(
            duration_seconds=round(raw_duration, 3),
            fps=round(fps, 4),
            total_frame_count=total_frame_count,
            width=width,
            height=height,
        )
    finally:
        capture.release()


def iter_video_frames(
    video_path: Path,
    *,
    frame_stride: int = 1,
    max_frames: int | None = None,
    skip_unreadable_frames: bool = False,
) -> Iterator[ExtractedFrame]:
    """Lazily yield decoded frames from a video file using OpenCV.

    Uses `capture.grab()` for skipped frames to avoid unnecessary pixel
    decoding and keeps only one frame in memory at a time. Always releases the
    OpenCV `VideoCapture` handle on exhaustion, early break, or exception.

    Args:
        video_path: Path to a readable video file.
        frame_stride: Yield every Nth frame (1 yields every frame).
        max_frames: Optional cap on total yielded frames.
        skip_unreadable_frames: When True, log and skip mid-stream decode
            failures on sampled frames; when False, raise `CorruptedVideoError`.
    """
    if frame_stride < 1:
        raise ValueError("frame_stride must be at least 1.")
    if max_frames is not None and max_frames < 1:
        raise ValueError("max_frames must be at least 1 when provided.")

    path = Path(video_path)
    if not path.is_file() or path.stat().st_size == 0:
        raise CorruptedVideoError(f"Video file is missing or empty: {path.name}")

    cv2 = _import_cv2()
    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            raise CorruptedVideoError(
                f"OpenCV could not open video file {path.name!r} for frame extraction."
            )

        fps = _validate_positive_finite(capture.get(cv2.CAP_PROP_FPS), "FPS")
        raw_total = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        expected_total = int(round(raw_total)) if math.isfinite(raw_total) and raw_total > 0 else 0

        frame_index = 0
        yielded_count = 0

        while True:
            if max_frames is not None and yielded_count >= max_frames:
                break

            grabbed = capture.grab()
            if not grabbed:
                # Reached EOF cleanly unless OpenCV expects more frames and none decoded.
                if yielded_count == 0 and frame_index == 0:
                    raise CorruptedVideoError(
                        f"Video file {path.name!r} contains no readable frames."
                    )
                if not skip_unreadable_frames and expected_total and frame_index < expected_total:
                    # Short trailing mismatches occur on some codecs; treat severe
                    # early truncation before the first yielded frame as corruption.
                    logger.warning(
                        "Stream ended at frame %d of reported %d for %s.",
                        frame_index,
                        expected_total,
                        path.name,
                    )
                break

            if frame_index % frame_stride == 0:
                ok, frame = capture.retrieve()
                if not ok or frame is None or getattr(frame, "size", 0) == 0:
                    if skip_unreadable_frames:
                        logger.warning(
                            "Skipping unreadable frame %d in %s.", frame_index, path.name
                        )
                        frame_index += 1
                        continue
                    raise CorruptedVideoError(
                        f"Failed to decode frame {frame_index} in {path.name!r}."
                    )

                yield ExtractedFrame(
                    frame_index=frame_index,
                    timestamp_seconds=round(frame_index / fps, 4),
                    frame=frame,
                )
                yielded_count += 1

            frame_index += 1
    finally:
        capture.release()


class VideoFrameReader:
    """Reusable context manager wrapping OpenCV metadata inspection and frame iteration."""

    def __init__(
        self,
        video_path: Path | str,
        *,
        frame_stride: int = 1,
        max_frames: int | None = None,
        skip_unreadable_frames: bool = False,
    ) -> None:
        self.video_path = Path(video_path)
        self.frame_stride = frame_stride
        self.max_frames = max_frames
        self.skip_unreadable_frames = skip_unreadable_frames
        self._active_iter: Iterator[ExtractedFrame] | None = None

    def inspect(self, *, max_duration_seconds: int | None = None) -> VideoInspectionResult:
        """Inspect and validate the underlying video file."""
        return inspect_video(self.video_path, max_duration_seconds=max_duration_seconds)

    def iter_frames(self) -> Iterator[ExtractedFrame]:
        """Return a lazy frame iterator managed by this reader."""
        self.close()
        self._active_iter = iter_video_frames(
            self.video_path,
            frame_stride=self.frame_stride,
            max_frames=self.max_frames,
            skip_unreadable_frames=self.skip_unreadable_frames,
        )
        return self._active_iter

    def close(self) -> None:
        """Close any active frame iterator so its OpenCV handle is released immediately."""
        if self._active_iter is not None:
            close_fn = getattr(self._active_iter, "close", None)
            if callable(close_fn):
                close_fn()
            self._active_iter = None

    def __enter__(self) -> VideoFrameReader:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()


def ingest_uploaded_video(
    stream: BinaryIO,
    original_filename: str | None,
    *,
    farm_id: uuid.UUID | None = None,
    storage: LocalVideoStorage | None = None,
    settings: Settings | None = None,
) -> SmartShedVideoMetadata:
    """Validate extension, stream to local storage, inspect via OpenCV, and save metadata.

    Any partially or fully saved upload file is deleted automatically if
    validation fails at any step.
    """
    cfg = settings or get_settings()
    store = storage or LocalVideoStorage(cfg.SMART_SHED_STORAGE_DIR)

    extension = validate_video_extension(
        original_filename, cfg.SMART_SHED_ALLOWED_EXTENSIONS
    )
    display_name = sanitize_original_filename(original_filename)
    max_bytes = cfg.SMART_SHED_MAX_UPLOAD_MB * 1024 * 1024

    video_id, stored_path, file_size_bytes = store.save_upload_stream(
        stream,
        extension,
        max_bytes=max_bytes,
    )

    try:
        inspection = inspect_video(
            stored_path,
            max_duration_seconds=cfg.SMART_SHED_MAX_DURATION_SECONDS,
        )
        metadata = SmartShedVideoMetadata(
            video_id=video_id,
            farm_id=farm_id,
            original_filename=display_name,
            stored_filename=stored_path.name,
            file_size_bytes=file_size_bytes,
            duration_seconds=inspection.duration_seconds,
            fps=inspection.fps,
            total_frame_count=inspection.total_frame_count,
            width=inspection.width,
            height=inspection.height,
            uploaded_at=datetime.now(timezone.utc),
        )
        store.save_metadata(metadata)
        return metadata
    except Exception:
        store.cleanup_file(stored_path)
        raise
