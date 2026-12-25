"""Reusable YOLO animal detection and ByteTrack tracking service.

Design notes:
- Ultralytics (`ultralytics`) and PyTorch (`torch`) are imported lazily on first
  inference call so core API startup and mocked unit tests remain fast and do
  not require model downloads.
- Model instance is cached and reused across frames and jobs instead of being
  reloaded per frame.
- `reset_tracker()` clears ByteTrack/predictor tracking state before and after
  each video-processing job so temporary tracking IDs never leak between videos.
- Standard COCO pretrained YOLO weights provide class `19` (`cow`) only — they
  do NOT include a dedicated buffalo class or Indian cattle breed classes.
  Target classes and weights path are fully configurable so a future custom
  cattle+buffalo checkpoint can drop in without rewriting the pipeline.
"""

from __future__ import annotations

import logging
import math
import threading
from typing import Any, Mapping, Protocol

from app.schemas.smart_shed import AnimalDetection, BoundingBox
from app.services.smart_shed.exceptions import ModelLoadError, VideoProcessingError

logger = logging.getLogger(__name__)

# Standard COCO cow class ID (explicitly documented; never relabels buffalo).
COCO_COW_CLASS_ID = 19
DEFAULT_CLASS_NAMES: dict[int, str] = {
    COCO_COW_CLASS_ID: "Cow",
}


def resolve_device(requested_device: str = "auto") -> str:
    """Resolve inference device string safely without requiring CUDA.

    Returns `'cuda'` when `requested_device == 'auto'` and CUDA is available,
    otherwise `'cpu'`. Explicit requests such as `'cpu'` or `'cuda:0'` are
    respected with a clean CPU fallback if CUDA is unavailable.
    """
    normalized = (requested_device or "auto").strip().lower()
    if normalized == "cpu":
        return "cpu"

    try:
        import torch  # type: ignore[import-not-found]

        cuda_available = bool(torch.cuda.is_available())
    except Exception:
        cuda_available = False

    if normalized == "auto":
        return "cuda" if cuda_available else "cpu"

    if normalized.startswith("cuda") and not cuda_available:
        logger.warning(
            "Requested device %r is unavailable; falling back to 'cpu'.",
            requested_device,
        )
        return "cpu"

    return normalized


def _format_class_label(
    class_id: int,
    model_names: Mapping[int, str] | None,
) -> str:
    """Map model class ID to a clean human-readable label without inventing breeds."""
    if model_names and class_id in model_names:
        raw = str(model_names[class_id]).strip()
        if raw:
            return raw.replace("_", " ").title()
    return DEFAULT_CLASS_NAMES.get(class_id, f"Class {class_id}")


def format_display_label(class_name: str, track_id: int | None) -> str:
    """Build clean overlay label (e.g., 'Cow #1' or 'Cow')."""
    if track_id is not None:
        return f"{class_name} #{track_id}"
    return class_name


def _to_list(value: Any) -> list[Any]:
    """Convert numpy/torch tensors or Python sequences cleanly into a Python list."""
    if value is None:
        return []
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "tolist"):
        return list(value.tolist())
    return list(value)


def parse_ultralytics_result(
    result: Any,
    *,
    frame_number: int,
    timestamp_seconds: float,
    target_classes: set[int],
    model_names: Mapping[int, str] | None = None,
    confidence_threshold: float = 0.0,
) -> list[AnimalDetection]:
    """Parse one Ultralytics `Results` object into filtered `AnimalDetection` models.

    Filters strictly to `target_classes` and discards malformed or low-confidence
    boxes. Preserves optional temporary ByteTrack IDs when present.
    """
    boxes = getattr(result, "boxes", None)
    if boxes is None:
        return []

    raw_xyxy = _to_list(getattr(boxes, "xyxy", None))
    if not raw_xyxy:
        return []

    raw_confs = _to_list(getattr(boxes, "conf", None))
    raw_classes = _to_list(getattr(boxes, "cls", None))
    raw_ids = _to_list(getattr(boxes, "id", None))

    resolved_names: Mapping[int, str] | None = model_names or getattr(result, "names", None)

    detections: list[AnimalDetection] = []
    for idx, coords in enumerate(raw_xyxy):
        if idx >= len(raw_confs) or idx >= len(raw_classes):
            continue

        try:
            class_id = int(round(float(raw_classes[idx])))
            conf = float(raw_confs[idx])
            x1, y1, x2, y2 = (float(c) for c in coords[:4])
        except (TypeError, ValueError, IndexError):
            continue

        if class_id not in target_classes:
            continue
        if not math.isfinite(conf) or conf < confidence_threshold or conf > 1.0:
            continue
        if not all(math.isfinite(v) for v in (x1, y1, x2, y2)):
            continue

        # Clamp slight negative padding coordinates from detectors to 0.0.
        x1_clamped = max(0.0, x1)
        y1_clamped = max(0.0, y1)
        x2_clamped = max(x1_clamped, x2)
        y2_clamped = max(y1_clamped, y2)

        track_id: int | None = None
        if idx < len(raw_ids) and raw_ids[idx] is not None:
            try:
                tid_float = float(raw_ids[idx])
                if math.isfinite(tid_float) and tid_float >= 0:
                    track_id = int(tid_float)
            except (TypeError, ValueError):
                track_id = None

        class_name = _format_class_label(class_id, resolved_names)
        detections.append(
            AnimalDetection(
                class_id=class_id,
                class_name=class_name,
                confidence=round(conf, 4),
                bbox=BoundingBox(
                    x1=round(x1_clamped, 2),
                    y1=round(y1_clamped, 2),
                    x2=round(x2_clamped, 2),
                    y2=round(y2_clamped, 2),
                ),
                frame_number=frame_number,
                timestamp_seconds=round(timestamp_seconds, 4),
                track_id=track_id,
                display_label=format_display_label(class_name, track_id),
            )
        )

    return detections


class AnimalDetectionEngine(Protocol):
    """Protocol implemented by both production YOLO+ByteTrack engines and test fakes."""

    model_name: str
    device: str

    def track_frame(
        self,
        frame: Any,
        *,
        frame_number: int,
        timestamp_seconds: float,
        confidence_threshold: float | None = None,
        iou_threshold: float | None = None,
        image_size: int | None = None,
    ) -> list[AnimalDetection]:
        """Run detection and temporary tracking on a single video frame."""
        ...

    def reset_tracker(self) -> None:
        """Reset all tracking state so IDs never leak between video jobs."""
        ...


class UltralyticsYoloByteTrackEngine:
    """Lazy-loading Ultralytics YOLO detector paired with ByteTrack tracking.

    Safe for reuse across multiple video jobs when guarded by the job manager's
    processing lock and explicit `reset_tracker()` calls between jobs.
    """

    def __init__(
        self,
        *,
        weights_path: str = "yolo11n.pt",
        confidence_threshold: float = 0.25,
        iou_threshold: float = 0.45,
        image_size: int = 640,
        device: str = "auto",
        target_classes: list[int] | None = None,
        tracker_config: str = "bytetrack.yaml",
    ) -> None:
        self.weights_path = weights_path
        self.confidence_threshold = confidence_threshold
        self.iou_threshold = iou_threshold
        self.image_size = image_size
        self.requested_device = device
        self.device = "cpu"
        self.target_classes = (
            list(target_classes) if target_classes is not None else [COCO_COW_CLASS_ID]
        )
        self.tracker_config = tracker_config
        self.model_name = weights_path
        self._model: Any = None
        self._load_lock = threading.Lock()

    def _ensure_loaded(self) -> Any:
        """Lazily load and cache the Ultralytics YOLO model on first use."""
        if self._model is not None:
            return self._model

        with self._load_lock:
            if self._model is not None:
                return self._model

            try:
                from ultralytics import YOLO  # type: ignore[import-not-found]
            except ImportError as exc:
                raise ModelLoadError(
                    "Ultralytics YOLO is not installed. Install optional dependencies "
                    "with `pip install -r backend/requirements-smart-shed.txt`."
                ) from exc

            self.device = resolve_device(self.requested_device)
            try:
                logger.info(
                    "Loading YOLO model %r on device %r...",
                    self.weights_path,
                    self.device,
                )
                model = YOLO(self.weights_path)
                self._model = model
                return self._model
            except Exception as exc:
                raise ModelLoadError(
                    f"Failed to load YOLO weights {self.weights_path!r}: {exc}"
                ) from exc

    def track_frame(
        self,
        frame: Any,
        *,
        frame_number: int,
        timestamp_seconds: float,
        confidence_threshold: float | None = None,
        iou_threshold: float | None = None,
        image_size: int | None = None,
    ) -> list[AnimalDetection]:
        """Run YOLO detection + ByteTrack association on a single BGR frame."""
        model = self._ensure_loaded()
        conf = (
            confidence_threshold
            if confidence_threshold is not None
            else self.confidence_threshold
        )
        iou = iou_threshold if iou_threshold is not None else self.iou_threshold
        imgsz = image_size if image_size is not None else self.image_size

        # Guard against an empty cached `trackers` attribute left behind by any
        # prior error or reset: Ultralytics `on_predict_start` returns early when
        # `hasattr(predictor, "trackers") and persist=True`, which would crash
        # with `IndexError: list index out of range` in `on_predict_postprocess_end`.
        predictor = getattr(model, "predictor", None)
        if predictor is not None and hasattr(predictor, "trackers") and not predictor.trackers:
            try:
                delattr(predictor, "trackers")
            except Exception:
                pass
            if hasattr(predictor, "vid_path"):
                try:
                    delattr(predictor, "vid_path")
                except Exception:
                    pass

        try:
            results = model.track(
                source=frame,
                persist=True,
                tracker=self.tracker_config,
                conf=conf,
                iou=iou,
                imgsz=imgsz,
                classes=self.target_classes,
                device=self.device,
                verbose=False,
            )
        except Exception as exc:
            raise VideoProcessingError(
                f"YOLO+ByteTrack inference failed on frame {frame_number}: {exc}"
            ) from exc

        if not results:
            return []

        model_names = getattr(model, "names", None)
        return parse_ultralytics_result(
            results[0],
            frame_number=frame_number,
            timestamp_seconds=timestamp_seconds,
            target_classes=set(self.target_classes),
            model_names=model_names,
            confidence_threshold=conf,
        )

    def reset_tracker(self) -> None:
        """Reset Ultralytics ByteTrack state completely between video jobs."""
        if self._model is None:
            return
        predictor = getattr(self._model, "predictor", None)
        if predictor is None:
            return
        trackers = getattr(predictor, "trackers", None)
        if trackers:
            for tracker in trackers:
                reset_fn = getattr(tracker, "reset", None)
                if callable(reset_fn):
                    try:
                        reset_fn()
                    except Exception as exc:
                        logger.warning("Tracker reset raised non-fatal error: %s", exc)
        # Remove `trackers` and `vid_path` attributes rather than assigning `[]`/`None`:
        # Ultralytics `on_predict_start` checks `if hasattr(predictor, "trackers") and persist: return`,
        # so leaving an empty list causes `IndexError: list index out of range` on the next video job.
        if hasattr(predictor, "trackers"):
            try:
                delattr(predictor, "trackers")
            except Exception:
                pass
        if hasattr(predictor, "vid_path"):
            try:
                delattr(predictor, "vid_path")
            except Exception:
                pass
