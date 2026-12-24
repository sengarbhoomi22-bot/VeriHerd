"""Deterministic automated tests for Smart Shed Task 5 behaviour recognition."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import cv2
from fastapi.testclient import TestClient
import numpy as np
import pytest

from app.api.v1.endpoints.smart_shed import get_job_manager
from app.core.config import Settings
from app.main import app
from tests.step4_fakes import Step4Store, wired_step4_app
from app.schemas.smart_shed import AnimalDetection, BoundingBox, NormalizedZone
from app.services.smart_shed import (
    BehaviorPrediction,
    COCO_COW_CLASS_ID,
    HeuristicBehaviorClassifier,
    InvalidZoneConfigError,
    LocalVideoStorage,
    MotionFeatureExtractor,
    OptionalModelBehaviorClassifier,
    SmartShedJobManager,
    TemporalBehaviorTracker,
    annotate_frame,
    build_behavior_timelines_and_analytics,
    ingest_uploaded_video,
    parse_zones_json,
    validate_zones,
)


def _det(
    tid: int,
    frame_number: int,
    ts: float,
    bbox: tuple[float, float, float, float],
    conf: float = 0.85,
) -> AnimalDetection:
    return AnimalDetection(
        class_id=COCO_COW_CLASS_ID,
        class_name="Cow",
        confidence=conf,
        bbox=BoundingBox(x1=bbox[0], y1=bbox[1], x2=bbox[2], y2=bbox[3]),
        frame_number=frame_number,
        timestamp_seconds=ts,
        track_id=tid,
        display_label=f"Cow #{tid}",
    )


def _create_clip(path: Path, frame_count: int = 8, fps: float = 5.0) -> Path:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (320, 240))
    assert writer.isOpened()
    try:
        for i in range(frame_count):
            frame = np.full((240, 320, 3), (35, 55, 42), dtype=np.uint8)
            cv2.rectangle(frame, (30 + i * 6, 60), (110 + i * 6, 180), (200, 200, 200), -1)
            writer.write(frame)
    finally:
        writer.release()
    return path


def _settings(storage_dir: Path, **overrides: Any) -> Settings:
    defaults: dict[str, Any] = {
        "SMART_SHED_ENABLED": True,
        "SMART_SHED_STORAGE_DIR": str(storage_dir),
        "SMART_SHED_MAX_UPLOAD_MB": 10,
        "SMART_SHED_MAX_DURATION_SECONDS": 30,
        "SMART_SHED_BEHAVIOR_ENABLED": True,
        "SMART_SHED_BEHAVIOR_CONFIDENCE_THRESHOLD": 0.45,
        "SMART_SHED_BEHAVIOR_MIN_DURATION_SECONDS": 0.2,
        "SMART_SHED_BEHAVIOR_SMOOTHING_WINDOW": 3,
        "SMART_SHED_BEHAVIOR_MOVEMENT_THRESHOLD": 0.05,
        "SMART_SHED_BEHAVIOR_INACTIVE_SECONDS": 10.0,
        "SMART_SHED_BEHAVIOR_MAX_GAP_SECONDS": 1.0,
        "SMART_SHED_BEHAVIOR_OVERLAY_ENABLED": True,
        "SMART_SHED_FEEDING_ZONES": "[]",
        "SMART_SHED_WATER_ZONES": "[]",
    }
    defaults.update(overrides)
    return Settings(**defaults)


class _FakeSequenceEngine:
    model_name = "mock-yolo11n.pt"
    device = "cpu"

    def __init__(self, script: list[list[AnimalDetection]]) -> None:
        self.script = script
        self.idx = 0

    def track_frame(self, frame: Any, *, frame_number: int, timestamp_seconds: float, **kwargs: Any) -> list[AnimalDetection]:
        if self.idx >= len(self.script):
            return []
        dets = self.script[self.idx]
        self.idx += 1
        return dets

    def reset_tracker(self) -> None:
        pass


def test_zone_validation_rejects_invalid_and_accepts_valid() -> None:
    valid_json = json.dumps(
        [{"zone_id": "feed-1", "name": "Feed Alley", "x1": 0.0, "y1": 0.2, "x2": 0.5, "y2": 0.9}]
    )
    zones = parse_zones_json(valid_json, expected_type="feeding")
    assert len(zones) == 1
    assert zones[0].zone_type == "feeding"

    # Inverted coordinates
    with pytest.raises(InvalidZoneConfigError):
        validate_zones(
            [NormalizedZone(zone_id="z1", name="Bad", zone_type="water", x1=0.6, y1=0.2, x2=0.4, y2=0.9)]
        )

    # Duplicate IDs
    with pytest.raises(InvalidZoneConfigError):
        validate_zones(
            [
                NormalizedZone(zone_id="dup", name="A", zone_type="feeding", x1=0.0, y1=0.0, x2=0.2, y2=0.2),
                NormalizedZone(zone_id="dup", name="B", zone_type="feeding", x1=0.3, y1=0.0, x2=0.5, y2=0.2),
            ]
        )

    # Malformed JSON & wrong type
    with pytest.raises(InvalidZoneConfigError):
        parse_zones_json("{bad json", expected_type="water")
    with pytest.raises(InvalidZoneConfigError):
        parse_zones_json(
            json.dumps([{"zone_id": "w1", "name": "Wrong", "zone_type": "feeding", "x1": 0.1, "y1": 0.1, "x2": 0.5, "y2": 0.5}]),
            expected_type="water",
        )


def test_motion_features_normalization_speed_and_gap_reset() -> None:
    """Features must normalize against frame size, real dt, and reset across long gaps."""
    feed_zone = NormalizedZone(
        zone_id="feed-A", name="Manger", zone_type="feeding", x1=0.0, y1=0.0, x2=0.5, y2=1.0
    )
    extractor = MotionFeatureExtractor(
        window_size=4, max_gap_seconds=1.5, feeding_zones=[feed_zone]
    )

    f0 = extractor.extract(_det(1, 0, 0.0, (100, 100, 200, 300)), frame_width=1000, frame_height=500)
    assert f0.center_x_norm == pytest.approx(0.15)
    assert f0.aspect_ratio == pytest.approx(0.5)  # 100px / 200px (pixel aspect ratio!)
    assert f0.feeding_zone_id == "feed-A"
    assert f0.feeding_zone_overlap == 1.0
    assert f0.speed_norm_per_sec is None

    # Move right by 100px (0.10 normalized) in 0.5s => 0.20 / sec
    f1 = extractor.extract(_det(1, 5, 0.5, (200, 100, 300, 300)), frame_width=1000, frame_height=500)
    assert f1.step_displacement_norm == pytest.approx(0.10, abs=1e-4)
    assert f1.speed_norm_per_sec == pytest.approx(0.20, abs=1e-4)
    assert f1.direction_degrees == pytest.approx(0.0, abs=0.5)

    # Large occlusion gap (> 1.5s) resets continuous visibility & suppresses teleport speed
    f2 = extractor.extract(_det(1, 30, 3.0, (600, 100, 700, 300)), frame_width=1000, frame_height=500)
    assert f2.continuous_visibility_seconds == 0.0
    assert f2.step_displacement_norm == 0.0
    assert f2.speed_norm_per_sec is None
    assert f2.observation_count == 1

    # Reset clears all tracks completely
    extractor.reset()
    f_after = extractor.extract(_det(1, 0, 0.0, (100, 100, 200, 300)), frame_width=1000, frame_height=500)
    assert f_after.observation_count == 1


def test_heuristic_classifier_categories_unknown_and_zone_honesty() -> None:
    """Verify WALKING, INACTIVE, LYING, STANDING, UNKNOWN, and no proximity-only FEEDING."""
    feed = NormalizedZone(zone_id="f1", name="Feed", zone_type="feeding", x1=0.0, y1=0.0, x2=1.0, y2=1.0)
    water = NormalizedZone(zone_id="w1", name="Water", zone_type="water", x1=0.0, y1=0.0, x2=1.0, y2=1.0)
    clf = HeuristicBehaviorClassifier(
        confidence_threshold=0.45,
        movement_threshold=0.05,
        inactive_seconds=10.0,
    )

    # 1. Low detection confidence -> UNKNOWN
    ext = MotionFeatureExtractor(window_size=4)
    feat_low = ext.extract(_det(1, 0, 0.0, (100, 100, 200, 250), conf=0.20), frame_width=640, frame_height=480)
    p_low = clf.classify(None, feat_low, detection_confidence=0.20)
    assert p_low.behavior == "UNKNOWN"
    assert p_low.evidence_quality == "insufficient"
    assert p_low.classification_method == "heuristic"

    # 2. Ambiguous aspect ratio (~1.2) -> UNKNOWN
    ext.reset()
    feat_amb = ext.extract(_det(2, 0, 0.0, (100, 100, 220, 200), conf=0.85), frame_width=640, frame_height=480)
    p_amb = clf.classify(None, feat_amb, detection_confidence=0.85)
    assert p_amb.behavior == "UNKNOWN"

    # 3. Upright box overlapping BOTH feeding & water zone -> NEVER forces FEEDING/DRINKING
    ext_z = MotionFeatureExtractor(window_size=4, feeding_zones=[feed], water_zones=[water])
    feat_up = ext_z.extract(_det(3, 0, 0.0, (100, 50, 200, 250), conf=0.90), frame_width=640, frame_height=480)
    p_up = clf.classify(None, feat_up, detection_confidence=0.90)
    assert p_up.behavior == "STANDING"
    assert p_up.behavior not in {"FEEDING", "DRINKING"}
    assert "cannot confirm FEEDING" in (p_up.notes or "")
    assert "cannot confirm DRINKING" in (p_up.notes or "")

    # 4. Strongly wide unclipped box (AR >= 2.05) -> LYING (heuristic, low evidence quality)
    ext.reset()
    feat_wide = ext.extract(_det(4, 0, 0.0, (100, 200, 440, 340), conf=0.88), frame_width=640, frame_height=480)
    p_wide = clf.classify(None, feat_wide, detection_confidence=0.88)
    assert p_wide.behavior == "LYING"
    assert p_wide.evidence_quality == "low"

    # 4b. Broadside standing cow (AR = 1.65, inside overlap band 0.72..2.05) -> UNKNOWN (NOT LYING!)
    ext.reset()
    feat_broadside = ext.extract(_det(41, 0, 0.0, (100, 100, 430, 300), conf=0.88), frame_width=640, frame_height=480)
    p_broadside = clf.classify(None, feat_broadside, detection_confidence=0.88)
    assert p_broadside.behavior == "UNKNOWN"
    assert "overlap band" in (p_broadside.notes or "")

    # 4c. Edge-clipped box (partial visibility) -> UNKNOWN even with wide AR
    ext.reset()
    feat_clipped = ext.extract(_det(42, 0, 0.0, (0, 200, 380, 340), conf=0.90), frame_width=640, frame_height=480)
    assert feat_clipped.edge_clipped is True
    p_clipped = clf.classify(None, feat_clipped, detection_confidence=0.90)
    assert p_clipped.behavior == "UNKNOWN"
    assert "frame boundary" in (p_clipped.notes or "")

    # 4d. Rapidly changing aspect ratio -> UNKNOWN (unstable geometry / occlusion)
    ext.reset()
    ext.extract(_det(43, 0, 0.0, (100, 100, 200, 300), conf=0.90), frame_width=640, frame_height=480)
    feat_wobble = ext.extract(_det(43, 1, 0.2, (100, 150, 200, 220), conf=0.90), frame_width=640, frame_height=480)
    assert feat_wobble.aspect_ratio_change_rate is not None and abs(feat_wobble.aspect_ratio_change_rate) > 1.2
    p_wobble = clf.classify(None, feat_wobble, detection_confidence=0.90)
    assert p_wobble.behavior == "UNKNOWN"
    assert "aspect ratio" in (p_wobble.notes or "").lower()

    # 5. Sustained motion -> WALKING
    ext.reset()
    ext.extract(_det(5, 0, 0.0, (50, 100, 150, 250), conf=0.88), frame_width=640, frame_height=480)
    feat_walk = ext.extract(_det(5, 5, 1.0, (150, 100, 250, 250), conf=0.88), frame_width=640, frame_height=480)
    p_walk = clf.classify(None, feat_walk, detection_confidence=0.88)
    assert p_walk.behavior == "WALKING"

    # 6. Long low motion -> INACTIVE (activity descriptor only)
    ext_in = MotionFeatureExtractor(window_size=4, max_gap_seconds=20.0)
    ext_in.extract(_det(6, 0, 0.0, (100, 100, 200, 260), conf=0.88), frame_width=640, frame_height=480)
    feat_in = ext_in.extract(_det(6, 60, 12.0, (101, 100, 201, 260), conf=0.88), frame_width=640, frame_height=480)
    p_in = clf.classify(None, feat_in, detection_confidence=0.88)
    assert p_in.behavior == "INACTIVE"
    assert "not a medical or welfare assessment" in (p_in.notes or "")


def test_optional_model_classifier_falls_back_honestly() -> None:
    fallback = HeuristicBehaviorClassifier()
    wrapper = OptionalModelBehaviorClassifier(
        model_path="nonexistent_behavior_model.pt", fallback=fallback
    )
    ext = MotionFeatureExtractor(window_size=2)
    feat = ext.extract(_det(1, 0, 0.0, (100, 50, 200, 250), conf=0.9), frame_width=640, frame_height=480)
    pred = wrapper.classify(None, feat, detection_confidence=0.9)
    assert pred.classification_method == "heuristic"


def test_temporal_smoothing_transitions_occlusion_gap_and_analytics() -> None:
    """Smoothing suppresses single-frame flickers, commits sustained changes, closes occlusion gaps."""
    tracker = TemporalBehaviorTracker(
        smoothing_window=3, min_duration_seconds=0.5, max_gap_seconds=1.5
    )

    def _pred(label: Any, conf: float = 0.7) -> BehaviorPrediction:
        return BehaviorPrediction(
            behavior=label,
            confidence=conf,
            evidence_quality="low",
            classification_method="heuristic",
            evidence_source="unit_test",
        )

    # Track 1: STANDING at 0.0, 0.2, 0.4; single flicker WALKING at 0.6 (suppressed!)
    o0 = tracker.update(track_id=1, frame_number=0, timestamp_seconds=0.0, prediction=_pred("STANDING"))
    o1 = tracker.update(track_id=1, frame_number=1, timestamp_seconds=0.2, prediction=_pred("STANDING"))
    o2 = tracker.update(track_id=1, frame_number=2, timestamp_seconds=0.4, prediction=_pred("STANDING"))
    o_flicker = tracker.update(track_id=1, frame_number=3, timestamp_seconds=0.6, prediction=_pred("WALKING"))
    assert [o0.behavior, o1.behavior, o2.behavior, o_flicker.behavior] == ["STANDING"] * 4

    # Sustained WALKING across 0.8, 1.0, 1.4 -> commits transition once >= 0.5s elapsed
    tracker.update(track_id=1, frame_number=4, timestamp_seconds=0.8, prediction=_pred("WALKING"))
    tracker.update(track_id=1, frame_number=5, timestamp_seconds=1.0, prediction=_pred("WALKING"))
    o_trans = tracker.update(track_id=1, frame_number=7, timestamp_seconds=1.4, prediction=_pred("WALKING"))
    assert o_trans.behavior == "WALKING"

    # Large gap (>1.5s) at 5.0 closes previous segment at 1.4 (gap 1.4..5.0 NOT counted!)
    tracker.update(track_id=1, frame_number=25, timestamp_seconds=5.0, prediction=_pred("LYING"))
    tracker.update(track_id=1, frame_number=26, timestamp_seconds=5.5, prediction=_pred("LYING"))

    # Track 2: fragmented track overlapping in time (verifies animal-time > wall-clock!)
    tracker.update(track_id=2, frame_number=0, timestamp_seconds=0.0, prediction=_pred("UNKNOWN", 0.2))
    tracker.update(track_id=2, frame_number=5, timestamp_seconds=1.0, prediction=_pred("UNKNOWN", 0.2))

    segs, trans, all_obs = tracker.finalize()
    timelines, analytics = build_behavior_timelines_and_analytics(
        job_id="job-1",
        video_id="vid-1",
        video_duration_seconds=6.0,
        processing_duration_seconds=0.5,
        segments_by_track=segs,
        transitions_by_track=trans,
        observations=all_obs,
    )

    assert len(timelines) == 2
    t1 = next(t for t in timelines if t.track_id == 1)
    assert t1.transition_count == 1
    assert t1.transitions[0].from_behavior == "STANDING"
    assert t1.transitions[0].to_behavior == "WALKING"
    # Track 1 observed duration excludes occlusion gap (1.4..5.0)!
    assert t1.total_observed_duration_seconds == pytest.approx(1.4 + 0.5, abs=0.05)

    assert analytics.total_temporary_tracking_ids == 2
    assert analytics.total_transitions == 1
    assert analytics.unknown_observation_percentage == pytest.approx((2 / len(all_obs)) * 100.0, abs=0.1)
    assert analytics.total_observed_animal_time_seconds == pytest.approx(1.9 + 1.0, abs=0.05)

    # Reset clears everything cleanly
    tracker.reset()
    s_after, t_after, o_after = tracker.finalize()
    assert s_after == {} and t_after == {} and o_after == []


def test_behavior_api_endpoints_and_disabled_mode(tmp_path: Path) -> None:
    """Verify /behaviors, /animals/{track_id}/timeline, /analytics, pagination, 404, and 409."""
    settings = _settings(tmp_path / "storage")
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)
    script = [
        [_det(1, i, i * 0.2, (40 + i * 2, 40, 140 + i * 2, 220), conf=0.88), _det(2, i, i * 0.2, (180, 90, 290, 175), conf=0.28)]
        for i in range(6)
    ]
    manager = SmartShedJobManager(
        storage=storage, engine=_FakeSequenceEngine(script), settings=settings
    )
    store = Step4Store()
    owner = store.make_user(auth_subject="sub-beh-owner")
    coop = store.make_coop(name="Coop Beh", code="CBEH")
    farm = store.make_farm(name="Farm Beh", coop=coop)
    store.make_farm_membership(user=owner, farm=farm, role="owner")

    with wired_step4_app(store) as kr:
        app.dependency_overrides[get_job_manager] = lambda: manager
        headers = kr.auth_header("sub-beh-owner")
        client = TestClient(app)
        clip = _create_clip(tmp_path / "beh_api.mp4", frame_count=6, fps=5.0)
        with open(clip, "rb") as fh:
            vid_id = client.post(
                f"/api/v1/smart-shed/videos/upload?farm_id={farm.id}",
                headers=headers,
                files={"file": ("beh_api.mp4", fh, "video/mp4")},
            ).json()["video_id"]

        job_id = client.post(
            f"/api/v1/smart-shed/videos/{vid_id}/process",
            headers=headers,
        ).json()["job_id"]
        job_res = client.get(f"/api/v1/smart-shed/jobs/{job_id}", headers=headers)
        assert job_res.status_code == 200
        job_json = job_res.json()
        assert job_json["behavior_available"] is True
        assert job_json["summary"]["behavior_enabled"] is True
        assert job_json["summary"]["behavior_observations_count"] == 12
        assert str(tmp_path) not in job_res.text

        # Paginated & filtered behaviours
        beh_res = client.get(
            f"/api/v1/smart-shed/jobs/{job_id}/behaviors?track_id=1&offset=0&limit=3",
            headers=headers,
        )
        assert beh_res.status_code == 200
        assert beh_res.json()["total_observations"] == 6
        assert beh_res.json()["returned_observations"] == 3
        assert all(o["track_id"] == 1 for o in beh_res.json()["observations"])

        # Per-animal timeline
        tl_res = client.get(
            f"/api/v1/smart-shed/jobs/{job_id}/animals/1/timeline",
            headers=headers,
        )
        assert tl_res.status_code == 200
        assert tl_res.json()["track_id"] == 1
        assert tl_res.json()["observation_count"] == 6
        assert tl_res.json()["classification_methods_used"] == ["heuristic"]

        # Track 2 low-confidence should be UNKNOWN
        tl2_res = client.get(
            f"/api/v1/smart-shed/jobs/{job_id}/animals/2/timeline",
            headers=headers,
        )
        assert tl2_res.status_code == 200
        assert tl2_res.json()["duration_by_behavior_seconds"]["UNKNOWN"] > 0

        # Unknown track returns 404
        assert (
            client.get(
                f"/api/v1/smart-shed/jobs/{job_id}/animals/999/timeline",
                headers=headers,
            ).status_code
            == 404
        )

        # Analytics
        an_res = client.get(
            f"/api/v1/smart-shed/jobs/{job_id}/analytics",
            headers=headers,
        )
        assert an_res.status_code == 200
        an = an_res.json()
        assert an["total_temporary_tracking_ids"] == 2
        assert an["total_behavior_observations"] == 12
        assert an["unknown_observation_percentage"] == pytest.approx(50.0, abs=0.1)

        # Job run with behavior_enabled=false returns 409 on behaviour endpoints
        job_off = client.post(
            f"/api/v1/smart-shed/videos/{vid_id}/process",
            headers=headers,
            json={"behavior_enabled": False},
        ).json()["job_id"]
        assert (
            client.get(
                f"/api/v1/smart-shed/jobs/{job_off}/behaviors",
                headers=headers,
            ).status_code
            == 409
        )
        assert (
            client.get(
                f"/api/v1/smart-shed/jobs/{job_off}/analytics",
                headers=headers,
            ).status_code
            == 409
        )


def test_annotate_frame_with_behavior_overlay() -> None:
    """Verify annotator accepts optional behaviour observations without errors."""
    tracker = TemporalBehaviorTracker(smoothing_window=1, min_duration_seconds=0.0)
    obs = tracker.update(
        track_id=1,
        frame_number=0,
        timestamp_seconds=0.0,
        prediction=BehaviorPrediction(
            behavior="STANDING",
            confidence=0.68,
            evidence_quality="low",
            classification_method="heuristic",
            evidence_source="unit_test",
        ),
    )
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    out = annotate_frame(
        frame,
        [_det(1, 0, 0.0, (40, 40, 140, 200))],
        frame_number=0,
        timestamp_seconds=0.0,
        behavior_by_track={1: obs},
    )
    assert out.shape == frame.shape
    assert not np.array_equal(out, frame)


def test_temporal_tracker_stale_hold_release_and_implausible_jump_guard() -> None:
    """Conflicting observations release stale held label instead of locking indefinitely."""
    tracker = TemporalBehaviorTracker(
        smoothing_window=5,
        min_duration_seconds=0.6,
        max_gap_seconds=2.0,
        max_hold_observations=4,
    )

    def _p(label: Any, conf: float = 0.7) -> BehaviorPrediction:
        return BehaviorPrediction(
            behavior=label,
            confidence=conf,
            evidence_quality="low",
            classification_method="heuristic",
            evidence_source="unit_test",
        )

    # Establish LYING on track 1
    tracker.update(track_id=1, frame_number=0, timestamp_seconds=0.0, prediction=_p("LYING"))
    tracker.update(track_id=1, frame_number=1, timestamp_seconds=0.2, prediction=_p("LYING"))

    # Feed 4 consecutive disagreeing observations (alternating UNKNOWN / STANDING)
    # Without stale release, majority tie/smoothing could hold LYING indefinitely!
    last_obs = None
    for idx, lbl in enumerate(("UNKNOWN", "STANDING", "UNKNOWN", "STANDING"), start=2):
        last_obs = tracker.update(
            track_id=1,
            frame_number=idx,
            timestamp_seconds=idx * 0.2,
            prediction=_p(lbl),
        )
    assert last_obs is not None and last_obs.behavior != "LYING"

    # Track 2 independent state must stay untouched as LYING
    o_t2 = tracker.update(track_id=2, frame_number=0, timestamp_seconds=0.0, prediction=_p("LYING"))
    assert o_t2.behavior == "LYING"

    # Direct LYING -> WALKING requires 1.5x min_duration_seconds (0.9s vs 0.6s)
    t_guard = TemporalBehaviorTracker(
        smoothing_window=3, min_duration_seconds=0.6, max_gap_seconds=2.0, max_hold_observations=10
    )
    t_guard.update(track_id=9, frame_number=0, timestamp_seconds=0.0, prediction=_p("LYING"))
    t_guard.update(track_id=9, frame_number=1, timestamp_seconds=0.2, prediction=_p("LYING"))
    t_guard.update(track_id=9, frame_number=2, timestamp_seconds=0.4, prediction=_p("WALKING"))
    # Window becomes [LYING, WALKING, WALKING] at t=1.1 -> candidate WALKING starts at t=1.1
    o_start = t_guard.update(track_id=9, frame_number=3, timestamp_seconds=1.1, prediction=_p("WALKING"))
    assert o_start.behavior == "LYING"
    # At t=1.7 elapsed is 0.6s (enough for normal 0.6s, NOT enough for guarded 0.9s!)
    o_mid = t_guard.update(track_id=9, frame_number=4, timestamp_seconds=1.7, prediction=_p("WALKING"))
    assert o_mid.behavior == "LYING"
    # At t=2.1 elapsed is 1.0s >= 0.9s -> commits guarded LYING -> WALKING transition
    o_commit = t_guard.update(track_id=9, frame_number=5, timestamp_seconds=2.1, prediction=_p("WALKING"))
    assert o_commit.behavior == "WALKING"
