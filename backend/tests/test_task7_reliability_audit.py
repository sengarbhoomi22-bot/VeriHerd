"""Task 7 reliability, confidence-consistency, and welfare-safeguard audit tests."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.api.v1.endpoints.smart_shed import get_job_manager
from app.core.config import Settings
from app.main import app
from tests.step4_fakes import Step4Store, wired_step4_app
from app.schemas.smart_shed import (
    BehaviorObservation,
    SmartShedBehaviorsResponse,
    SmartShedJobResponse,
)
from app.schemas.smart_shed_welfare import WelfareAssessmentConfig
from app.services.smart_shed.behavior_classifier import BehaviorPrediction
from app.services.smart_shed.behavior_timeline import build_behavior_timelines_and_analytics
from app.services.smart_shed.behavior_tracker import TemporalBehaviorTracker
from app.services.smart_shed.detector import UltralyticsYoloByteTrackEngine
from app.services.smart_shed.jobs import SmartShedJobManager
from app.services.smart_shed.storage import LocalVideoStorage
from app.services.smart_shed.welfare_assessment import (
    assess_animal_welfare,
    build_welfare_config_from_settings,
)
from app.services.smart_shed.welfare_features import aggregate_welfare_features


def _pred(label: str, conf: float, quality: str = "high", method: str = "model") -> BehaviorPrediction:
    return BehaviorPrediction(
        behavior=label,  # type: ignore[arg-type]
        confidence=conf,
        evidence_quality=quality,  # type: ignore[arg-type]
        classification_method=method,  # type: ignore[arg-type]
        evidence_source="trained_classifier:test.pt" if method == "model" else "heuristic",
    )


def _obs(
    track_id: int,
    ts: float,
    behavior: str,
    *,
    conf: float = 0.90,
    quality: str = "high",
    method: str = "model",
    smoothed_held: bool = False,
    raw_behavior: str | None = None,
) -> BehaviorObservation:
    return BehaviorObservation(
        track_id=track_id,
        frame_number=int(round(ts * 5)),
        timestamp_seconds=ts,
        behavior=behavior,  # type: ignore[arg-type]
        raw_behavior=(raw_behavior or behavior),  # type: ignore[arg-type]
        confidence=conf,
        raw_confidence=conf,
        evidence_quality=quality,  # type: ignore[arg-type]
        raw_evidence_quality=quality,  # type: ignore[arg-type]
        smoothed_held=smoothed_held,
        classification_method=method,  # type: ignore[arg-type]
        evidence_source="trained_classifier:test.pt" if method == "model" else "heuristic",
    )


def test_held_frame_does_not_leak_disagreeing_confidence_or_quality() -> None:
    """Disagreeing high-conf LYING held under STANDING must NOT inflate STANDING confidence."""
    tracker = TemporalBehaviorTracker(
        smoothing_window=5, min_duration_seconds=1.0, max_gap_seconds=2.0
    )
    obs_list: list[BehaviorObservation] = []
    # Establish STANDING with conf=0.80
    for i in range(4):
        obs_list.append(
            tracker.update(
                track_id=1,
                frame_number=i,
                timestamp_seconds=i * 0.2,
                prediction=_pred("STANDING", 0.80, "moderate"),
            )
        )
    # Inject a disagreeing LYING prediction with conf=0.98 / high quality
    held_obs = tracker.update(
        track_id=1,
        frame_number=4,
        timestamp_seconds=0.8,
        prediction=_pred("LYING", 0.98, "high"),
    )
    obs_list.append(held_obs)

    assert held_obs.behavior == "STANDING"
    assert held_obs.raw_behavior == "LYING"
    assert held_obs.smoothed_held is True
    assert held_obs.raw_confidence == pytest.approx(0.98)
    assert held_obs.raw_evidence_quality == "high"
    # Credited confidence stays at STANDING's matching average (0.80), NOT 0.98!
    assert held_obs.confidence == pytest.approx(0.80)
    assert held_obs.evidence_quality == "low"

    segs, trans, all_obs = tracker.finalize()
    assert segs[1][0].behavior == "STANDING"
    assert segs[1][0].average_confidence == pytest.approx(0.80)

    timelines, _ = build_behavior_timelines_and_analytics(
        job_id="00000000-0000-4000-8000-000000000001",
        video_id="00000000-0000-4000-8000-000000000002",
        video_duration_seconds=1.0,
        processing_duration_seconds=0.1,
        segments_by_track=segs,
        transitions_by_track=trans,
        observations=all_obs,
    )
    assert timelines[0].average_confidence_by_behavior["STANDING"] == pytest.approx(0.80)

    # Welfare feature aggregation treats held frames strictly as UNKNOWN (never inflates
    # known counts, durations, bouts, confidence, or alert eligibility).
    cfg = WelfareAssessmentConfig(min_average_confidence=0.50, alert_min_confidence=0.65)
    feats = aggregate_welfare_features(all_obs, track_id=1, config=cfg)
    assert feats.total_observations == 5
    assert feats.smoothed_held_observations == 1
    assert feats.by_behavior["STANDING"].observation_count == 4
    assert feats.by_behavior["STANDING"].reliable_observation_count == 4
    assert feats.by_behavior["STANDING"].alert_reliable_observation_count == 4
    assert feats.by_behavior["UNKNOWN"].observation_count == 1


def test_unknown_cannot_become_posture_through_short_smoothing_burst() -> None:
    """Brief posture detections inside UNKNOWN must NOT prematurely emit STANDING/LYING."""
    tracker = TemporalBehaviorTracker(
        smoothing_window=5, min_duration_seconds=1.0, max_gap_seconds=2.0
    )
    # Start with UNKNOWN
    for i in range(3):
        o = tracker.update(
            track_id=1,
            frame_number=i,
            timestamp_seconds=i * 0.2,
            prediction=_pred("UNKNOWN", 0.30, "insufficient"),
        )
        assert o.behavior == "UNKNOWN"

    # Two brief STANDING frames (0.2s elapsed < 1.0s min_duration) -> stay UNKNOWN
    for i in range(3, 5):
        o = tracker.update(
            track_id=1,
            frame_number=i,
            timestamp_seconds=i * 0.2,
            prediction=_pred("STANDING", 0.90, "high"),
        )
        assert o.behavior == "UNKNOWN"
        assert o.smoothed_held is True
        assert o.evidence_quality == "insufficient"


def test_alert_confidence_loophole_blocked_by_per_obs_alert_count() -> None:
    """1 high-conf (0.99) + 2 weak (0.51) LYING obs avg 0.67 >= 0.65, yet MUST NOT alert."""
    cfg = WelfareAssessmentConfig(
        min_observation_duration_seconds=10.0,
        min_observation_count=5,
        min_known_behavior_percent=60.0,
        min_average_confidence=0.50,
        max_gap_seconds=5.0,
        attention_lying_bout_seconds=6.0,
        alert_min_confidence=0.65,
        alert_min_reliable_observations=3,
    )
    obs = [
        _obs(1, 0.0, "LYING", conf=0.99, quality="high"),
        _obs(1, 3.0, "LYING", conf=0.51, quality="moderate"),
        _obs(1, 6.0, "LYING", conf=0.51, quality="moderate"),
        _obs(1, 9.0, "STANDING", conf=0.90, quality="high"),
        _obs(1, 12.0, "STANDING", conf=0.90, quality="high"),
        _obs(1, 15.0, "STANDING", conf=0.90, quality="high"),
    ]
    feats = aggregate_welfare_features(obs, track_id=1, config=cfg)
    lying = feats.by_behavior["LYING"]
    assert lying.average_confidence == pytest.approx(0.67)
    assert lying.reliable_observation_count == 3
    assert lying.alert_reliable_observation_count == 1  # Only 1 actually >= 0.65!

    res = assess_animal_welfare(obs, job_id="j1", video_id="v1", track_id=1, config=cfg)
    assert res.status == "OBSERVATIONS_AVAILABLE"
    assert res.potential_concerns == []


def test_heuristic_only_sustained_inactivity_cannot_trigger_attention_required() -> None:
    """Unvalidated heuristic INACTIVE (even at 0.72 > 0.65) must NOT trigger ATTENTION_REQUIRED."""
    cfg = WelfareAssessmentConfig(
        min_observation_duration_seconds=10.0,
        min_observation_count=5,
        min_known_behavior_percent=60.0,
        min_average_confidence=0.50,
        max_gap_seconds=5.0,
        attention_inactive_seconds=12.0,
        alert_min_confidence=0.65,
        alert_min_reliable_observations=3,
    )
    obs = [
        _obs(1, i * 3.0, "INACTIVE", conf=0.72, quality="low", method="heuristic")
        for i in range(6)
    ]
    res = assess_animal_welfare(obs, job_id="j1", video_id="v1", track_id=1, config=cfg)
    assert res.status == "OBSERVATIONS_AVAILABLE"
    assert res.potential_concerns == []
    inact = next(i for i in res.indicators if i.indicator == "inactivity")
    assert inact.status == "monitor"


def test_centralized_settings_override_propagation() -> None:
    """All welfare config thresholds must flow cleanly from Settings without drift."""
    settings = Settings(
        SMART_SHED_WELFARE_MIN_DURATION_SECONDS=25.0,
        SMART_SHED_WELFARE_MIN_KNOWN_PERCENT=70.0,
        SMART_SHED_WELFARE_MIN_CONFIDENCE=0.62,
        SMART_SHED_WELFARE_MIN_OBSERVATIONS=14,
        SMART_SHED_WELFARE_MAX_GAP_SECONDS=3.5,
        SMART_SHED_WELFARE_ATTENTION_LYING_BOUT_SECONDS=420.0,
        SMART_SHED_WELFARE_ATTENTION_INACTIVE_SECONDS=240.0,
        SMART_SHED_WELFARE_ALERT_MIN_CONFIDENCE=0.78,
        SMART_SHED_WELFARE_ALERT_MIN_RELIABLE_OBSERVATIONS=6,
        SMART_SHED_WELFARE_SCORING_ENABLED=False,
    )
    cfg = build_welfare_config_from_settings(settings)
    assert cfg.min_observation_duration_seconds == 25.0
    assert cfg.min_known_behavior_percent == 70.0
    assert cfg.min_average_confidence == 0.62
    assert cfg.min_observation_count == 14
    assert cfg.max_gap_seconds == 3.5
    assert cfg.attention_lying_bout_seconds == 420.0
    assert cfg.attention_inactive_seconds == 240.0
    assert cfg.alert_min_confidence == 0.78
    assert cfg.alert_min_reliable_observations == 6
    assert cfg.scoring_enabled is False

    # Explicit per-request overrides apply cleanly.
    cfg2 = build_welfare_config_from_settings(settings, min_duration_seconds=40.0, enable_scoring=True)
    assert cfg2.min_observation_duration_seconds == 40.0
    assert cfg2.scoring_enabled is True


def test_mixed_reliable_and_unreliable_obs_and_non_diagnostic_language() -> None:
    """Verify non-diagnostic language across all 3 statuses and zero score by default."""
    cfg = WelfareAssessmentConfig(
        min_observation_duration_seconds=10.0,
        min_observation_count=5,
        min_known_behavior_percent=60.0,
        min_average_confidence=0.50,
        max_gap_seconds=5.0,
        attention_lying_bout_seconds=12.0,
        alert_min_confidence=0.65,
        alert_min_reliable_observations=3,
    )
    forbidden = ("mastitis", "disease", "sick", "infected", "definitely stressed", "cruelty proven")

    cases = [
        [_obs(1, 0.0, "UNKNOWN", conf=0.20, quality="insufficient")],
        [
            _obs(1, 0.0, "STANDING", conf=0.90),
            _obs(1, 3.0, "STANDING", conf=0.90),
            _obs(1, 6.0, "UNKNOWN", conf=0.30, quality="insufficient"),
            _obs(1, 9.0, "STANDING", conf=0.90),
            _obs(1, 12.0, "STANDING", conf=0.90),
        ],
        [_obs(1, i * 3.0, "LYING", conf=0.92, quality="high") for i in range(6)],
    ]
    statuses: set[str] = set()
    for obs in cases:
        res = assess_animal_welfare(obs, job_id="j1", video_id="v1", track_id=1, config=cfg)
        statuses.add(res.status)
        assert res.provisional_score is None
        text = (res.explanation + " " + res.recommended_action + " " + " ".join(res.potential_concerns)).lower()
        for bad in forbidden:
            assert bad not in text
    assert statuses == {"INSUFFICIENT_EVIDENCE", "OBSERVATIONS_AVAILABLE", "ATTENTION_REQUIRED"}


def test_api_exposes_transparent_reliability_and_backward_compat(tmp_path: Path) -> None:
    """Verify backward-compatible JSON loading (legacy obs without held fields) & transparent API fields."""
    settings = Settings(
        SMART_SHED_ENABLED=True,
        SMART_SHED_STORAGE_DIR=str(tmp_path / "storage"),
        SMART_SHED_WELFARE_MIN_DURATION_SECONDS=10.0,
        SMART_SHED_WELFARE_MIN_OBSERVATIONS=5,
        SMART_SHED_WELFARE_ALERT_MIN_RELIABLE_OBSERVATIONS=3,
    )
    storage = LocalVideoStorage(settings.SMART_SHED_STORAGE_DIR)
    storage.ensure_directories()
    job_id = "11111111-1111-4111-8111-111111111111"
    vid_id = "22222222-2222-4222-8222-222222222222"

    # Legacy-shaped observation (no raw_confidence / raw_evidence_quality / smoothed_held keys)
    legacy_payload = {
        "job_id": job_id,
        "video_id": vid_id,
        "total_observations": 5,
        "returned_observations": 5,
        "observations": [
            {
                "track_id": 1,
                "frame_number": i,
                "timestamp_seconds": i * 1.5,
                "behavior": "STANDING",
                "raw_behavior": "STANDING",
                "confidence": 0.91,
                "evidence_quality": "high",
                "classification_method": "model",
                "evidence_source": "trained_classifier:test.pt",
            }
            for i in range(5)
        ],
    }
    store = Step4Store()
    owner = store.make_user(auth_subject="sub-t7-owner")
    coop = store.make_coop(name="Coop T7", code="CT7")
    farm = store.make_farm(name="Farm T7", coop=coop)
    store.make_farm_membership(user=owner, farm=farm, role="owner")

    job = SmartShedJobResponse(
        job_id=job_id,
        video_id=vid_id,
        farm_id=farm.id,
        status="completed",
        created_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        output_available=True,
        behavior_available=True,
    )
    storage.write_json_atomic(storage.build_job_path(job_id), job.model_dump_json())
    import json

    out_dir = storage.build_output_dir(job_id)
    out_dir.mkdir(parents=True, exist_ok=True)
    storage.write_json_atomic(out_dir / "behaviors.json", json.dumps(legacy_payload))

    manager = SmartShedJobManager(
        storage=storage, engine=UltralyticsYoloByteTrackEngine(), settings=settings
    )
    with wired_step4_app(store) as kr:
        app.dependency_overrides[get_job_manager] = lambda: manager
        headers = kr.auth_header("sub-t7-owner")
        client = TestClient(app)
        rb = client.get(f"/api/v1/smart-shed/jobs/{job_id}/behaviors", headers=headers)
        assert rb.status_code == 200
        # Backward compat defaults parsed cleanly
        parsed = SmartShedBehaviorsResponse.model_validate(rb.json())
        assert parsed.observations[0].smoothed_held is False
        assert parsed.observations[0].raw_confidence is None

        rw = client.get(
            f"/api/v1/smart-shed/animals/1/welfare?job_id={job_id}",
            headers=headers,
        )
        assert rw.status_code == 200
        data = rw.json()
        for key in (
            "status",
            "indicators",
            "behavior_breakdown",
            "evidence",
            "window",
            "explanation",
            "recommended_action",
            "insufficiency_reasons",
        ):
            assert key in data
        assert "alert_reliable_observation_count" in data["behavior_breakdown"]["STANDING"]
        assert "completeness_ratio" in data["evidence"]
        assert data["provisional_score"] is None
        assert str(tmp_path) not in rw.text


@pytest.mark.parametrize("posture", ["LYING", "STANDING", "INACTIVE"])
def test_repeated_held_unknown_cannot_establish_sustained_behavior_or_alert(
    posture: str,
) -> None:
    """Held frames over raw UNKNOWN must NOT extend durations/bouts/known% or trigger alerts."""
    cfg = WelfareAssessmentConfig(
        min_observation_duration_seconds=10.0,
        min_observation_count=5,
        min_known_behavior_percent=60.0,
        min_average_confidence=0.50,
        max_gap_seconds=5.0,
        attention_lying_bout_seconds=8.0,
        attention_inactive_seconds=8.0,
        alert_min_confidence=0.65,
        alert_min_reliable_observations=3,
    )
    # 2 real frames (0..2s) + 5 held UNKNOWN frames (4..12s) + 2 real frames (14..16s).
    # Raw display label stays `posture`, yet only 2..4s at each end are genuinely observed.
    obs = [
        _obs(1, 0.0, posture, conf=0.92, quality="high", smoothed_held=False),
        _obs(1, 2.0, posture, conf=0.92, quality="high", smoothed_held=False),
        *[
            _obs(
                1,
                ts,
                posture,
                conf=0.92,
                quality="low",
                smoothed_held=True,
                raw_behavior="UNKNOWN",
            )
            for ts in (4.0, 6.0, 8.0, 10.0, 12.0)
        ],
        _obs(1, 14.0, posture, conf=0.92, quality="high", smoothed_held=False),
        _obs(1, 16.0, posture, conf=0.92, quality="high", smoothed_held=False),
    ]

    feats = aggregate_welfare_features(obs, track_id=1, config=cfg)
    assert feats.smoothed_held_observations == 5
    # Outgoing interval durations:
    # 0->2 (real)=2s, 2->4 (real)=2s, 4->6..12->14 (5 held)=10s, 14->16 (real)=2s
    assert feats.total_observed_duration_seconds == pytest.approx(16.0)
    assert feats.by_behavior[posture].duration_seconds == pytest.approx(6.0)  # NOT 16s!
    assert feats.by_behavior["UNKNOWN"].duration_seconds == pytest.approx(10.0)
    assert feats.known_behavior_percent == pytest.approx(37.5)  # 6 / 16 < 60%!
    assert feats.by_behavior[posture].longest_bout_seconds == pytest.approx(4.0)  # < 8s!

    res = assess_animal_welfare(obs, job_id="j1", video_id="v1", track_id=1, config=cfg)
    assert res.status == "INSUFFICIENT_EVIDENCE"
    assert res.potential_concerns == []
    assert res.provisional_score is None
    assert any("temporally held" in w.lower() for w in res.evidence.quality_warnings)


def test_duplicate_timestamp_prefers_non_held_over_held_observation() -> None:
    """When held and non-held observations share a timestamp, welfare keeps non-held."""
    cfg = WelfareAssessmentConfig(min_average_confidence=0.50, alert_min_confidence=0.65)
    obs = [
        _obs(1, 0.0, "STANDING", conf=0.90, quality="low", smoothed_held=True, raw_behavior="UNKNOWN"),
        _obs(1, 0.0, "STANDING", conf=0.88, quality="high", smoothed_held=False, raw_behavior="STANDING"),
    ]
    feats = aggregate_welfare_features(obs, track_id=1, config=cfg)
    assert feats.total_observations == 1
    assert feats.smoothed_held_observations == 0
    assert feats.by_behavior["STANDING"].reliable_observation_count == 1
    assert feats.by_behavior["STANDING"].alert_reliable_observation_count == 1
