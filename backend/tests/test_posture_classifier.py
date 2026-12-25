"""Unit and integration tests for Task 6.2 cattle posture classifier pipeline."""

from __future__ import annotations

import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from app.core.config import Settings
from app.schemas.smart_shed import (
    AnimalDetection,
    BoundingBox,
    MotionFeatures,
)
from app.services.smart_shed.behavior_classifier import (
    HeuristicBehaviorClassifier,
    OptionalModelBehaviorClassifier,
)
from app.services.smart_shed.behavior_tracker import TemporalBehaviorTracker
from app.services.smart_shed.pipeline import run_video_processing_pipeline
from app.services.smart_shed.storage import LocalVideoStorage
from app.services.smart_shed.welfare_assessment import (
    assess_animal_welfare,
    build_welfare_config_from_settings,
)

# Import helper scripts cleanly for direct unit testing.
SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from evaluate_posture_classifier import compute_metrics  # noqa: E402
from prepare_posture_dataset import (  # noqa: E402
    DEFAULT_CAMERA_SPLITS,
    extract_camera_id,
    verify_zero_split_leakage,
    yolo_box_to_padded_pixel_crop,
)
from train_posture_classifier import build_balanced_train_dir  # noqa: E402


def _make_features(
    *,
    track_id: int = 1,
    aspect_ratio: float = 1.15,
    area_norm: float = 0.08,
    edge_clipped: bool = False,
    aspect_ratio_change_rate: float | None = 0.05,
    feeding_zone_id: str | None = None,
    water_zone_id: str | None = None,
    window_speed: float | None = 0.0,
) -> MotionFeatures:
    return MotionFeatures(
        track_id=track_id,
        frame_number=1,
        timestamp_seconds=0.2,
        observation_count=2,
        center_x_norm=0.5,
        center_y_norm=0.5,
        width_norm=0.25,
        height_norm=0.22,
        aspect_ratio=aspect_ratio,
        area_norm=area_norm,
        step_displacement_norm=0.0,
        speed_norm_per_sec=0.0,
        window_displacement_norm=0.0,
        window_speed_norm_per_sec=window_speed,
        direction_degrees=None,
        relative_area_change_rate=0.0,
        bottom_y_norm=0.61,
        edge_clipped=edge_clipped,
        aspect_ratio_change_rate=aspect_ratio_change_rate,
        continuous_visibility_seconds=0.2,
        time_since_prev_obs_seconds=0.2,
        feeding_zone_id=feeding_zone_id,
        feeding_zone_overlap=0.5 if feeding_zone_id else 0.0,
        water_zone_id=water_zone_id,
        water_zone_overlap=0.5 if water_zone_id else 0.0,
    )


def _mock_yolo_result(top_idx: int, top_conf: float, names: dict[int, str] | None = None):
    probs = SimpleNamespace(top1=top_idx, top1conf=top_conf)
    cls_names = names or {0: "LYING", 1: "STANDING"}
    return [SimpleNamespace(probs=probs, names=cls_names)]


# ---------------------------------------------------------------------------
# 1–4. Crop generation, invalid bboxes, split leakage, camera-grouped splits
# ---------------------------------------------------------------------------


def test_yolo_box_to_padded_pixel_crop_valid_and_clipped() -> None:
    coords, meta, reason = yolo_box_to_padded_pixel_crop(
        0.5, 0.5, 0.2, 0.4, 1000, 500, padding_ratio=0.10
    )
    assert reason is None
    assert coords is not None
    x1, y1, x2, y2 = coords
    # raw: x=400..600 (w=200), y=150..350 (h=200); +10% pad => x=380..620, y=130..370
    assert (x1, y1, x2, y2) == (380, 130, 620, 370)
    assert meta["edge_clipped"] is False
    assert meta["crop_w"] == 240
    assert meta["crop_h"] == 240

    # Near left boundary gets clamped to 0 and flagged edge_clipped.
    c2, m2, r2 = yolo_box_to_padded_pixel_crop(
        0.06, 0.5, 0.12, 0.4, 1000, 500, padding_ratio=0.10
    )
    assert r2 is None and c2 is not None
    assert c2[0] == 0
    assert m2["edge_clipped"] is True


@pytest.mark.parametrize(
    "xc,yc,w,h,img_w,img_h,expected_reason",
    [
        (0.5, 0.5, 0.0, 0.2, 640, 480, "invalid_bbox_size"),
        (0.5, 0.5, -0.1, 0.2, 640, 480, "invalid_bbox_size"),
        (float("nan"), 0.5, 0.2, 0.2, 640, 480, "non_finite_bbox"),
        (1.5, 0.5, 0.2, 0.2, 640, 480, "bbox_center_out_of_bounds"),
        (0.5, 0.5, 0.01, 0.01, 640, 480, "too_small_dimension"),
        (0.5, 0.5, 0.04, 0.04, 500, 500, "too_small_area"),
        (0.5, 0.5, 0.2, 0.2, 0, 480, "invalid_image_dimensions"),
    ],
)
def test_yolo_box_to_padded_pixel_crop_rejects_invalid(
    xc: float,
    yc: float,
    w: float,
    h: float,
    img_w: int,
    img_h: int,
    expected_reason: str,
) -> None:
    coords, _, reason = yolo_box_to_padded_pixel_crop(xc, yc, w, h, img_w, img_h)
    assert coords is None
    assert reason == expected_reason


def test_camera_grouped_split_and_leakage_checks() -> None:
    assert extract_camera_id("BarnCam-01-06_frame_12_jpg.rf.abc.jpg") == "BarnCam-01-06"
    # BarnCam-01-06 must be strictly held out in test.
    assert DEFAULT_CAMERA_SPLITS["BarnCam-01-06"] == "test"
    splits_present = set(DEFAULT_CAMERA_SPLITS.values())
    assert splits_present == {"train", "val", "test"}

    clean_rows = [
        {"split": "train", "camera_id": "BarnCam-01-01", "original_image": "a.jpg", "image_sha256": "h1", "class_name": "LYING"},
        {"split": "train", "camera_id": "BarnCam-01-01", "original_image": "b.jpg", "image_sha256": "h2", "class_name": "STANDING"},
        {"split": "val", "camera_id": "BarnCam-01-02", "original_image": "c.jpg", "image_sha256": "h3", "class_name": "LYING"},
        {"split": "val", "camera_id": "BarnCam-01-02", "original_image": "d.jpg", "image_sha256": "h4", "class_name": "STANDING"},
        {"split": "test", "camera_id": "BarnCam-01-06", "original_image": "e.jpg", "image_sha256": "h5", "class_name": "LYING"},
        {"split": "test", "camera_id": "BarnCam-01-06", "original_image": "f.jpg", "image_sha256": "h6", "class_name": "STANDING"},
    ]
    res = verify_zero_split_leakage(clean_rows)
    assert res["all_splits_have_both_classes"] is True

    # Camera leakage must fail loudly.
    cam_leak = [dict(r) for r in clean_rows]
    cam_leak[2]["camera_id"] = "BarnCam-01-01"
    with pytest.raises(AssertionError, match="Camera leakage"):
        verify_zero_split_leakage(cam_leak)

    # Exact image hash leakage across cameras must fail loudly.
    hash_leak = [dict(r) for r in clean_rows]
    hash_leak[4]["image_sha256"] = "h1"
    with pytest.raises(AssertionError, match="hash leakage"):
        verify_zero_split_leakage(hash_leak)

    # Missing class in a split must fail loudly.
    missing_cls = [r for r in clean_rows if not (r["split"] == "val" and r["class_name"] == "STANDING")]
    with pytest.raises(AssertionError, match="missing posture classes"):
        verify_zero_split_leakage(missing_cls)


def test_build_balanced_train_dir_never_modifies_val(tmp_path: Path) -> None:
    for split, ly, st in [("train", 6, 2), ("val", 3, 1)]:
        (tmp_path / "crops" / split / "LYING").mkdir(parents=True)
        (tmp_path / "crops" / split / "STANDING").mkdir(parents=True)
        for i in range(ly):
            (tmp_path / "crops" / split / "LYING" / f"ly_{i}.jpg").write_bytes(b"img")
        for i in range(st):
            (tmp_path / "crops" / split / "STANDING" / f"st_{i}.jpg").write_bytes(b"img")

    balanced_root = tmp_path / "balanced"
    stats = build_balanced_train_dir(
        dataset_root=tmp_path,
        balanced_root=balanced_root,
        seed=7,
        target_ratio=1.0,
    )
    assert stats["train_stats"]["LYING"]["final"] == 6
    assert stats["train_stats"]["STANDING"]["final"] == 6
    assert stats["train_stats"]["STANDING"]["oversampled_added"] == 4
    # Val stays strictly untouched.
    assert stats["val_stats"] == {"LYING": 3, "STANDING": 1}
    assert len(list((balanced_root / "val" / "STANDING").glob("*.jpg"))) == 1


# ---------------------------------------------------------------------------
# 5–13. Model loading, caching, CPU inference, fallback, abstention gates
# ---------------------------------------------------------------------------


def test_optional_model_load_cache_and_cpu_inference(tmp_path: Path) -> None:
    weights = tmp_path / "cattle_posture_best.pt"
    weights.write_bytes(b"dummy-weights")
    mock_model = MagicMock()
    mock_model.predict.return_value = _mock_yolo_result(1, 0.92)

    mock_yolo_cls = MagicMock(return_value=mock_model)
    clf = OptionalModelBehaviorClassifier(
        model_path=str(weights),
        fallback=HeuristicBehaviorClassifier(),
        model_confidence_threshold=0.75,
        device="cpu",
        imgsz=160,
    )
    assert clf.requires_crop is True
    assert clf.is_model_loaded is False

    crop = np.zeros((100, 120, 3), dtype=np.uint8)
    with patch.dict("sys.modules", {"ultralytics": SimpleNamespace(YOLO=mock_yolo_cls)}):
        p1 = clf.classify(crop, _make_features(), detection_confidence=0.88)
        p2 = clf.classify(crop, _make_features(), detection_confidence=0.88)

    # Cached: YOLO() constructor called exactly once.
    mock_yolo_cls.assert_called_once_with(str(weights))
    assert clf.is_model_loaded is True
    assert mock_model.predict.call_count == 2
    assert mock_model.predict.call_args.kwargs["device"] == "cpu"
    assert mock_model.predict.call_args.kwargs["imgsz"] == 160
    assert p1.behavior == "STANDING"
    assert p1.classification_method == "model"
    assert p1.evidence_quality == "high"
    assert p1.supporting_features["reliable"] is True
    assert p2.behavior == "STANDING"


def test_optional_model_missing_and_corrupt_weights_fallback(tmp_path: Path) -> None:
    missing_clf = OptionalModelBehaviorClassifier(
        model_path=str(tmp_path / "nonexistent.pt"),
        fallback=HeuristicBehaviorClassifier(),
        device="cpu",
    )
    crop = np.zeros((100, 120, 3), dtype=np.uint8)
    pred = missing_clf.classify(crop, _make_features(aspect_ratio=1.15), detection_confidence=0.85)
    assert pred.classification_method == "heuristic"
    assert missing_clf.is_model_loaded is False
    assert missing_clf.load_error is not None

    corrupt = tmp_path / "corrupt.pt"
    corrupt.write_bytes(b"not-a-model")
    bad_yolo = MagicMock(side_effect=RuntimeError("corrupt checkpoint"))
    corrupt_clf = OptionalModelBehaviorClassifier(
        model_path=str(corrupt),
        fallback=HeuristicBehaviorClassifier(),
        device="cpu",
    )
    with patch.dict("sys.modules", {"ultralytics": SimpleNamespace(YOLO=bad_yolo)}):
        pred2 = corrupt_clf.classify(crop, _make_features(aspect_ratio=1.15), detection_confidence=0.85)
    assert pred2.classification_method == "heuristic"
    assert "corrupt checkpoint" in (corrupt_clf.load_error or "")


def test_optional_model_abstention_gates_and_runtime_fallback(tmp_path: Path) -> None:
    weights = tmp_path / "posture.pt"
    weights.write_bytes(b"dummy")
    mock_model = MagicMock()
    mock_model.predict.return_value = _mock_yolo_result(1, 0.62)

    clf = OptionalModelBehaviorClassifier(
        model_path=str(weights),
        fallback=HeuristicBehaviorClassifier(),
        model_confidence_threshold=0.75,
        device="cpu",
        abstain_on_edge_clipped=True,
    )
    crop = np.zeros((100, 120, 3), dtype=np.uint8)

    with patch.dict("sys.modules", {"ultralytics": SimpleNamespace(YOLO=MagicMock(return_value=mock_model))}):
        # Below calibrated confidence threshold -> UNKNOWN.
        low_conf = clf.classify(crop, _make_features(), detection_confidence=0.88)
        assert low_conf.behavior == "UNKNOWN"
        assert low_conf.evidence_quality == "insufficient"
        assert low_conf.supporting_features["abstention_reason"] == "below_confidence_threshold"

        # Edge-clipped crop -> UNKNOWN without calling predict.
        calls_before = mock_model.predict.call_count
        clipped = clf.classify(crop, _make_features(edge_clipped=True), detection_confidence=0.88)
        assert clipped.behavior == "UNKNOWN"
        assert clipped.supporting_features["abstention_reason"] == "edge_clipped"
        assert mock_model.predict.call_count == calls_before

        # Rapid aspect-ratio shift (occlusion) -> UNKNOWN.
        occluded = clf.classify(
            crop,
            _make_features(aspect_ratio_change_rate=2.4),
            detection_confidence=0.88,
        )
        assert occluded.behavior == "UNKNOWN"
        assert occluded.supporting_features["abstention_reason"] == "unstable_geometry_occlusion"

        # Tiny / empty crop -> UNKNOWN.
        tiny = clf.classify(np.zeros((10, 10, 3), dtype=np.uint8), _make_features(), detection_confidence=0.88)
        assert tiny.behavior == "UNKNOWN"
        assert tiny.supporting_features["abstention_reason"] == "crop_too_small"

        # Inference runtime error -> falls back to heuristic cleanly.
        mock_model.predict.side_effect = RuntimeError("cpu inference boom")
        fallback_pred = clf.classify(crop, _make_features(aspect_ratio=1.15), detection_confidence=0.85)
        assert fallback_pred.classification_method == "heuristic"


# ---------------------------------------------------------------------------
# 14. Pipeline first-frame padded crop delivery before lazy load completes
# ---------------------------------------------------------------------------


def test_pipeline_passes_padded_crop_on_first_frame_before_lazy_load(tmp_path: Path) -> None:
    import cv2

    storage = LocalVideoStorage(tmp_path / "storage")
    storage.ensure_directories()
    from datetime import datetime, timezone
    from app.schemas.smart_shed import SmartShedVideoMetadata
    from app.services.smart_shed.storage import generate_video_id
    from app.services.smart_shed.video_io import inspect_video

    vid = generate_video_id()
    video_path = storage.uploads_dir / f"{vid}.mp4"
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), 5.0, (320, 240))
    for _ in range(3):
        writer.write(np.full((240, 320, 3), 120, dtype=np.uint8))
    writer.release()

    insp = inspect_video(video_path)
    meta = SmartShedVideoMetadata(
        video_id=vid,
        original_filename="v1.mp4",
        stored_filename=f"{vid}.mp4",
        file_size_bytes=video_path.stat().st_size,
        duration_seconds=insp.duration_seconds,
        fps=insp.fps,
        total_frame_count=insp.total_frame_count,
        width=insp.width,
        height=insp.height,
        uploaded_at=datetime.now(timezone.utc),
    )

    class FakeEngine:
        model_name = "fake-yolo"
        device = "cpu"

        def reset_tracker(self) -> None:
            return None

        def track_frame(self, frame, *, frame_number, timestamp_seconds, **_kwargs):
            return [
                AnimalDetection(
                    frame_number=frame_number,
                    timestamp_seconds=timestamp_seconds,
                    track_id=7,
                    class_id=19,
                    class_name="cow",
                    confidence=0.91,
                    display_label="Cow #7",
                    bbox=BoundingBox(x1=100, y1=80, x2=200, y2=160),
                )
            ]

    weights = tmp_path / "model.pt"
    weights.write_bytes(b"dummy")
    clf = OptionalModelBehaviorClassifier(
        model_path=str(weights),
        fallback=HeuristicBehaviorClassifier(),
        model_confidence_threshold=0.70,
        device="cpu",
    )
    assert clf.method == "heuristic"  # Not loaded yet!
    assert clf.requires_crop is True

    captured_shapes: list[tuple[int, int]] = []
    mock_model = MagicMock()

    def _predict(*, source, **_kwargs):
        captured_shapes.append((source.shape[0], source.shape[1]))
        return _mock_yolo_result(1, 0.90)

    mock_model.predict.side_effect = _predict
    settings = Settings(
        SMART_SHED_STORAGE_DIR=str(storage.base_dir),
        SMART_SHED_BEHAVIOR_ENABLED=True,
        SMART_SHED_BEHAVIOR_CROP_PADDING=0.10,
    )
    with patch.dict("sys.modules", {"ultralytics": SimpleNamespace(YOLO=MagicMock(return_value=mock_model))}):
        summary, _ = run_video_processing_pipeline(
            job_id=generate_video_id(),
            metadata=meta,
            storage=storage,
            engine=FakeEngine(),
            settings=settings,
            behavior_classifier=clf,
        )

    assert summary.status == "completed"
    # All 3 frames received 10%-padded crop (~96x120 instead of tight 80x100)!
    assert len(captured_shapes) == 3
    assert captured_shapes[0] == (96, 120)
    assert summary.behavior_classification_methods == ["model"]


# ---------------------------------------------------------------------------
# 15–17. Temporal smoothing, independent track state, welfare safeguards
# ---------------------------------------------------------------------------


def test_temporal_smoothing_and_independent_track_states() -> None:
    tracker = TemporalBehaviorTracker(
        smoothing_window=5, min_duration_seconds=0.8, max_gap_seconds=2.0
    )
    clf_stand = _mock_model_pred("STANDING", 0.92)
    clf_lie = _mock_model_pred("LYING", 0.90)

    for i in range(5):
        t = i * 0.2
        obs1 = tracker.update(track_id=1, frame_number=i, timestamp_seconds=t, prediction=clf_stand)
        obs2 = tracker.update(track_id=2, frame_number=i, timestamp_seconds=t, prediction=clf_lie)
        assert obs1.behavior == "STANDING"
        assert obs2.behavior == "LYING"

    # Single noisy frame on track 1 does not flip track 1 or touch track 2.
    obs1_noisy = tracker.update(track_id=1, frame_number=5, timestamp_seconds=1.0, prediction=clf_lie)
    obs2_ok = tracker.update(track_id=2, frame_number=5, timestamp_seconds=1.0, prediction=clf_lie)
    assert obs1_noisy.behavior == "STANDING"
    assert obs2_ok.behavior == "LYING"


def _mock_model_pred(label: str, conf: float):
    from app.services.smart_shed.behavior_classifier import BehaviorPrediction

    return BehaviorPrediction(
        behavior=label,  # type: ignore[arg-type]
        confidence=conf,
        evidence_quality="high" if conf >= 0.85 else "moderate",
        classification_method="model",
        evidence_source="trained_classifier:cattle_posture_best.pt",
    )


def test_welfare_safeguards_with_posture_model_outputs() -> None:
    from app.schemas.smart_shed import BehaviorObservation

    cfg = build_welfare_config_from_settings(Settings())
    # 12 short UNKNOWN / low-confidence observations -> strictly INSUFFICIENT_EVIDENCE, never ATTENTION_REQUIRED.
    obs = [
        BehaviorObservation(
            track_id=1,
            frame_number=i,
            timestamp_seconds=i * 0.5,
            behavior="UNKNOWN" if i % 2 == 0 else "LYING",
            raw_behavior="LYING",
            confidence=0.45,
            evidence_quality="insufficient" if i % 2 == 0 else "moderate",
            classification_method="model",
            evidence_source="trained_classifier:cattle_posture_best.pt",
        )
        for i in range(12)
    ]
    res = assess_animal_welfare(
        job_id="job-w1", video_id="vid-w1", track_id=1, observations=obs, config=cfg
    )
    assert res.status == "INSUFFICIENT_EVIDENCE"
    assert res.provisional_score is None
    assert res.potential_concerns == []

    # Feeding and drinking remain unvalidated/unavailable even when posture is high-confidence.
    long_stand = [
        BehaviorObservation(
            track_id=2,
            frame_number=i,
            timestamp_seconds=float(i),
            behavior="STANDING",
            raw_behavior="STANDING",
            confidence=0.95,
            evidence_quality="high",
            classification_method="model",
            evidence_source="trained_classifier:cattle_posture_best.pt",
        )
        for i in range(25)
    ]
    res2 = assess_animal_welfare(
        job_id="job-w2", video_id="vid-w2", track_id=2, observations=long_stand, config=cfg
    )
    by_name = {ind.indicator: ind for ind in res2.indicators}
    assert by_name["feeding_activity"].status == "unavailable"
    assert by_name["drinking_activity"].status == "unavailable"


# ---------------------------------------------------------------------------
# 18. Evaluation metrics correctness
# ---------------------------------------------------------------------------


def test_compute_metrics_tracks_abstention_and_errors() -> None:
    y_true = ["STANDING", "STANDING", "STANDING", "LYING", "LYING"]
    y_pred = ["STANDING", "LYING", "UNKNOWN", "LYING", "UNKNOWN"]
    m = compute_metrics(y_true, y_pred)
    assert m["total"] == 5
    assert m["predicted"] == 3
    assert m["unknown_count"] == 2
    assert m["coverage"] == pytest.approx(0.6)
    assert m["unknown_rate"] == pytest.approx(0.4)
    assert m["false_standing_as_lying"] == 1
    assert m["false_lying_as_standing"] == 0
    assert m["selective_accuracy_predicted"] == pytest.approx(2 / 3, abs=1e-3)
    assert m["per_class"]["STANDING"]["precision"] == pytest.approx(1.0)
    assert m["per_class"]["LYING"]["precision"] == pytest.approx(0.5)
