"""Replaceable visual + heuristic animal behaviour classifier.

Important honesty boundaries:
- YOLO11n COCO weights detect animals (`cow`) — they do NOT classify behaviour.
- When no trained behaviour model is configured, `HeuristicBehaviorClassifier`
  provides a transparent baseline using bounding-box geometry, normalized motion,
  and zone interaction, ALWAYS tagged `classification_method='heuristic'`.
- Proximity to a feeding or water zone alone is NEVER classified as confirmed
  `FEEDING` or `DRINKING` without explicit visual posture evidence.
- Ambiguous geometry or low detection confidence returns `UNKNOWN` instead of
  forcing a behaviour prediction.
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
    """Transparent geometry + motion + zone baseline (never claims learned accuracy).

    Conservative rules:
    1. Low detection confidence or tiny cropped box -> `UNKNOWN`.
    2. Sustained normalized motion across >= 2 observations (excluding sudden area
       jumps that look like perspective/fragmentation artifacts) -> `WALKING`.
    3. Long continuous low-motion visibility (`>= inactive_seconds`) -> `INACTIVE`
       (activity descriptor only — never a health or welfare diagnosis).
    4. Geometry-based `LYING` vs `STANDING` only outside the ambiguous aspect-ratio
       dead zone (`1.05..1.35`). Borderline shapes return `UNKNOWN`.
    5. Feeding/water zone overlap is recorded in `supporting_features` and noted,
       but proximity alone NEVER forces `FEEDING` or `DRINKING` in heuristic mode.
    """

    name = "heuristic_geometry_motion_v1"
    method: ClassificationMethod = "heuristic"

    def __init__(
        self,
        *,
        confidence_threshold: float = 0.45,
        movement_threshold: float = 0.05,
        min_walk_displacement: float = 0.025,
        inactive_seconds: float = 15.0,
        lying_aspect_ratio_min: float = 1.40,
        standing_aspect_ratio_max: float = 1.08,
        min_detection_confidence: float = 0.35,
        min_box_area_norm: float = 0.008,
    ) -> None:
        self.confidence_threshold = confidence_threshold
        self.movement_threshold = movement_threshold
        self.min_walk_displacement = min_walk_displacement
        self.inactive_seconds = inactive_seconds
        self.lying_aspect_ratio_min = lying_aspect_ratio_min
        self.standing_aspect_ratio_max = standing_aspect_ratio_max
        self.min_detection_confidence = min_detection_confidence
        self.min_box_area_norm = min_box_area_norm

    def classify(
        self,
        crop: Any | None,
        features: MotionFeatures,
        *,
        detection_confidence: float,
    ) -> BehaviorPrediction:
        """Classify behaviour conservatively from motion, geometry, and zone features."""
        support: dict[str, float | str | bool | None] = {
            "aspect_ratio": features.aspect_ratio,
            "area_norm": features.area_norm,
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

        # 1. Insufficient detection evidence -> never force a behaviour label.
        if (
            detection_confidence < self.min_detection_confidence
            or features.area_norm < self.min_box_area_norm
        ):
            return BehaviorPrediction(
                behavior="UNKNOWN",
                confidence=round(min(0.35, detection_confidence), 4),
                evidence_quality="insufficient",
                classification_method="heuristic",
                evidence_source="geometry_motion_zone_heuristic",
                supporting_features=support,
                notes=_with_zone_note(
                    "Detection confidence or visible animal area is too low for posture inference."
                ),
            )

        # 2. Sustained positional movement -> WALKING
        win_speed = features.window_speed_norm_per_sec
        if (
            features.observation_count >= 2
            and win_speed is not None
            and win_speed >= self.movement_threshold
            and features.window_displacement_norm >= self.min_walk_displacement
        ):
            # Scale conservative heuristic confidence softly with excess speed + det conf
            speed_ratio = min(1.0, win_speed / (self.movement_threshold * 2.5))
            conf = min(0.82, max(0.50, (0.45 + 0.35 * speed_ratio) * min(1.0, detection_confidence + 0.2)))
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

        # 4. Cautious geometry posture heuristic (LYING vs STANDING vs UNKNOWN)
        ar = features.aspect_ratio
        if ar >= self.lying_aspect_ratio_min:
            margin = min(1.0, (ar - self.lying_aspect_ratio_min) / 0.8)
            conf = min(0.72, (0.46 + 0.22 * margin) * min(1.0, detection_confidence + 0.25))
            label: BehaviorLabel = (
                "LYING" if conf >= self.confidence_threshold else "UNKNOWN"
            )
            return BehaviorPrediction(
                behavior=label,
                confidence=round(conf, 4),
                evidence_quality="low" if label == "LYING" else "insufficient",
                classification_method="heuristic",
                evidence_source="geometry_aspect_ratio_heuristic",
                supporting_features=support,
                notes=_with_zone_note(
                    "Wide bounding-box geometry suggests possible LYING posture (unverified by trained visual classifier)."
                    if label == "LYING"
                    else "Confidence below threshold for heuristic posture label."
                ),
            )

        if ar <= self.standing_aspect_ratio_max:
            margin = min(1.0, (self.standing_aspect_ratio_max - ar) / 0.5)
            conf = min(0.74, (0.48 + 0.22 * margin) * min(1.0, detection_confidence + 0.25))
            label = "STANDING" if conf >= self.confidence_threshold else "UNKNOWN"
            return BehaviorPrediction(
                behavior=label,
                confidence=round(conf, 4),
                evidence_quality="low" if label == "STANDING" else "insufficient",
                classification_method="heuristic",
                evidence_source="geometry_aspect_ratio_heuristic",
                supporting_features=support,
                notes=_with_zone_note(
                    "Upright bounding-box geometry suggests possible STANDING posture (unverified by trained visual classifier)."
                    if label == "STANDING"
                    else "Confidence below threshold for heuristic posture label."
                ),
            )

        # Ambiguous geometry dead-zone -> refuse to guess.
        return BehaviorPrediction(
            behavior="UNKNOWN",
            confidence=round(min(0.42, detection_confidence * 0.55), 4),
            evidence_quality="insufficient",
            classification_method="heuristic",
            evidence_source="geometry_motion_zone_heuristic",
            supporting_features=support,
            notes=_with_zone_note(
                "Ambiguous bounding-box aspect ratio without a trained visual posture classifier."
            ),
        )


class OptionalModelBehaviorClassifier:
    """Adapter supporting a future trained Ultralytics/PyTorch behaviour classifier.

    When `model_path` is empty, missing, or fails to load, transparently delegates
    to `fallback` (`HeuristicBehaviorClassifier`) and logs a clear warning rather
    than pretending a learned classifier ran.
    """

    def __init__(
        self,
        *,
        model_path: str = "",
        fallback: VisualBehaviorClassifier,
        confidence_threshold: float = 0.45,
        device: str = "cpu",
    ) -> None:
        self.model_path = model_path.strip()
        self.fallback = fallback
        self.confidence_threshold = confidence_threshold
        self.device = device
        self._model: Any = None
        self._load_attempted = False
        self.name = fallback.name
        self.method: ClassificationMethod = fallback.method

    def _ensure_model(self) -> Any | None:
        if not self.model_path:
            return None
        if self._load_attempted:
            return self._model
        self._load_attempted = True

        path = Path(self.model_path)
        if not path.is_file():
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
            logger.info("Loaded behaviour classifier %r on %r.", self.name, self.device)
            return self._model
        except Exception as exc:
            logger.warning(
                "Failed to load behaviour classifier %r (%s); using heuristic baseline.",
                self.model_path,
                exc,
            )
            return None

    def classify(
        self,
        crop: Any | None,
        features: MotionFeatures,
        *,
        detection_confidence: float,
    ) -> BehaviorPrediction:
        """Run trained classifier if available; otherwise delegate honestly to heuristic."""
        model = self._ensure_model()
        if model is None or crop is None or getattr(crop, "size", 0) == 0:
            return self.fallback.classify(
                crop, features, detection_confidence=detection_confidence
            )

        try:
            results = model.predict(source=crop, device=self.device, verbose=False)
            if not results or getattr(results[0], "probs", None) is None:
                return self.fallback.classify(
                    crop, features, detection_confidence=detection_confidence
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

            # Enforce zone+posture rule for FEEDING/DRINKING even for model outputs
            if label == "FEEDING" and features.feeding_zone_id is None:
                label = "UNKNOWN"
            if label == "DRINKING" and features.water_zone_id is None:
                label = "UNKNOWN"

            if top_conf < self.confidence_threshold:
                label = "UNKNOWN"

            quality: EvidenceQuality = (
                "high"
                if top_conf >= 0.8 and label != "UNKNOWN"
                else "moderate"
                if top_conf >= self.confidence_threshold and label != "UNKNOWN"
                else "insufficient"
            )
            return BehaviorPrediction(
                behavior=label,
                confidence=round(top_conf, 4),
                evidence_quality=quality,
                classification_method="model",
                evidence_source=f"trained_classifier:{self.name}",
                supporting_features={
                    "feeding_zone_id": features.feeding_zone_id,
                    "water_zone_id": features.water_zone_id,
                    "window_speed_norm_per_sec": features.window_speed_norm_per_sec,
                    "raw_model_label": raw_label,
                },
            )
        except Exception as exc:
            logger.warning("Behaviour model inference failed (%s); falling back.", exc)
            return self.fallback.classify(
                crop, features, detection_confidence=detection_confidence
            )
