"""OpenCV frame annotation and MP4 writer for Smart Shed detection/tracking outputs.

Visual overlay guarantees:
- Clean, readable bounding boxes with consistent color per temporary track ID.
- Overlay text shows only class label, temporary tracking ID, and confidence
  percentage (e.g., `Cow #1 | 94%`).
- Compact top-left frame HUD displays frame number, timestamp, and current count.
- Never renders invented health conditions, breeds, or welfare scores.
"""

from __future__ import annotations

import logging
from pathlib import Path
import shutil
import subprocess
from types import TracebackType
from typing import Any, Mapping, Sequence

from app.schemas.smart_shed import AnimalDetection, BehaviorObservation
from app.services.smart_shed.exceptions import VideoProcessingError

logger = logging.getLogger(__name__)

# High-contrast, colorblind-friendly BGR palette (muted, readable on shed scenes).
_TRACK_COLORS_BGR: tuple[tuple[int, int, int], ...] = (
    (59, 130, 34),    # Forest green
    (40, 145, 210),   # Warm amber-orange
    (168, 120, 48),   # Steel blue
    (60, 72, 196),    # Muted red
    (140, 96, 152),   # Plum
    (138, 168, 60),   # Sage teal
    (46, 168, 178),   # Ochre gold
    (184, 140, 90),   # Slate cyan
)

_UNTRACKED_COLOR_BGR = (120, 135, 125)


def get_track_color(track_id: int | None) -> tuple[int, int, int]:
    """Return a deterministic BGR bounding-box color for a temporary track ID."""
    if track_id is None:
        return _UNTRACKED_COLOR_BGR
    return _TRACK_COLORS_BGR[abs(track_id) % len(_TRACK_COLORS_BGR)]


def _import_cv2() -> Any:
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError as exc:
        raise VideoProcessingError("OpenCV is required for annotated video rendering.") from exc
    return cv2


def annotate_frame(
    frame: Any,
    detections: Sequence[AnimalDetection],
    *,
    frame_number: int,
    timestamp_seconds: float,
    behavior_by_track: Mapping[int, BehaviorObservation] | None = None,
) -> Any:
    """Draw bounding boxes, temporary IDs, optional behaviour labels, confidence, and HUD."""
    cv2 = _import_cv2()
    canvas = frame.copy()
    height, width = canvas.shape[:2]

    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = max(0.45, min(0.75, width / 1400.0))
    thickness = 2 if width >= 640 else 1

    for det in detections:
        x1 = max(0, min(width - 1, int(round(det.bbox.x1))))
        y1 = max(0, min(height - 1, int(round(det.bbox.y1))))
        x2 = max(x1 + 1, min(width, int(round(det.bbox.x2))))
        y2 = max(y1 + 1, min(height, int(round(det.bbox.y2))))

        color = get_track_color(det.track_id)
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)

        behavior_obs = (
            behavior_by_track.get(det.track_id)
            if behavior_by_track is not None and det.track_id is not None
            else None
        )
        if behavior_obs is not None:
            if behavior_obs.behavior == "UNKNOWN":
                label = f"{det.display_label} | UNKNOWN"
            else:
                beh_pct = int(round(behavior_obs.confidence * 100))
                label = f"{det.display_label} | {behavior_obs.behavior} | {beh_pct}%"
        else:
            conf_pct = int(round(det.confidence * 100))
            label = f"{det.display_label} | {conf_pct}%"
        (text_w, text_h), baseline = cv2.getTextSize(label, font, scale, thickness)

        pad_x, pad_y = 6, 4
        pill_w = text_w + pad_x * 2
        pill_h = text_h + baseline + pad_y * 2
        # Keep label pill fully inside frame horizontally (avoid right-edge clipping)
        label_x1 = max(0, min(x1, max(0, width - pill_w)))
        label_x2 = min(width, label_x1 + pill_w)
        # Place pill above box if room exists; otherwise tuck inside top of box
        if y1 - pill_h >= 0:
            bg_y1, bg_y2 = y1 - pill_h, y1
        else:
            bg_y1, bg_y2 = y1, min(height, y1 + pill_h)

        cv2.rectangle(canvas, (label_x1, bg_y1), (label_x2, bg_y2), color, -1)
        cv2.putText(
            canvas,
            label,
            (label_x1 + pad_x, bg_y2 - baseline - pad_y),
            font,
            scale,
            (255, 255, 255),
            thickness,
            cv2.LINE_AA,
        )

    # Compact top-left frame HUD
    hud_text = (
        f"Frame {frame_number} | {timestamp_seconds:.1f}s | "
        f"Animals: {len(detections)}"
    )
    hud_scale = max(0.45, min(0.65, width / 1500.0))
    (hud_w, hud_h), hud_base = cv2.getTextSize(hud_text, font, hud_scale, 1)
    cv2.rectangle(canvas, (8, 8), (8 + hud_w + 16, 8 + hud_h + hud_base + 12), (24, 38, 30), -1)
    cv2.putText(
        canvas,
        hud_text,
        (16, 8 + hud_h + 6),
        font,
        hud_scale,
        (240, 245, 240),
        1,
        cv2.LINE_AA,
    )

    # Subtle non-diagnostic note
    note_text = "Temporary Tracking IDs | Detection Only"
    note_scale = max(0.36, min(0.48, width / 1800.0))
    (note_w, note_h), note_base = cv2.getTextSize(note_text, font, note_scale, 1)
    nx = max(8, width - note_w - 16)
    ny = max(note_h + 12, height - 10)
    cv2.rectangle(
        canvas,
        (nx - 6, ny - note_h - 6),
        (nx + note_w + 6, ny + note_base + 4),
        (24, 38, 30),
        -1,
    )
    cv2.putText(
        canvas,
        note_text,
        (nx, ny),
        font,
        note_scale,
        (210, 224, 208),
        1,
        cv2.LINE_AA,
    )

    return canvas


def _resolve_ffmpeg_binary() -> str | None:
    """Locate system `ffmpeg` or fall back to the bundled `imageio-ffmpeg` binary."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    try:
        import imageio_ffmpeg  # type: ignore[import-not-found]

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and Path(bundled).is_file():
            return bundled
    except Exception as exc:
        logger.debug("Bundled imageio-ffmpeg lookup failed: %s", exc)
    return None


def maybe_transcode_h264(mp4v_path: Path) -> tuple[Path, str, str | None]:
    """Transcode OpenCV `mp4v` output to browser-compatible H.264 MP4 (`yuv420p`, faststart).

    Returns `(final_path, codec_label, warning_or_none)`. Caps oversized 4K+ width
    at 1920px (maintaining aspect ratio and even dimensions) for smooth browser
    playback. Falls back gracefully to `mp4v` only if no `ffmpeg` binary exists.
    """
    ffmpeg_bin = _resolve_ffmpeg_binary()
    if not ffmpeg_bin:
        return (
            mp4v_path,
            "mp4v",
            "ffmpeg is not installed; output uses OpenCV mp4v codec (downloadable MP4, "
            "may require conversion for inline playback in some browsers).",
        )

    h264_path = mp4v_path.with_name(f"{mp4v_path.stem}_h264.mp4")
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(mp4v_path),
        "-vf",
        "scale='min(1920,iw)':-2",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-an",
        str(h264_path),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        if proc.returncode == 0 and h264_path.is_file() and h264_path.stat().st_size > 0:
            mp4v_path.unlink(missing_ok=True)
            h264_path.replace(mp4v_path)
            return mp4v_path, "h264", None
        logger.warning("ffmpeg transcode failed (code %s): %s", proc.returncode, proc.stderr[-500:])
    except Exception as exc:
        logger.warning("ffmpeg transcode skipped due to error: %s", exc)

    h264_path.unlink(missing_ok=True)
    return (
        mp4v_path,
        "mp4v",
        "ffmpeg H.264 transcode failed; retained OpenCV mp4v output.",
    )


class AnnotatedVideoWriter:
    """Context-managed OpenCV MP4 writer that always releases handles cleanly."""

    def __init__(
        self,
        output_path: Path,
        *,
        fps: float,
        width: int,
        height: int,
        codec: str = "mp4v",
    ) -> None:
        self.output_path = Path(output_path)
        self.fps = max(1.0, float(fps))
        self.width = int(width)
        self.height = int(height)
        self.codec = codec
        self._writer: Any = None
        self.frames_written = 0

    def __enter__(self) -> AnnotatedVideoWriter:
        cv2 = _import_cv2()
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        fourcc = cv2.VideoWriter_fourcc(*self.codec)
        self._writer = cv2.VideoWriter(
            str(self.output_path),
            fourcc,
            self.fps,
            (self.width, self.height),
        )
        if not self._writer.isOpened():
            self._writer.release()
            self._writer = None
            raise VideoProcessingError(
                f"Failed to initialize MP4 VideoWriter for {self.output_path.name!r}."
            )
        return self

    def write(self, frame: Any) -> None:
        """Write one BGR frame matching the configured `(height, width)`."""
        if self._writer is None:
            raise VideoProcessingError("AnnotatedVideoWriter is not open.")
        self._writer.write(frame)
        self.frames_written += 1

    def close(self) -> None:
        """Release the underlying OpenCV VideoWriter handle."""
        if self._writer is not None:
            try:
                self._writer.release()
            finally:
                self._writer = None

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()
