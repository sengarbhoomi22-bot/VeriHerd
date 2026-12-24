"""Replaceable visual + multi-feature heuristic animal behaviour classifier.

Important empirical & honesty notes (Task 6.1):
- Standard COCO YOLO11n weights detect `cow` only — they do NOT classify posture.
- Empirical inspection of 8,722 real dairy barn boxes in the CC BY 4.0 Zenodo
  dataset (`10.5281/zenodo.20426189`) proved severe overlap in bounding-box
  pixel aspect ratio between broadside `STANDING` cows (`p50=0.922, p90=1.527`)
  and `LYING` cows (`p50=1.278, p75=1.896`), plus heavy edge clipping
  (`58.3%` lying, `40.0%` standing).
- Therefore, `HeuristicBehaviorClassifier` refuses to guess in the empirical
  overlap band (`0.72 < AR < 2.05`), rejects edge-clipped or geometrically
  unstable boxes for posture inference, and NEVER forces `FEEDING` or `DRINKING`
  from zone proximity alone. Ambiguous cases honestly return `UNKNOWN`.
- When a trained visual posture/behaviour model is provided later, it plugs
  straight into `OptionalModelBehaviorClassifier` without rewriting the pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from pathlib import Path
from typing import Any, Protocol

from app.schemas.smart_shed import (
    BehaviorLabel,
    ClassificationMethod,
    EvidenceQuality,
    MotionFeatures,
)

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class BehaviorPrediction:
    """Raw single-observation behaviour classification before temporal smoothing."""

    behavior: BehaviorLabel
    confidence: float
    evidence_quality: EvidenceQuality
    classification_method: ClassificationMethod
    evidence_source: str
    supporting_features: dict[str, float | str | bool | None] = field(default_factory=dict)
    notes: str | None = None


class VisualBehaviorClassifier(Protocol):
    """Protocol implemented by heuristic baselines and future trained CNN/ViT models."""

    name: str
    method: ClassificationMethod

    def classify(
        self,
        crop: Any | None,
        features: MotionFeatures,
        *,
        detection_confidence: float,
    ) -> BehaviorPrediction:
        """Predict one behaviour observation for an animal crop and motion features."""
        ...


class HeuristicBehaviorClassifier:
    """Conservative multi-feature geometry + motion + zone baseline (v2).

    Evaluated features:
    - Detection confidence & normalized box area (filters weak/distant boxes).
    - Frame-boundary edge clipping (partial visibility distorts aspect ratio).
    - Relative vertical position (`bottom_y_norm`) & pixel aspect ratio (`w/h`).
    - Cross-frame geometry stability (`aspect_ratio_change_rate`,
      `relative_area_change_rate`) to reject occlusion/detector-wobble spikes.
    - Normalized displacement speed across bounded history (`WALKING`/`INACTIVE`).
    - Feeding/water zone overlap (recorded for context only — never forces
      `FEEDING` or `DRINKING` without a trained visual classifier).
    """

    name = "heuristic_multifeature_v2"
    method: ClassificationMethod = "heuristic"
    requires_crop: bool = False

    def __init__(
        self,
        *,
        confidence_threshold: float = 0.45,
        movement_threshold: float = 0.05,
        min_walk_displacement: float = 0.025,
        inactive_seconds: float = 15.0,
        # Empirically calibrated conservative bands from 8,722 Zenodo barn boxes:
        # broadside standing cattle sit inside 0.72..2.05 and return UNKNOWN.
        lying_aspect_ratio_min: float = 2.05,
        standing_aspect_ratio_max: float = 0.72,
        max_ar_change_rate: float = 1.2,
        max_area_change_rate_for_walk: float = 1.5,
        min_detection_confidence: float = 0.35,
        min_box_area_norm: float = 0.008,
    ) -> None:
        self.confidence_threshold = confidence_threshold
        self.movement_threshold = movement_threshold
        self.min_walk_displacement = min_walk_displacement
        self.inactive_seconds = inactive_seconds
        self.lying_aspect_ratio_min = lying_aspect_ratio_min
        self.standing_aspect_ratio_max = standing_aspect_ratio_max
        self.max_ar_change_rate = max_ar_change_rate
        self.max_area_change_rate_for_walk = max_area_change_rate_for_walk
        self.min_detection_confidence = min_detection_confidence
        self.min_box_area_norm = min_box_area_norm

    def classify(
        self,
        crop: Any | None,
        features: MotionFeatures,
        *,
        detection_confidence: float,
    ) -> BehaviorPrediction:
        """Classify behaviour conservatively from multi-feature motion, geometry, and zones."""
        support: dict[str, float | str | bool | None] = {
            "aspect_ratio": features.aspect_ratio,
            "width_norm": features.width_norm,
            "height_norm": features.height_norm,
            "area_norm": features.area_norm,
            "bottom_y_norm": features.bottom_y_norm,
            "edge_clipped": features.edge_clipped,
            "aspect_ratio_change_rate": features.aspect_ratio_change_rate,
            "relative_area_change_rate": features.relative_area_change_rate,
            "window_displacement_norm": features.window_displacement_norm,
            "window_speed_norm_per_sec": features.window_speed_norm_per_sec,
            "continuous_visibility_seconds": features.continuous_visibility_seconds,
            "detection_confidence": round(detection_confidence, 4),
            "feeding_zone_id": features.feeding_zone_id,
            "feeding_zone_overlap": features.feeding_zone_overlap,
            "water_zone_id": features.water_zone_id,
            "water_zone_overlap": features.water_zone_overlap,
        }

        zone_notes: list[str] = []
        if features.feeding_zone_id is not None:
            zone_notes.append(
                f"Overlaps feeding zone {features.feeding_zone_id} "
                f"({features.feeding_zone_overlap:.0%}); proximity alone cannot confirm FEEDING."
            )
        if features.water_zone_id is not None:
            zone_notes.append(
                f"Overlaps water zone {features.water_zone_id} "
                f"({features.water_zone_overlap:.0%}); proximity alone cannot confirm DRINKING."
            )

        def _with_zone_note(base: str | None) -> str | None:
            parts = [p for p in [base, *zone_notes] if p]
            return " ".join(parts) if parts else None

        # 1. Insufficient detection confidence or tiny box -> never guess.
        if (
            detection_confidence < self.min_detection_confidence
            or features.area_norm < self.min_box_area_norm
        ):
            return BehaviorPrediction(
                behavior="UNKNOWN",
                confidence=round(min(0.35, detection_confidence), 4),
                evidence_quality="insufficient",
                classification_method="heuristic",
                evidence_source="multifeature_geometry_motion_heuristic",
                supporting_features=support,
                notes=_with_zone_note(
                    "Detection confidence or visible animal area is too low for posture inference."
                ),
            )

        # 2. Sustained normalized positional movement -> WALKING
        # Reject extreme sudden box-area jumps typical of occlusion/box fragmentation.
        area_jump = abs(features.relative_area_change_rate or 0.0)
        win_speed = features.window_speed_norm_per_sec
        if (
            features.observation_count >= 2
            and win_speed is not None
            and win_speed >= self.movement_threshold
            and features.window_displacement_norm >= self.min_walk_displacement
            and area_jump <= self.max_area_change_rate_for_walk
        ):
            speed_ratio = min(1.0, win_speed / (self.movement_threshold * 2.5))
            conf = min(
                0.82,
                max(0.50, (0.45 + 0.35 * speed_ratio) * min(1.0, detection_confidence + 0.2)),
            )
            quality: EvidenceQuality = (
                "moderate" if features.observation_count >= 4 else "low"
            )
            return BehaviorPrediction(
                behavior="WALKING",
                confidence=round(conf, 4),
                evidence_quality=quality,
                classification_method="heuristic",
                evidence_source="motion_displacement_heuristic",
                supporting_features=support,
                notes=_with_zone_note(
                    "Sustained normalized bounding-box displacement across observations."
                ),
            )

        # 3. Sustained low movement -> INACTIVE (activity descriptor only)
        stationary_threshold = self.movement_threshold * 0.25
        if (
            features.continuous_visibility_seconds >= self.inactive_seconds
            and (win_speed is None or win_speed <= stationary_threshold)
        ):
            conf = min(0.75, max(0.50, 0.55 * min(1.0, detection_confidence + 0.25)))
            return BehaviorPrediction(
                behavior="INACTIVE",
                confidence=round(conf, 4),
                evidence_quality="low",
                classification_method="heuristic",
                evidence_source="motion_inactivity_heuristic",
                supporting_features=support,
                notes=_with_zone_note(
                    "Low positional movement over configured window. Activity descriptor only, "
                    "not a medical or welfare assessment."
                ),
            )

        # 4. Partial visibility (frame-edge clipping) distorts bounding-box aspect ratio.
        if features.edge_clipped:
            return BehaviorPrediction(
                behavior="UNKNOWN",
                confidence=round(min(0.38, detection_confidence * 0.45), 4),
                evidence_quality="insufficient",
                classification_method="heuristic",
                evidence_source="multifeature_geometry_motion_heuristic",
                supporting_features=support,
                notes=_with_zone_note(
                    "Bounding box touches frame boundary (partial visibility); geometry-based "
                    "posture inference suppressed."
                ),
            )

        # 5. Unstable cross-frame geometry (detector wobble or active occlusion shift).
        if (
            features.aspect_ratio_change_rate is not None
            and abs(features.aspect_ratio_change_rate) > self.max_ar_change_rate
        ):
            return BehaviorPrediction(
                behavior="UNKNOWN",
                confidence=round(min(0.40, detection_confidence * 0.5), 4),
                evidence_quality="insufficient",
                classification_method="heuristic",
                evidence_source="multifeature_geometry_motion_heuristic",
                supporting_features=support,
                notes=_with_zone_note(
                    "Rapidly changing bounding-box aspect ratio suggests occlusion or transition."
                ),
            )

        # 6. Empirically conservative geometry extremes only.
        # Broadside standing and foreshortened lying overlap heavily in (0.72, 2.05).
        ar = features.aspect_ratio
        if ar >= self.lying_aspect_ratio_min:
            margin = min(1.0, (ar - self.lying_aspect_ratio_min) / 0.8)
            conf = min(0.70, (0.48 + 0.18 * margin) * min(1.0, detection_confidence + 0.2))
            label: BehaviorLabel = (
                "LYING" if conf >= self.confidence_threshold else "UNKNOWN"
            )
            return BehaviorPrediction(
                behavior=label,
                confidence=round(conf, 4),
                evidence_quality="low" if label == "LYING" else "insufficient",
                classification_method="heuristic",
                evidence_source="multifeature_geometry_heuristic",
                supporting_features=support,
                notes=_with_zone_note(
                    "Unclipped strongly wide geometry suggests possible LYING posture "
                    "(heuristic only; trained visual classifier recommended)."
                    if label == "LYING"
                    else "Confidence below threshold for heuristic posture label."
                ),
            )

        if ar <= self.standing_aspect_ratio_max:
            margin = min(1.0, (self.standing_aspect_ratio_max - ar) / 0.35)
            conf = min(0.72, (0.50 + 0.18 * margin) * min(1.0, detection_confidence + 0.2))
            label = "STANDING" if conf >= self.confidence_threshold else "UNKNOWN"
            return BehaviorPrediction(
                behavior=label,
                confidence=round(conf, 4),
                evidence_quality="low" if label == "STANDING" else "insufficient",
                classification_method="heuristic",
                evidence_source="multifeature_geometry_heuristic",
                supporting_features=support,
                notes=_with_zone_note(
                    "Unclipped strongly upright geometry suggests possible STANDING posture "
                    "(heuristic only; trained visual classifier recommended)."
                    if label == "STANDING"
                    else "Confidence below threshold for heuristic posture label."
                ),
            )

        # Broadside standing / foreshortened lying overlap band -> UNKNOWN.
        return BehaviorPrediction(
            behavior="UNKNOWN",
            confidence=round(min(0.40, detection_confidence * 0.48), 4),
            evidence_quality="insufficient",
            classification_method="heuristic",
            evidence_source="multifeature_geometry_motion_heuristic",
            supporting_features=support,
            notes=_with_zone_note(
                f"Ambiguous posture geometry (pixel AR={ar:.2f} inside broadside standing/lying "
                "overlap band 0.72-2.05). Trained visual posture classifier required."
            ),
        )


class OptionalModelBehaviorClassifier:
    """Adapter supporting a trained Ultralytics/PyTorch posture or behaviour classifier.

    Features:
    - Lazy loading + in-process caching (never reloads weights per frame).
    - Exposes `requires_crop = bool(model_path)` so the pipeline slices padded crops
      even on the very first frame before `_ensure_model()` runs.
    - Enforces crop quality, edge-clipping, detection confidence, geometry-stability,
      zone, and calibrated confidence-based abstention gates — returning `UNKNOWN`
      whenever visual evidence is insufficient.
    - Transparently delegates to `fallback` (`HeuristicBehaviorClassifier`) when
      `model_path` is empty, missing, invalid, or fails during load/inference.
    """

    def __init__(
        self,
        *,
        model_path: str = "",
        fallback: VisualBehaviorClassifier,
        confidence_threshold: float = 0.45,
        model_confidence_threshold: float | None = None,
        device: str = "cpu",
        imgsz: int = 160,
        min_crop_dim: int = 20,
        min_crop_area: int = 600,
        min_detection_confidence: float = 0.35,
        max_ar_change_rate: float = 1.5,
        abstain_on_edge_clipped: bool = True,
    ) -> None:
        self.model_path = model_path.strip()
        self.fallback = fallback
        self.confidence_threshold = confidence_threshold
        self.model_confidence_threshold = (
            model_confidence_threshold
            if model_confidence_threshold is not None
            else confidence_threshold
        )
        self.device = device
        self.imgsz = imgsz
        self.min_crop_dim = min_crop_dim
        self.min_crop_area = min_crop_area
        self.min_detection_confidence = min_detection_confidence
        self.max_ar_change_rate = max_ar_change_rate
        self.abstain_on_edge_clipped = abstain_on_edge_clipped
        self._model: Any = None
        self._load_attempted = False
        self.load_error: str | None = None
        self.name = fallback.name
        self.method: ClassificationMethod = fallback.method

    @property
    def requires_crop(self) -> bool:
        """Return True when a model path is configured and may inspect pixel crops."""
        return bool(self.model_path)

    @property
    def is_model_loaded(self) -> bool:
        """Return True once the configured model checkpoint loaded successfully."""
        return self._model is not None

    def _ensure_model(self) -> Any | None:
        if not self.model_path:
            return None
        if self._load_attempted:
            return self._model
        self._load_attempted = True

        path = Path(self.model_path)
        if not path.is_file():
            self.load_error = f"Model file not found: {self.model_path}"
            logger.warning(
                "Configured behaviour classifier %r not found; using heuristic baseline.",
                self.model_path,
            )
            return None

        try:
            from ultralytics import YOLO  # type: ignore[import-not-found]

            self._model = YOLO(str(path))
            self.name = path.name
            self.method = "model"
            self.load_error = None
            logger.info("Loaded behaviour classifier %r on %r.", self.name, self.device)
            return self._model
        except Exception as exc:
            self.load_error = str(exc)
            logger.warning(
                "Failed to load behaviour classifier %r (%s); using heuristic baseline.",
                self.model_path,
                exc,
            )
            return None

    def _abstain(
        self,
        *,
        reason: str,
        note: str,
        confidence: float,
        features: MotionFeatures,
        crop_w: int | None = None,
        crop_h: int | None = None,
        raw_label: str | None = None,
    ) -> BehaviorPrediction:
        return BehaviorPrediction(
            behavior="UNKNOWN",
            confidence=round(max(0.0, min(1.0, confidence)), 4),
            evidence_quality="insufficient",
            classification_method="model",
            evidence_source=f"trained_classifier:{self.name}",
            supporting_features={
                "model_name": self.name,
                "reliable": False,
                "abstention_reason": reason,
                "abstention_threshold": self.model_confidence_threshold,
                "raw_model_label": raw_label,
                "crop_width": crop_w,
                "crop_height": crop_h,
                "edge_clipped": features.edge_clipped,
                "feeding_zone_id": features.feeding_zone_id,
                "water_zone_id": features.water_zone_id,
                "window_speed_norm_per_sec": features.window_speed_norm_per_sec,
            },
            notes=note,
        )

    def classify(
        self,
        crop: Any | None,
        features: MotionFeatures,
        *,
        detection_confidence: float,
    ) -> BehaviorPrediction:
        """Run trained classifier with quality/confidence abstention; fallback on load/run error."""
        model = self._ensure_model()
        if model is None:
            return self.fallback.classify(
                crop, features, detection_confidence=detection_confidence
            )

        # Invalid or missing crop -> abstain honestly (do not pretend heuristic is model).
        if crop is None or getattr(crop, "size", 0) == 0:
            return self._abstain(
                reason="missing_or_empty_crop",
                note="Animal image crop missing or empty; model abstained with UNKNOWN.",
                confidence=0.0,
                features=features,
            )

        shape = getattr(crop, "shape", ())
        crop_h = int(shape[0]) if len(shape) >= 2 else 0
        crop_w = int(shape[1]) if len(shape) >= 2 else 0
        if crop_w < self.min_crop_dim or crop_h < self.min_crop_dim or (crop_w * crop_h) < self.min_crop_area:
            return self._abstain(
                reason="crop_too_small",
                note=(
                    f"Animal crop ({crop_w}x{crop_h}px) below minimum quality threshold "
                    f"({self.min_crop_dim}px / {self.min_crop_area}px^2); abstained with UNKNOWN."
                ),
                confidence=min(0.35, detection_confidence),
                features=features,
                crop_w=crop_w,
                crop_h=crop_h,
            )

        if detection_confidence < self.min_detection_confidence:
            return self._abstain(
                reason="low_detection_confidence",
                note="Detector confidence below minimum threshold for reliable posture classification.",
                confidence=min(0.35, detection_confidence),
                features=features,
                crop_w=crop_w,
                crop_h=crop_h,
            )

        if self.abstain_on_edge_clipped and features.edge_clipped:
            return self._abstain(
                reason="edge_clipped",
                note="Bounding box touches frame boundary (partial visibility); posture abstained with UNKNOWN.",
                confidence=min(0.38, detection_confidence * 0.45),
                features=features,
                crop_w=crop_w,
                crop_h=crop_h,
            )

        if (
            features.aspect_ratio_change_rate is not None
            and abs(features.aspect_ratio_change_rate) > self.max_ar_change_rate
        ):
            return self._abstain(
                reason="unstable_geometry_occlusion",
                note="Rapid bounding-box aspect ratio shift suggests occlusion or transition; abstained with UNKNOWN.",
                confidence=min(0.40, detection_confidence * 0.5),
                features=features,
                crop_w=crop_w,
                crop_h=crop_h,
            )

        try:
            results = model.predict(
                source=crop,
                imgsz=self.imgsz,
                device=self.device,
                verbose=False,
            )
            if not results or getattr(results[0], "probs", None) is None:
                return self._abstain(
                    reason="empty_model_output",
                    note="Classifier returned no class probabilities; abstained with UNKNOWN.",
                    confidence=0.0,
                    features=features,
                    crop_w=crop_w,
                    crop_h=crop_h,
                )
            probs = results[0].probs
            top_idx = int(probs.top1)
            top_conf = float(probs.top1conf)
            raw_label = str(results[0].names.get(top_idx, "UNKNOWN")).strip().upper()
            valid_labels = {
                "STANDING",
                "LYING",
                "WALKING",
                "FEEDING",
                "DRINKING",
                "INACTIVE",
                "UNKNOWN",
            }
            label: BehaviorLabel = (
                raw_label if raw_label in valid_labels else "UNKNOWN"  # type: ignore[assignment]
            )
            abstention_reason: str | None = None
            note: str | None = None

            # Enforce zone+posture rule for FEEDING/DRINKING even for model outputs
            if label == "FEEDING" and features.feeding_zone_id is None:
                label = "UNKNOWN"
                abstention_reason = "missing_feeding_zone"
                note = "FEEDING prediction suppressed because no feeding zone overlaps this track."
            elif label == "DRINKING" and features.water_zone_id is None:
                label = "UNKNOWN"
                abstention_reason = "missing_water_zone"
                note = "DRINKING prediction suppressed because no water zone overlaps this track."
            elif top_conf < self.model_confidence_threshold:
                label = "UNKNOWN"
                abstention_reason = "below_confidence_threshold"
                note = (
                    f"Model confidence ({top_conf:.3f}) below calibrated abstention threshold "
                    f"({self.model_confidence_threshold:.3f}); returned UNKNOWN."
                )

            reliable = label != "UNKNOWN"
            quality: EvidenceQuality = (
                "high"
                if reliable and top_conf >= max(0.85, self.model_confidence_threshold)
                else "moderate"
                if reliable
                else "insufficient"
            )
            return BehaviorPrediction(
                behavior=label,
                confidence=round(top_conf, 4),
                evidence_quality=quality,
                classification_method="model",
                evidence_source=f"trained_classifier:{self.name}",
                supporting_features={
                    "model_name": self.name,
                    "reliable": reliable,
                    "abstention_reason": abstention_reason,
                    "abstention_threshold": self.model_confidence_threshold,
                    "raw_model_label": raw_label,
                    "crop_width": crop_w,
                    "crop_height": crop_h,
                    "edge_clipped": features.edge_clipped,
                    "feeding_zone_id": features.feeding_zone_id,
                    "water_zone_id": features.water_zone_id,
                    "window_speed_norm_per_sec": features.window_speed_norm_per_sec,
                },
                notes=note,
            )
        except Exception as exc:
            logger.warning("Behaviour model inference failed (%s); falling back.", exc)
            return self.fallback.classify(
                crop, features, detection_confidence=detection_confidence
            )
